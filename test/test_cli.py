"""Test STAC CLI contracts before the separate Clay inference stage, offline."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
from datetime import UTC, datetime

import pytest

from demeter.stac import cli
from demeter.stac.catalog import write_manifest
from demeter.stac.schema import PAIRS, load_example_feature, read_manifest


def results(complete=True):
    """Return synthetic complete/failed results for every configured catalog route."""
    return [{'provider': p, 'collection': c, 'items': [], 'status': 'empty' if complete else 'error',
             'complete': complete, 'query_start': '2026-11-01T00:00:00Z', 'query_end': '2026-12-01T00:00:00Z'}
            for p, c in PAIRS]


@pytest.mark.parametrize('complete,expected', [(True, 0), (False, 1)])
def test_search_and_manifest_exit(monkeypatch, tmp_path, complete, expected):
    """Write the public experiment AOI and distinguish complete searches by exit code."""
    monkeypatch.setattr(cli, 'search_all', lambda **kwargs: results(complete))
    destination = tmp_path / 'manifest.json'
    assert cli.main(['search', '--start', '2026-11-01T00:00:00Z', '--end', '2026-12-01T00:00:00Z',
                     '--output', str(destination)]) == expected
    assert read_manifest(destination)['aoi'] == load_example_feature()


@pytest.mark.parametrize('args', [[], ['search'], ['search', '--start', '2026-12-01', '--end', '2026-12-09T00:00:00Z', '--output', 'x']])
def test_argparse_failures(args):
    """Return argparse usage failures for missing arguments or timezone information."""
    with pytest.raises(SystemExit) as error:
        cli.main(args)
    assert error.value.code == 2


def test_bad_input_paths_and_bounds(tmp_path):
    """Reject missing files, reversed intervals and nonfinite watch durations."""
    assert cli.main(['probe', '--input', str(tmp_path / 'missing'), '--output', str(tmp_path / 'out')]) == 2
    assert cli.main(['search', '--start', '2026-12-09T00:00:00Z', '--end', '2026-12-01T00:00:00Z', '--output', str(tmp_path / 'out')]) == 2
    assert cli.main(['watch', '--state', str(tmp_path / 'state'), '--duration-hours', 'nan', '--interval-seconds', '900']) == 2
    assert cli.main(['report', '--state', str(tmp_path / 'missing'), '--output', str(tmp_path / 'out')]) == 2


def test_manifest_rejects_legacy_kansas_aoi(tmp_path):
    """Prevent reusing historical Kansas manifests as California observations."""
    from importlib.resources import files
    path = tmp_path / 'manifest.json'
    write_manifest(results(), path)
    manifest = json.loads(path.read_text())
    manifest['aoi'] = json.loads(files('demeter.stac').joinpath('data/kansas-example.geojson').read_text())
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='AOI'):
        read_manifest(path)


def test_manifest_rejects_wrong_aoi_and_duplicate_pairs(tmp_path):
    """Require exact experiment identity and one result per provider/collection."""
    path = tmp_path / 'manifest.json'
    write_manifest(results(), path)
    manifest = json.loads(path.read_text())
    manifest['aoi']['properties']['name'] = 'other field'
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        read_manifest(path)
    manifest['aoi'] = load_example_feature()
    manifest['results'][1] = manifest['results'][0]
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        read_manifest(path)


@pytest.mark.parametrize('status,expected', [('readable', 0), ('access_blocked', 1), ('missing_asset', 1)])
def test_probe_exits(monkeypatch, tmp_path, status, expected):
    """Keep inaccessible or missing assets from being reported as a passing probe."""
    path = tmp_path / 'manifest.json'
    write_manifest(results(), path)
    monkeypatch.setattr(cli, 'probe_assets', lambda manifest: {
        'schema_version': 1, 'results': [{'assets': [{'status': status}]}]})
    assert cli.main(['probe', '--input', str(path), '--output', str(tmp_path / 'access.json')]) == expected


@pytest.mark.parametrize('complete,expected', [(True, 0), (False, 1)])
def test_report_exits(monkeypatch, tmp_path, complete, expected):
    """Expose incomplete campaign coverage through the report command's exit status."""
    monkeypatch.setattr(cli, 'build_report', lambda path: {'schema_version': 1, 'campaign_complete': complete})
    assert cli.main(['report', '--state', 'unused', '--output', str(tmp_path / 'latency.json')]) == expected
