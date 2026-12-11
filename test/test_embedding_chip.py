"""Test Clay input preparation using synthetic local rasters, not live imagery."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

from datetime import UTC, datetime

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from demeter.embedding import chip
from demeter.stac.transport import ServiceError


def scene(tmp_path, monkeypatch, *, offset=-0.1, scl=4):
    """Create aligned synthetic Sentinel-2 assets and redirect bounded reads locally."""
    item = {'id': 'public-synthetic', 'collection': chip.COLLECTION,
            'properties': {'datetime': '2026-06-01T12:00:00Z', 'platform': 'sentinel-2c'},
            'assets': {}}
    paths = {}
    for key in (*chip.BANDS, 'scl'):
        resolution = 10 if key in ('blue', 'green', 'red', 'nir') else 20
        size = 6000 // resolution
        path = tmp_path / f'{key}.tif'
        pixels = np.full((size, size), scl if key == 'scl' else 3000, dtype='uint16')
        with rasterio.open(path, 'w', driver='GTiff', width=size, height=size, count=1,
                           dtype='uint16', crs='EPSG:32610',
                           transform=from_origin(709000, 4160000, resolution, resolution), nodata=0) as ds:
            ds.write(pixels, 1)
        href = f'https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/{key}.tif'
        paths[href] = path
        item['assets'][key] = {'href': href, 'type': 'image/tiff; profile=cloud-optimized',
                               'raster:bands': [{'nodata': 0, 'scale': 0.0001, 'offset': offset}]}
    original = rasterio.open
    monkeypatch.setattr(chip, '_open_raster', lambda href: original(paths[href]))
    return item


def test_real_windows_radiometry_and_order(tmp_path, monkeypatch):
    """Check actual Rasterio window alignment, numeric scaling and B08/B8A order."""
    item = scene(tmp_path, monkeypatch)
    result = chip.read_chip(item)
    assert result['pixels'].shape == (10, 256, 256)
    assert result['pixels'].dtype == np.float32
    assert result['provenance']['valid_fraction'] == 1
    np.testing.assert_allclose(result['pixels'][0], (2000 - 1105) / 1809, rtol=1e-6)
    assert result['provenance']['band_order'][6:8] == ['nir', 'nir08']
    assert result['provenance']['platform'] == 'sentinel-2c'
    assert result['provenance']['aoi'] == 'central-valley-public-example'
    assert result['provenance']['center'] == pytest.approx([-120.6013, 37.5356], abs=0.001)


def test_quality_rejection_and_missing_metadata(tmp_path, monkeypatch):
    """Reject cloudy chips and missing offsets instead of inventing usable input."""
    item = scene(tmp_path, monkeypatch, scl=9)
    with pytest.raises(ServiceError, match='insufficient_valid_pixels'):
        chip.read_chip(item)
    del item['assets']['blue']['raster:bands'][0]['offset']
    with pytest.raises(ServiceError, match='missing_radiometry'):
        chip.read_chip(item)


def test_zero_offset(tmp_path, monkeypatch):
    """Honor zero-valued asset offsets rather than applying a hardcoded correction."""
    result = chip.read_chip(scene(tmp_path, monkeypatch, offset=0))
    np.testing.assert_allclose(result['pixels'][0], (3000 - 1105) / 1809, rtol=1e-6)


def test_catalog_complete_order_and_candidate_rejection(monkeypatch):
    """Try newest scenes first and carry rejected-candidate reasons forward."""
    class Search:
        def items(self):
            """Provide a minimal deterministic catalog iterator for the test double."""
            return iter([{'id': 'a'}, {'id': 'b'}])
    monkeypatch.setattr(chip, '_query_items', lambda **kw: [
        {'id': 'a', 'properties': {'datetime': '2026-06-01T00:00:00Z'}},
        {'id': 'b', 'properties': {'datetime': '2026-06-02T00:00:00Z'}}])
    calls = []
    def read(item):
        """Reject the newer synthetic item and accept the older candidate."""
        calls.append(item['id'])
        if item['id'] == 'b':
            raise ServiceError('insufficient_valid_pixels')
        return {'pixels': 'accepted', 'provenance': {}}
    monkeypatch.setattr(chip, 'read_chip', read)
    result = chip.select_scene(start=datetime(2026, 6, 1, tzinfo=UTC),
                               end=datetime(2026, 7, 1, tzinfo=UTC))
    assert calls == ['b', 'a']
    assert result['provenance']['rejections'] == [{'item_id': 'b', 'reason': 'insufficient_valid_pixels'}]


def test_bad_time_and_untrusted_asset():
    """Fail unsupported collections and naive time bounds before remote reading."""
    with pytest.raises(ValueError):
        chip.select_scene(start=datetime(2026, 1, 1), end=datetime(2026, 2, 1))
    with pytest.raises(ServiceError):
        chip.read_chip({'collection': 'other'})
