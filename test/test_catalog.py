# Author: Edward Hartnett, Intelligent Data Design, Inc.

from datetime import UTC, datetime
from types import SimpleNamespace

import pystac
import pytest

from demeter.stac import catalog, transport
from demeter.stac.schema import PAIRS, load_example_aoi
from demeter.stac.transport import ServiceError

START = datetime(2026, 10, 1, tzinfo=UTC)
END = datetime(2026, 12, 1, tzinfo=UTC)


def make_item(collection, item_id='one', platform='landsat-9'):
    item = pystac.Item(item_id, load_example_aoi(), [-122.45, 35.0, -118.75, 40.2], START,
                       {'platform': platform}, collection=collection)
    if collection == 'sentinel-1-grd':
        item.properties['sar:instrument_mode'] = 'IW'
    return item


def fake_client(monkeypatch, items):
    calls = []

    def search(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(items=lambda: iter(items))

    client = SimpleNamespace(search=search, get_collection=lambda c: SimpleNamespace(
        to_dict=lambda: {'id': c, 'license': 'public-domain'}))
    monkeypatch.setattr(catalog.Client, 'open', lambda *args, **kwargs: client)
    return calls


@pytest.mark.parametrize('provider,collection', PAIRS)
def test_all_routes_and_pagination_interface(monkeypatch, provider, collection):
    item = make_item(collection)
    calls = fake_client(monkeypatch, [item, item, make_item(collection, 'second')])
    result = catalog.query_catalog(provider, collection, start=START, end=END)
    assert result['complete'] and len(result['items']) == 2
    assert result['items'][0]['license'] == 'public-domain'
    assert calls[0]['collections'] == [collection]
    assert calls[0]['limit'] == 100
    assert calls[0]['intersects'] == load_example_aoi()


def test_landsat_restriction_and_raw_cap(monkeypatch):
    fake_client(monkeypatch, [make_item('landsat-c2-l2', 'old', 'landsat-7'), make_item('landsat-c2-l2')])
    result = catalog.query_catalog('earth-search', 'landsat-c2-l2', start=START, end=END)
    assert [i['id'] for i in result['items']] == ['one']
    result = catalog.query_catalog('earth-search', 'landsat-c2-l2', start=START, end=END, max_items=1)
    assert result['status'] == 'truncated' and not result['complete']


def test_empty_and_invalid_bounds(monkeypatch):
    fake_client(monkeypatch, [])
    result = catalog.query_catalog('earth-search', 'landsat-c2-l2', start=START, end=END)
    assert result['status'] == 'empty' and result['complete']
    with pytest.raises(ValueError):
        catalog.query_catalog('earth-search', 'landsat-c2-l2', start=END, end=START)
    with pytest.raises(ValueError):
        catalog.query_catalog('earth-search', 'wrong', start=START, end=END)


def test_late_page_failure_preserves_partial_items(monkeypatch):
    def pages():
        yield make_item('landsat-c2-l2')
        raise ServiceError('http_error', status=503)

    fake_client(monkeypatch, pages())
    result = catalog.query_catalog('earth-search', 'landsat-c2-l2', start=START, end=END)
    assert len(result['items']) == 1 and not result['complete']
    assert result['error_code'] == 'http_503'


def test_missing_collection_and_continue(monkeypatch):
    def fail(*args, **kwargs):
        raise ServiceError('http_error', status=404)

    monkeypatch.setattr(catalog.Client, 'open', fail)
    results = catalog.search_all(start=START, end=END)
    assert len(results) == len(PAIRS)
    assert all(r['status'] == 'unavailable' for r in results)


def test_asset_inheritance(monkeypatch):
    item = make_item('landsat-c2-l2')
    item.add_asset('red', pystac.Asset('https://landsateuwest.blob.core.windows.net/a.tif?sig=SECRET'))
    metadata = {'license': 'public-domain', 'item_assets': {'red': {'raster:bands': [{'scale': 0.1}], 'type': 'image/tiff'}}}
    result = catalog.normalize_item('planetary-computer', item, observed_at=START, collection_metadata=metadata)
    assert result['assets']['red']['raster:bands'] == [{'scale': 0.1}]
    assert result['assets']['red']['type'] == 'image/tiff'
    assert result['assets']['red']['href'].endswith('a.tif')


class Response:
    def __init__(self, status=200, headers=None, content=b'{}'):
        self.status_code, self.headers, self.content = status, headers or {}, content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, **kwargs):
        yield self.content


