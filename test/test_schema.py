"""Test public experiment/provenance schemas used before and around Clay inputs."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
from datetime import UTC, datetime

import pytest
import pystac

from demeter.stac.catalog import normalize_item
from demeter.stac.schema import PAIRS, load_example_aoi, parse_time, scrub, write_json


def test_aoi_and_pairs():
    """Check the fixed Central Valley polygon, centroid and explicit catalog routes."""
    aoi = load_example_aoi()
    assert aoi['type'] == 'Polygon'
    assert aoi['coordinates'][0][0] == [-122.45, 40.2]
    assert len(aoi['coordinates'][0]) > 5
    assert aoi['coordinates'][0][0] == aoi['coordinates'][0][-1]
    from demeter.stac.schema import load_example_center, load_example_feature
    lon, lat = load_example_center()
    assert -121.5 < lon < -119.5 and 36.5 < lat < 38.5
    assert load_example_feature()['id'] == 'central-valley-public-example'
    assert len(PAIRS) == 7
    assert ('earth-search', 'sentinel-2-c1-l2a') in PAIRS
    assert ('earth-search', 'sentinel-2-l2a') not in PAIRS


def test_polygon_covers_representative_valley_cities():
    """Verify winding and inclusion of representative public valley locations."""
    ring = load_example_aoi()['coordinates'][0]
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))
    assert area > 0
    for lon, lat in [(-121.84, 39.73), (-121.49, 38.58), (-121.29, 37.96),
                     (-120.48, 37.30), (-119.79, 36.74), (-119.02, 35.37)]:
        inside = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
        assert inside, (lon, lat)


def test_time_and_redaction(tmp_path):
    """Normalize aware UTC timestamps and strip signed URLs during atomic output."""
    assert parse_time('2026-12-09T01:00:00+01:00') == datetime(2026, 12, 9, tzinfo=UTC)
    with pytest.raises(ValueError):
        parse_time('2026-12-09')
    value = scrub({'href': 'https://example.org/a?sig=SECRET&token=OTHER', 'error': 'failed https://x/a?sig=SECRET'})
    assert 'SECRET' not in json.dumps(value)
    destination = tmp_path / 'result.json'
    write_json(value, destination)
    assert json.loads(destination.read_text()) == value
    assert not list(tmp_path.glob('*.tmp'))


def test_normalize_interval_and_missing_metadata():
    """Preserve MODIS intervals and missing asset metadata rather than inventing it."""
    item = pystac.Item('example', load_example_aoi(), [-122.45, 35.0, -118.75, 40.2], None,
                       {'start_datetime': '2026-11-01T00:00:00Z', 'end_datetime': '2026-11-08T00:00:00Z'},
                       collection='modis-09A1-061')
    item.add_asset('hdf', pystac.Asset('https://modiseuwest.blob.core.windows.net/x.hdf?sig=SECRET'))
    result = normalize_item('planetary-computer', item, observed_at=datetime.now(UTC))
    assert result['datetime'] is None
    assert result['end_datetime'] == '2026-11-08T00:00:00Z'
    assert result['created'] is None
    assert result['assets']['hdf']['raster:bands'] is None
    assert 'sur_refl_b01' in result['missing_assets']
    assert 'SECRET' not in json.dumps(result)
