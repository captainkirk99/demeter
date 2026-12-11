"""Test Sentinel-1 chip feasibility with fakes; no Clay SAR inference is claimed."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
import sys
import types

import pytest

from demeter.stac import sar_chip
from demeter.stac.schema import write_json


def record(item_id='s1-iw', dt='2026-12-01T00:00:00Z'):
    """Create a normalized synthetic IW GRD record with unsigned VV metadata."""
    return {'provider': 'copernicus-dataspace', 'collection': 'sentinel-1-grd', 'id': item_id,
            'datetime': dt, 'end_datetime': dt, 'instrument_mode': 'IW', 'orbit_state': 'descending',
            'polarizations': ['VV', 'VH'], 'product_type': 'IW_GRDH_1S',
            'geometry': {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]},
            'bbox': [0, 0, 1, 1],
            'assets': {'vv': {'href': 's3://eodata/x-vv-cog.tiff', 'type': 'image/tiff',
                              'roles': ['data'], 'projection': {'proj:shape': [2560, 2560]}}}}


def manifest(*records):
    """Wrap synthetic SAR records as a single-route feasibility manifest."""
    return {'schema_version': 1,
            'results': [{'provider': 'copernicus-dataspace', 'collection': 'sentinel-1-grd',
                         'items': list(records)}]}


def fake_stacchip(monkeypatch, indexer_ok=True, chip_ok=True):
    """Install configurable stacchip doubles without opening remote rasters."""
    class Indexer:
        def __init__(self, item, nodata_mask=None, chip_size=256):
            """Retain item/mask arguments and configure synthetic projection validity."""
            self.item = item
            self.nodata_mask = nodata_mask
            self._shape = [512, 512] if indexer_ok else None

        @property
        def shape(self):
            """Return a synthetic raster shape or simulate missing projection metadata."""
            if not indexer_ok:
                raise ValueError('Could not determine proj:shape')
            return self._shape

        @property
        def size(self):
            """Report four available synthetic chips."""
            return 4

        @property
        def x_size(self):
            """Report two synthetic chips along the horizontal grid axis."""
            return 2

        def create_index(self):
            """Build a four-row fake index or simulate indexer failure."""
            if not indexer_ok:
                raise ValueError('no proj')
            return types.SimpleNamespace(num_rows=4)

    class Chipper:
        def __init__(self, indexer, assets=None):
            """Retain the fake indexer without opening any data assets."""
            self.indexer = indexer

        def __len__(self):
            """Return the number of synthetic chips available from the indexer."""
            return self.indexer.size

        def __getitem__(self, index):
            """Return a bounded uint16 chip or simulate credentialed storage failure."""
            if not chip_ok:
                raise OSError('s3 read failed')
            import numpy as np
            return 0, index, np.zeros((256, 256), dtype='uint16')

    indexer_mod = types.ModuleType('stacchip.indexer')
    indexer_mod.NoDataMaskChipIndexer = Indexer
    chipper_mod = types.ModuleType('stacchip.chipper')
    chipper_mod.Chipper = Chipper
    monkeypatch.setitem(sys.modules, 'stacchip', types.ModuleType('stacchip'))
    monkeypatch.setitem(sys.modules, 'stacchip.indexer', indexer_mod)
    monkeypatch.setitem(sys.modules, 'stacchip.chipper', chipper_mod)


def test_item_from_record_round_trip():
    """Restore SAR properties and asset projection without accepting optical records."""
    item = sar_chip.item_from_record(record())
    assert item.id == 's1-iw' and item.collection_id == 'sentinel-1-grd'
    assert item.properties['sar:instrument_mode'] == 'IW'
    assert item.properties['sar:polarizations'] == ['VV', 'VH']
    assert item.assets['vv'].href == 's3://eodata/x-vv-cog.tiff'
    assert item.assets['vv'].extra_fields['proj:shape'] == [2560, 2560]
    with pytest.raises(ValueError):
        sar_chip.item_from_record({**record(), 'collection': 'sentinel-2-l2a'})


def test_newest_iw_record_selection():
    """Select newest or explicitly named records and fail when no candidate exists."""
    older, newer = record('a', '2026-11-01T00:00:00Z'), record('b', '2026-12-01T00:00:00Z')
    selected = sar_chip.newest_iw_record(manifest(older, newer))
    assert selected['id'] == 'b'
    assert sar_chip.newest_iw_record(manifest(older, newer), 'a')['id'] == 'a'
    with pytest.raises(ValueError):
        sar_chip.newest_iw_record(manifest())
    with pytest.raises(ValueError):
        sar_chip.newest_iw_record(manifest(older), 'missing')


def test_chip_check_success(monkeypatch):
    """Report successful fake indexing/reading without exposing test credentials."""
    fake_stacchip(monkeypatch)
    monkeypatch.setenv('CDSE_S3_ACCESS_KEY', 'TESTKEY')
    monkeypatch.setenv('CDSE_S3_SECRET_KEY', 'TESTSECRET')
    result = sar_chip.s1_chip_check(record())
    assert result['indexer_ok'] and result['chip_reads_ok'] and result['n_chips'] == 4
    assert 'TESTKEY' not in json.dumps(result) and 'TESTSECRET' not in json.dumps(result)


def test_stacchip_dependency_imports():
    """Verify installed stacchip interfaces import without exercising remote reads."""
    from stacchip.chipper import Chipper
    from stacchip.indexer import NoDataMaskChipIndexer

    assert callable(Chipper) and callable(NoDataMaskChipIndexer)


@pytest.mark.parametrize('error,code', [
    (ImportError('incompatible dependency'), 'stacchip_dependency_incompatible'),
    (ModuleNotFoundError(name='stacchip'), 'stacchip_not_installed'),
    (ModuleNotFoundError(name='pyarrow'), 'stacchip_dependency_missing'),
])
def test_chip_check_import_diagnostics(monkeypatch, error, code):
    """Distinguish absent, incompatible and transitively missing stacchip installs."""
    import builtins
    original = builtins.__import__

    def importing(name, *args, **kwargs):
        """Fail only stacchip imports while preserving normal Python imports."""
        if name.startswith('stacchip'):
            raise error
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', importing)
    assert sar_chip.s1_chip_check(record())['errors'] == [code]


def test_chip_check_indexer_failure(monkeypatch):
    """Keep projection/indexer failure separate from successful chip evidence."""
    fake_stacchip(monkeypatch, indexer_ok=False)
    monkeypatch.setenv('CDSE_S3_ACCESS_KEY', 'TESTKEY')
    monkeypatch.setenv('CDSE_S3_SECRET_KEY', 'TESTSECRET')
    result = sar_chip.s1_chip_check(record())
    assert not result['indexer_ok'] and not result['chip_reads_ok']
    assert result['errors'] and result['errors'][0].startswith('indexer:')


def test_chip_check_requires_credentials(monkeypatch):
    """Permit metadata indexing but prevent uncredentialed CDSE chip reads."""
    fake_stacchip(monkeypatch)
    monkeypatch.delenv('CDSE_S3_ACCESS_KEY', raising=False)
    monkeypatch.delenv('CDSE_S3_SECRET_KEY', raising=False)
    result = sar_chip.s1_chip_check(record())
    assert result['indexer_ok'] and not result['chip_reads_ok']
    assert 'missing_cdse_credentials' in result['errors']


def test_chip_check_chipper_failure(monkeypatch):
    """Preserve successful index evidence when subsequent chip reading fails."""
    fake_stacchip(monkeypatch, chip_ok=False)
    monkeypatch.setenv('CDSE_S3_ACCESS_KEY', 'TESTKEY')
    monkeypatch.setenv('CDSE_S3_SECRET_KEY', 'TESTSECRET')
    result = sar_chip.s1_chip_check(record())
    assert result['indexer_ok'] and not result['chip_reads_ok']
    assert result['errors'][0].startswith('chipper:')


def test_cli_s1_chip_check(monkeypatch, tmp_path):
    """Map passing/failed chip evidence and invalid manifests to CLI exit codes."""
    from demeter.stac import cli
    manifest_path = tmp_path / 'manifest.json'
    write_json(manifest(record()), manifest_path)
    # read_manifest enforces all configured routes; use a full manifest.
    import json as jsonlib
    from demeter.stac.schema import PAIRS, load_example_feature
    manifest_path.write_text(jsonlib.dumps({
        'schema_version': 1, 'aoi': load_example_feature(),
        'results': [{'provider': p, 'collection': c,
                     'items': [record()] if c == 'sentinel-1-grd' else []}
                    for p, c in PAIRS]}))
    monkeypatch.setattr(cli, 's1_chip_check',
                        lambda record, **kw: {'indexer_ok': True, 'chip_reads_ok': True})
    out = tmp_path / 'chipcheck.json'
    assert cli.main(['s1-chip-check', '--input', str(manifest_path), '--output', str(out)]) == 0
    assert json.loads(out.read_text())['check']['chip_reads_ok']
    monkeypatch.setattr(cli, 's1_chip_check',
                        lambda record, **kw: {'indexer_ok': False, 'chip_reads_ok': False})
    assert cli.main(['s1-chip-check', '--input', str(manifest_path), '--output', str(out)]) == 1
    assert cli.main(['s1-chip-check', '--input', str(tmp_path / 'none'), '--output', str(out)]) == 2
