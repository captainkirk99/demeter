"""Test bounded pixel-access probes and redaction, not Clay-ready chip acceptance."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
import logging
from datetime import UTC, datetime

import numpy as np
import pytest
import rasterio
from rasterio.errors import RasterioIOError
from rasterio.transform import from_origin

from demeter.stac import probe
from demeter.stac.schema import PAIRS
from demeter.stac.transport import ServiceError, validate_asset_url


def asset(href='https://landsateuwest.blob.core.windows.net/test/red.tif'):
    """Return a minimal reflectance asset with explicit synthetic scaling metadata."""
    return {'href': href, 'type': 'image/tiff', 'raster:bands': [{'scale': 0.0000275, 'offset': -0.2}]}


def test_tiny_window_and_all_nodata(tmp_path):
    """Allow tiny readable rasters while reporting that every pixel is masked."""
    path = tmp_path / 'tiny.tif'
    with rasterio.open(path, 'w', driver='GTiff', width=5, height=7, count=1,
                       dtype='uint16', nodata=0, crs='EPSG:4326', transform=from_origin(-98, 39, .01, .01)) as ds:
        ds.write(np.zeros((7, 5), dtype='uint16'), 1)
    result = probe._read_window(str(path))
    assert result['shape'] == [7, 5]
    assert result['masked_fraction'] == 1
    assert result['crs'] == 'EPSG:4326'


def test_window_cap(tmp_path):
    """Limit access checks to a 32x32 window even when the source is larger."""
    path = tmp_path / 'larger.tif'
    with rasterio.open(path, 'w', driver='GTiff', width=80, height=60, count=1,
                       dtype='uint16', transform=from_origin(-98, 39, .01, .01)) as ds:
        ds.write(np.ones((60, 80), dtype='uint16'), 1)
    assert probe._read_window(str(path))['shape'] == [32, 32]


def test_sign_before_read_and_metadata_scaling(monkeypatch):
    """Sign only at read time and report authoritative asset scale/offset metadata."""
    calls = []

    def sign(href):
        """Append a disposable test signature and record call ordering."""
        calls.append('sign')
        return href + '?sig=TEST_SECRET'

    def read(href, env=None):
        """Assert that the reader receives the transient signature, not output metadata."""
        calls.append('read')
        assert href.endswith('?sig=TEST_SECRET')
        return {'shape': [32, 32], 'scale': 1, 'offset': 0}

    monkeypatch.setattr(probe, '_sign', sign)
    monkeypatch.setattr(probe, '_read_window', read)
    result = probe._probe_one('planetary-computer', 'red', asset())
    assert calls == ['sign', 'read']
    assert result['status'] == 'readable' and result['scale'] == 0.0000275
    assert 'TEST_SECRET' not in json.dumps(result)


def test_anonymous_s3_no_fallback_and_redacted_errors(monkeypatch):
    """Stop on anonymous denial without enabling payment or exposing signed URLs."""
    calls = []

    def denied(href, env=None):
        """Simulate one denied read whose raw exception contains a test signature."""
        calls.append(href)
        raise RasterioIOError('HTTP 403 https://example.org/x?sig=TEST_SECRET')

    monkeypatch.setattr(probe, '_read_window', denied)
    result = probe._probe_one('earth-search', 'red', asset('s3://usgs-landsat/a.tif'))
    assert result['status'] == 'access_blocked' and len(calls) == 1
    assert 'TEST_SECRET' not in json.dumps(result)
    assert probe.GDAL_OPTIONS['AWS_NO_SIGN_REQUEST'] == 'YES'
    assert probe.GDAL_OPTIONS['AWS_REQUEST_PAYER'] == ''
    assert probe.GDAL_OPTIONS['GDAL_HTTP_MAX_RETRY'] == 0


def test_requester_pays_is_blocked_not_a_retryable_read_error(monkeypatch):
    """Classify requester-pays as an access-policy limit, not a transient error."""
    def denied(href, env=None):
        """Raise the known anonymous requester-pays diagnostic."""
        raise RasterioIOError('Anonymous users cannot invoke requests against Requester Pays buckets. Please authenticate.')

    monkeypatch.setattr(probe, '_read_window', denied)
    result = probe._probe_one('earth-search', 'red', asset('s3://usgs-landsat/a.tif'))
    assert result['status'] == 'access_blocked'
    assert result['error_code'] == 'anonymous_requester_pays'


def test_transient_raster_attempts_and_terminal_404(monkeypatch):
    """Retry transient failures three times but do not retry a missing asset."""
    calls, waits = [], []

    def fail(href, env=None):
        """Record a read and simulate a transient storage outage."""
        calls.append(href)
        raise RasterioIOError('HTTP 503')

    monkeypatch.setattr(probe, '_sign', lambda href: href)
    monkeypatch.setattr(probe, '_read_window', fail)
    monkeypatch.setattr(probe.time, 'sleep', waits.append)
    assert probe._probe_one('planetary-computer', 'red', asset())['status'] == 'error'
    assert len(calls) == 3 and waits == [5, 5]
    calls.clear()
    monkeypatch.setattr(probe, '_read_window', lambda href: (_ for _ in ()).throw(RasterioIOError('HTTP 404')))
    assert probe._probe_one('planetary-computer', 'red', asset())['status'] == 'error'
    assert waits == [5, 5]


def test_unsupported_and_untrusted_assets(monkeypatch):
    """Reject non-TIFF media and local, insecure, authenticated or unrelated URLs."""
    assert probe._probe_one('planetary-computer', 'hdf', {'href': asset()['href'], 'type': 'application/x-hdf'})['status'] == 'unsupported'
    for href in ('file:///tmp/a.tif', 'http://127.0.0.1/a.tif', 'https://example.org/a.tif', 's3://private-bucket/a.tif'):
        assert probe._probe_one('earth-search', 'red', asset(href))['status'] == 'error'
    with pytest.raises(ServiceError):
        validate_asset_url('planetary-computer', 'https://u:p@x.blob.core.windows.net/a.tif')


def test_newest_complete_candidate_no_hdf_selection(monkeypatch):
    """Select newest complete COG assets by interval end, not a newer HDF-only item."""
    monkeypatch.setattr(probe, '_probe_one', lambda provider, key, a: {'asset_key': key, 'status': 'readable'})
    pair = ('planetary-computer', 'modis-09A1-061')
    keys = PAIRS[pair]['probe']
    items = [
        {'id': 'older', 'datetime': None, 'end_datetime': '2026-11-01T00:00:00Z', 'assets': {k: asset() for k in keys}},
        {'id': 'newest', 'datetime': None, 'end_datetime': '2026-12-01T00:00:00Z', 'assets': {k: asset() for k in keys}},
        {'id': 'hdf-only', 'datetime': None, 'end_datetime': '2026-12-08T00:00:00Z', 'assets': {'hdf': asset()}},
    ]
    result = probe.probe_assets({'schema_version': 1, 'results': [{'provider': pair[0], 'collection': pair[1], 'items': items}]})
    route = next(r for r in result['results'] if (r['provider'], r['collection']) == pair)
    assert route['item_id'] == 'newest'
    assert [a['asset_key'] for a in route['assets']] == keys
    assert all(a['status'] == 'no_items' for r in result['results'] if r != route for a in r['assets'])


def test_raster_log_redaction(caplog):
    """Remove signed URL parameters from Rasterio logger messages."""
    with probe._safe_raster_logs(), caplog.at_level(logging.ERROR, logger='rasterio._env'):
        logging.getLogger('rasterio._env').error('Could not read %s', 'https://example.org/a?sig=TEST_SECRET')
    assert 'TEST_SECRET' not in caplog.text


def test_signing_uses_bounded_io_not_sdk_settings(monkeypatch):
    """Use the bounded signing endpoint rather than uncontrolled SDK transport."""
    class IO:
        session = type('Session', (), {'close': lambda self: None})()

        def request(self, href):
            """Return a synthetic SAS token only for the expected account/container."""
            assert href == 'https://planetarycomputer.microsoft.com/api/sas/v1/token/landsateuwest/test'
            return json.dumps({'msft:expiry': '2027-01-01T00:00:00Z', 'token': 'sig=TEST_SECRET'})

    monkeypatch.setattr(probe, 'BoundedIO', IO)
    assert probe._sign(asset()['href']).endswith('?sig=TEST_SECRET')


def test_cdse_missing_credentials_is_blocked(monkeypatch):
    """Report missing free-account CDSE keys without attempting an anonymous read."""
    monkeypatch.delenv('CDSE_S3_ACCESS_KEY', raising=False)
    monkeypatch.delenv('CDSE_S3_SECRET_KEY', raising=False)
    cdse_asset = asset('s3://eodata/Sentinel-1/x-cog.tiff')
    result = probe._probe_one('copernicus-dataspace', 'vv', cdse_asset)
    assert result['status'] == 'access_blocked'
    assert result['error_code'] == 'missing_cdse_credentials'


def test_cdse_credentialed_read_uses_s3_env(monkeypatch):
    """Supply the CDSE endpoint/authentication options without retaining keys."""
    monkeypatch.setenv('CDSE_S3_ACCESS_KEY', 'TESTKEY')
    monkeypatch.setenv('CDSE_S3_SECRET_KEY', 'TESTSECRET')
    seen = {}

    def read(href, env=None):
        """Capture the read URI and nonsecret GDAL options without opening storage."""
        seen['href'] = href
        seen['env'] = env
        return {'shape': [32, 32]}

    monkeypatch.setattr(probe, '_read_window', read)
    result = probe._probe_one('copernicus-dataspace', 'vv', asset('s3://eodata/Sentinel-1/x-cog.tiff'))
    assert result['status'] == 'readable'
    assert seen['env']['AWS_S3_ENDPOINT'] == 'eodata.dataspace.copernicus.eu'
    assert seen['env']['AWS_NO_SIGN_REQUEST'] == 'NO'
    dumped = json.dumps(result)
    assert 'TESTKEY' not in dumped and 'TESTSECRET' not in dumped


def test_cdse_asset_url_validation():
    """Accept only unsigned CDSE eodata S3 namespaces, not arbitrary alternatives."""
    validate_asset_url('copernicus-dataspace', 's3://eodata/Sentinel-1/x-cog.tiff')
    for href in ('https://eodata/x.tif', 's3://other-bucket/x.tif', 's3://u:p@eodata/x.tif'):
        with pytest.raises(ServiceError):
            validate_asset_url('copernicus-dataspace', href)