@pytest.mark.parametrize('status,attempts', [(400, 1), (401, 1), (403, 1), (404, 1), (429, 3), (500, 3), (503, 3)])
def test_http_attempt_limits(monkeypatch, status, attempts):
    io = transport.BoundedIO()
    calls, waits = [], []

    def request(*args, **kwargs):
        calls.append(kwargs)
        return Response(status)

    monkeypatch.setattr(io.session, 'request', request)
    monkeypatch.setattr(transport.time, 'sleep', waits.append)
    with pytest.raises(ServiceError):
        io.request('https://earth-search.aws.element84.com/v1')
    assert len(calls) == attempts
    assert len(waits) == attempts - 1
    assert all(c['timeout'] == (10, 10) and not c['allow_redirects'] for c in calls)
    assert io.session.trust_env is False


def test_network_retry_and_retry_after(monkeypatch):
    io = transport.BoundedIO()
    waits = []
    calls = iter([transport.requests.Timeout(), Response(429, {'Retry-After': '8'}), Response()])

    def request(*args, **kwargs):
        result = next(calls)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(io.session, 'request', request)
    monkeypatch.setattr(transport.time, 'sleep', waits.append)
    assert io.request('https://earth-search.aws.element84.com/v1') == '{}'
    assert waits == [5, 8]
    monkeypatch.setattr(io.session, 'request', lambda *a, **k: Response(429, {'Retry-After': '61'}))
    with pytest.raises(ServiceError, match='rate_limit_deferred'):
        io.request('https://earth-search.aws.element84.com/v1')


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'http://earth-search.aws.element84.com/v1',
                                'https://earth-search.aws.element84.com.evil.test/', 'https://u:p@earth-search.aws.element84.com/'])
def test_untrusted_service_links_rejected(url):
    with pytest.raises(ServiceError):
        transport.BoundedIO().read_text(url)


def test_redirect_rejected_before_following(monkeypatch):
    io = transport.BoundedIO()
    monkeypatch.setattr(io.session, 'request', lambda *a, **k: Response(302, {'Location': 'http://127.0.0.1/'}))
    with pytest.raises(ServiceError, match='redirect'):
        io.request('https://earth-search.aws.element84.com/v1')


def sar_item(collection='sentinel-1-grd', item_id='s1', mode='IW', platform='sentinel-1c'):
    item = make_item(collection, item_id, platform)
    item.properties['sar:instrument_mode'] = mode
    item.properties['sat:orbit_state'] = 'descending'
    item.properties['sar:polarizations'] = ['VV', 'VH']
    item.properties['product:type'] = f'{mode}_GRDH_1S'
    item.properties['published'] = '2026-12-01T01:00:00Z'
    return item


def test_sentinel1_route_exists_and_iw_filtering(monkeypatch):
    assert ('copernicus-dataspace', 'sentinel-1-grd') in PAIRS
    fake_client(monkeypatch, [sar_item(item_id='iw'), sar_item(item_id='ew', mode='EW')])
    result = catalog.query_catalog('copernicus-dataspace', 'sentinel-1-grd', start=START, end=END)
    assert result['status'] == 'ok' and [i['id'] for i in result['items']] == ['iw']
    item = result['items'][0]
    assert item['instrument_mode'] == 'IW' and item['orbit_state'] == 'descending'
    assert item['polarizations'] == ['VV', 'VH'] and item['product_type'] == 'IW_GRDH_1S'
    assert item['published'] == '2026-12-01T01:00:00Z' and item['platform'] == 'sentinel-1c'


def test_sentinel1_fallback_product_type_and_missing_properties(monkeypatch):
    item = sar_item(item_id='fallback')
    del item.properties['sar:instrument_mode']
    assert catalog.is_iw_grd(item)
    item.properties['product:type'] = 'EW_GRDM_1S'
    assert not catalog.is_iw_grd(item)
    fake_client(monkeypatch, [item])
    result = catalog.query_catalog('copernicus-dataspace', 'sentinel-1-grd', start=START, end=END)
    assert result['status'] == 'empty'
