# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
from datetime import UTC, datetime

import pytest
import pystac

from demeter.stac.catalog import normalize_item
from demeter.stac.schema import PAIRS, load_example_aoi, parse_time, scrub, write_json


def test_aoi_and_pairs():
    aoi = load_example_aoi()
    assert aoi['type'] == 'Polygon'
    assert aoi['coordinates'][0][0] == [-97.51, 38.49]
    assert len(PAIRS) == 6
    assert ('earth-search', 'sentinel-2-c1-l2a') in PAIRS
    assert ('earth-search', 'sentinel-2-l2a') not in PAIRS


def test_time_and_redaction(tmp_path):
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
    item = pystac.Item('example', load_example_aoi(), [-97.51, 38.49, -97.49, 38.51], None,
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
