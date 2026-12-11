"""Test the Clay adapter contract with fakes or a tiny optional untrained encoder.

No pretrained checkpoint is loaded; skipped ML tests are not live acceptance.
"""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from demeter.embedding import model
from demeter.stac.transport import ServiceError


def test_hash_rejected_before_import(tmp_path):
    """Reject unknown checkpoint bytes before importing or deserializing Clay."""
    path = tmp_path / 'untrusted.ckpt'
    path.write_bytes(b'not a checkpoint')
    with pytest.raises(ServiceError, match='checkpoint_hash_mismatch'):
        model.verify_checkpoint(path)


def test_build_cube_and_cls():
    """Check zero conditioning, tensor units/shapes and CLS rather than patch pooling."""
    torch = pytest.importorskip('torch', reason='requires optional embedding environment')
    chip = {'pixels': np.ones((10, 256, 256), dtype='float32')}
    cube = model.build_datacube(chip, device='cpu')
    assert cube['pixels'].shape == (1, 10, 256, 256)
    assert cube['time'].shape == cube['latlon'].shape == (1, 4)
    assert not cube['time'].any() and not cube['latlon'].any()
    assert cube['waves'].shape == (10,)
    assert cube['waves'][0].item() == pytest.approx(0.493)
    assert cube['gsd'].item() == 10
    def encoder(batch):
        """Return artificial tokens with CLS distinct from every patch token."""
        tokens = torch.full((1, 1025, 1024), 3.0)
        tokens[:, 0, :] = 2
        return tokens, None, None, None
    output = model.embed_chip(encoder, cube)
    assert output.shape == (1, 1024)
    np.testing.assert_array_equal(output, 2)
    cube['pixels'][0, 0, 0, 0] = float('nan')
    with pytest.raises(ServiceError, match='nonfinite_input'):
        model.embed_chip(encoder, cube)


def test_load_strict_no_teacher_download(monkeypatch, tmp_path):
    """Verify strict loader arguments and scoped teacher-download suppression."""
    torch = pytest.importorskip('torch', reason='requires optional embedding environment')
    path = tmp_path / 'trusted.ckpt'
    path.write_bytes(b'trusted fixture')
    monkeypatch.setattr(model, 'CHECKPOINT_SHA256', hashlib.sha256(path.read_bytes()).hexdigest())
    calls = []
    class Encoder:
        def eval(self):
            """Stand in for a module entering inference mode."""
            return self
        def requires_grad_(self, value):
            """Assert that the production loader freezes model parameters."""
            assert value is False
            return self
        def to(self, **kwargs):
            """Accept the requested device/dtype without moving a real model."""
            return self
    def create(name, **kwargs):
        """Record whether teacher construction attempted pretrained downloads."""
        calls.append(kwargs)
    fake_timm = SimpleNamespace(create_model=create)
    class Module:
        @classmethod
        def load_from_checkpoint(cls, checkpoint_path, **kwargs):
            """Validate loader configuration and simulate upstream teacher creation."""
            assert kwargs['strict'] is True
            assert kwargs['mask_ratio'] == 0
            assert kwargs['shuffle'] is False
            assert kwargs['model_size'] == 'large'
            assert Path(kwargs['metadata_path']).is_file()
            fake_timm.create_model('teacher', pretrained=True, num_classes=0)
            return SimpleNamespace(model=SimpleNamespace(encoder=Encoder()))
    monkeypatch.setitem(sys.modules, 'claymodel.module', SimpleNamespace(ClayMAEModule=Module))
    monkeypatch.setitem(sys.modules, 'claymodel.model', SimpleNamespace(timm=fake_timm))
    model.load_encoder(path, device='cpu')
    assert calls == [{'pretrained': False, 'num_classes': 0}]
    assert fake_timm.create_model is create


def test_tiny_upstream_encoder_without_weights():
    """Exercise upstream datacube/token APIs with a tiny untrained CPU model."""
    torch = pytest.importorskip('torch', reason='requires optional embedding environment')
    pytest.importorskip('claymodel', reason='requires optional embedding environment')
    from claymodel.model import Encoder
    torch.manual_seed(0)
    encoder = Encoder(mask_ratio=0, patch_size=8, shuffle=False, dim=32,
                      depth=1, heads=2, dim_head=16, mlp_ratio=2).eval()
    cube = model.build_datacube({'pixels': np.ones((10, 256, 256), dtype='float32')}, device='cpu')
    cube['pixels'] = cube['pixels'][:, :, :16, :16]
    with torch.inference_mode():
        tokens, *rest = encoder(cube)
    assert tokens.shape == (1, 5, 32)
    assert torch.isfinite(tokens).all()


def test_comparison_rejects_zero_and_different_vectors():
    """Require meaningful norms and numerical agreement in CLS comparisons."""
    comparison = model.compare_vectors(np.ones(1024), np.ones(1024))
    assert comparison['passed']
    assert not model.compare_vectors(np.zeros(1024), np.zeros(1024))['passed']
    assert not model.compare_vectors(np.ones(1024), -np.ones(1024))['passed']
