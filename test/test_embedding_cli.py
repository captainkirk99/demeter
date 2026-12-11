"""Test the Clay CLI's output/error contracts with fake models and no downloads."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from demeter.embedding import chip, cli, model
from demeter.stac.transport import ServiceError


def arguments(tmp_path, command='run'):
    """Build valid CLI arguments referencing a disposable fake checkpoint/output."""
    checkpoint = tmp_path / 'local.ckpt'
    checkpoint.write_bytes(b'fixture')
    result = [command, '--start', '2026-06-01T00:00:00Z', '--end', '2026-12-10T00:00:00Z',
              '--checkpoint', str(checkpoint), '--output', str(tmp_path / 'output.json')]
    return result + (['--device', 'cpu'] if command == 'run' else ['--cpu-hourly-usd', '1', '--gpu-hourly-usd', '2'])


def fake_install(monkeypatch):
    """Replace ML installation and checksum gates for orchestration-only tests."""
    monkeypatch.setattr(model, 'require_embedding', lambda: None)
    monkeypatch.setattr(model, 'verify_checkpoint', lambda path: {})


def test_run_output_and_provenance(tmp_path, monkeypatch):
    """Preserve provenance and CLS dimensions without writing input pixels."""
    fake_install(monkeypatch)
    monkeypatch.setattr(chip, 'select_scene', lambda **kw: {'provenance': {'item_id': 'synthetic'}})
    monkeypatch.setattr(model, 'load_encoder', lambda *args, **kw: SimpleNamespace(demeter_metrics={}))
    monkeypatch.setattr(model, 'build_datacube', lambda *args, **kw: {})
    monkeypatch.setattr(model, 'embed_chip', lambda *args: np.ones((1, 1024), dtype='float32'))
    assert cli.main(arguments(tmp_path)) == 0
    result = json.loads((tmp_path / 'output.json').read_text())
    assert result['status'] == 'ok' and result['pooling'] == 'cls'
    assert len(result['embedding']) == result['embedding_dimension'] == 1024
    assert result['conditioning'] == 'omitted-zero-v1'
    assert result['item_id'] == 'synthetic'
    assert 'pixels' not in result


def test_missing_extra_has_actionable_result(tmp_path, monkeypatch):
    """Return actionable installation failure without emitting a fake embedding."""
    def missing():
        """Simulate an absent optional ML installation before any acquisition."""
        raise ServiceError('install_embedding_extra_in_separate_environment')
    monkeypatch.setattr(model, 'require_embedding', missing)
    assert cli.main(arguments(tmp_path)) == 2
    result = json.loads((tmp_path / 'output.json').read_text())
    assert result['reason'] == 'install_embedding_extra_in_separate_environment'
    assert 'embedding' not in result


def test_rejections_retained_and_sanitized(tmp_path, monkeypatch):
    """Retain scene-quality rejection evidence in a failed run result."""
    fake_install(monkeypatch)
    def unavailable(**kwargs):
        """Simulate a search that found no chip meeting the quality policy."""
        exc = ServiceError('no_usable_scene')
        exc.rejections = [{'item_id': 'public', 'reason': 'insufficient_valid_pixels'}]
        raise exc
    monkeypatch.setattr(chip, 'select_scene', unavailable)
    assert cli.main(arguments(tmp_path)) == 1
    result = json.loads((tmp_path / 'output.json').read_text())
    assert result['rejections'][0]['reason'] == 'insufficient_valid_pixels'
    assert 'embedding' not in result


@pytest.mark.parametrize('value', ['nan', 'inf', '-1'])
def test_invalid_prices_without_network(tmp_path, value):
    """Reject invalid benchmark prices before accessing models or catalogs."""
    args = arguments(tmp_path, 'benchmark')
    args[-3] = value
    assert cli.main(args) == 2


def test_help_and_imports_do_not_import_torch():
    """Keep CLI help importable in a lightweight installation without PyTorch."""
    result = subprocess.run([sys.executable, '-c',
        'import sys; from demeter.embedding.cli import parser; '
        'parser().format_help(); assert "torch" not in sys.modules'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
