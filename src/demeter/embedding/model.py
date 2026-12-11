"""Checksum-gated, frozen Clay encoder adapter with no automatic downloads.

This is the only module that constructs the production Clay model. A trusted
local checkpoint is restored strictly while suppressing the teacher's hidden
weight download; only the encoder is retained, frozen, and moved to the chosen
device. build_datacube supplies standardized spectral pixels, wavelengths,
10 m ground sample distance, and deliberately zero time/location tensors.
embed_chip extracts a single unnormalized 1024-value CLS representation.

There is no training, temporal baseline, event classifier, or alert generation
here. Quality screening belongs to chip.py; storage and later change detection
consume the vector and its contract separately. Real-checkpoint compatibility,
radiometry, and CPU/GPU acceptance remain gates, not guarantees of this adapter.
See docs/clay_v0_4.md for initialization examples and the planned detector role.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import hashlib
import importlib
import importlib.metadata
import threading
import time
from importlib.resources import as_file, files
from pathlib import Path
from unittest.mock import patch

from demeter.embedding import CHECKPOINT_SHA256, UPSTREAM_REVISION, metadata_sha256, sensor_metadata
from demeter.stac.transport import ServiceError

_LOAD_LOCK = threading.Lock()


def require_embedding() -> None:
    """Fail actionably before networking when the optional ML install is absent."""
    try:
        importlib.import_module('torch')
        importlib.import_module('claymodel.module')
    except ImportError:
        raise ServiceError('install_embedding_extra_in_separate_environment') from None


def verify_checkpoint(checkpoint: Path) -> dict:
    """Hash a local file before deserialization; reject any unrecognized artifact."""
    started = time.perf_counter()
    with checkpoint.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != CHECKPOINT_SHA256:
        raise ServiceError('checkpoint_hash_mismatch')
    return {'checkpoint_sha256': digest, 'hash_seconds': time.perf_counter() - started,
            'checkpoint_bytes': checkpoint.stat().st_size}


def _device(device):
    """Validate explicit cpu/cuda selection; raise instead of falling back from CUDA."""
    import torch

    if device not in ('cpu', 'cuda'):
        raise ValueError('Device must be cpu or cuda')
    if device == 'cuda' and not torch.cuda.is_available():
        raise ServiceError('cuda_unavailable')
    return device


def load_encoder(checkpoint: Path, *, device: str) -> object:
    """Strictly restore the trusted v1.5 checkpoint and return only its encoder.

    checkpoint is an existing local Path whose SHA-256 must match the pinned
    artifact before deserialization. device is explicitly 'cpu' or 'cuda';
    unavailable CUDA raises ServiceError rather than selecting another device.
    The returned encoder is eval-mode float32 with gradients disabled and
    demeter_metrics containing hash/load/transfer measurements.

    Teacher construction is serialized and temporarily forced offline; its
    weights must still restore strictly. Only the verified checkpoint may use
    Lightning's trusted-pickle path. No installed upstream files are modified.
    Missing dependencies, hash mismatch and unsupported devices fail explicitly;
    loading errors do not authorize a different checkpoint or relaxed restoration.
    """
    verification = verify_checkpoint(checkpoint)
    require_embedding()
    import torch
    from claymodel.module import ClayMAEModule
    import claymodel.model as upstream

    _device(device)
    started = time.perf_counter()
    with _LOAD_LOCK, as_file(files('demeter.embedding').joinpath('data/clay15-metadata.yaml')) as metadata_path:
        create = upstream.timm.create_model
        def offline_teacher(*args, **kwargs):
            """Construct the checkpoint's teacher architecture without a weight download."""
            kwargs['pretrained'] = False
            return create(*args, **kwargs)
        with patch.object(upstream.timm, 'create_model', offline_teacher):
            module = ClayMAEModule.load_from_checkpoint(
                str(checkpoint), map_location='cpu', strict=True, weights_only=False,
                model_size='large', metadata_path=str(metadata_path), mask_ratio=0.0,
                shuffle=False, dolls=[16, 32, 64, 128, 256, 768, 1024],
                doll_weights=[1, 1, 1, 1, 1, 1, 1])
        encoder = module.model.encoder
        del module
    encoder.eval().requires_grad_(False)
    verification['load_seconds'] = time.perf_counter() - started
    transfer = time.perf_counter()
    encoder.to(device=device, dtype=torch.float32)
    if device == 'cuda':
        torch.cuda.synchronize()
    verification['model_transfer_seconds'] = time.perf_counter() - transfer
    encoder.demeter_metrics = verification
    return encoder


def build_datacube(chip: dict, *, device: str) -> dict:
    """Build float32 encoder inputs; wavelengths use micrometres, gsd metres.

    Time and location conditioning are deliberately omitted as zero [B,4]
    tensors; the real acquisition and center remain in output provenance.
    """
    import numpy as np
    import torch

    _device(device)
    pixels = np.asarray(chip['pixels'])
    if pixels.shape != (10, 256, 256) or not np.isfinite(pixels).all():
        raise ServiceError('invalid_chip_tensor')
    metadata = sensor_metadata()
    return {
        'pixels': torch.tensor(pixels[None], dtype=torch.float32, device=device),
        'time': torch.zeros((1, 4), dtype=torch.float32, device=device),
        'latlon': torch.zeros((1, 4), dtype=torch.float32, device=device),
        'waves': torch.tensor([metadata['bands']['wavelength'][b] for b in metadata['band_order']],
                              dtype=torch.float32, device=device),
        'gsd': torch.tensor(10.0, dtype=torch.float32, device=device),
    }


def encoder_tokens(encoder: object, datacube: dict):
    """Run frozen float32 inference and validate the full 256-pixel token layout."""
    import torch

    for value in datacube.values():
        if not torch.isfinite(value).all():
            raise ServiceError('nonfinite_input')
    torch.set_float32_matmul_precision('highest')
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    with torch.inference_mode():
        tokens, *_ = encoder(datacube)
    if tuple(tokens.shape) != (datacube['pixels'].shape[0], 1025, 1024):
        raise ServiceError('unexpected_token_shape')
    if not torch.isfinite(tokens).all():
        raise ServiceError('nonfinite_embedding')
    return tokens


def embed_chip(encoder: object, datacube: dict):
    """Return the unnormalized CLS-token embedding as float32 NumPy [B,1024]."""
    return encoder_tokens(encoder, datacube)[:, 0, :].detach().cpu().numpy().copy()


def compare_vectors(first, second, *, same_device: bool = False) -> dict:
    """Check finite CLS vectors using numeric tolerances and cosine similarity."""
    import numpy as np

    a, b = np.asarray(first, dtype='float64'), np.asarray(second, dtype='float64')
    if a.shape != b.shape or a.size != 1024 or not np.isfinite(a).all() or not np.isfinite(b).all():
        return {'passed': False, 'reason': 'invalid_vectors'}
    a, b = a.ravel(), b.ravel()
    denominator = np.linalg.norm(a) * np.linalg.norm(b)
    cosine = float(np.dot(a, b) / denominator) if denominator else 0.0
    rtol, atol = (1e-5, 1e-6) if same_device else (1e-3, 1e-4)
    return {'passed': bool(np.allclose(a, b, rtol=rtol, atol=atol) and cosine >= 0.9999),
            'max_absolute_difference': float(np.max(np.abs(a - b))),
            'cosine_similarity': cosine, 'rtol': rtol, 'atol': atol}


def environment() -> dict:
    """Return selected dependency versions and resource hashes, never env vars."""
    versions = {}
    for package in ('demeter-crop-health', 'claymodel', 'torch', 'torchvision', 'lightning', 'numpy', 'rasterio'):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {'upstream_revision': UPSTREAM_REVISION, 'metadata_sha256': metadata_sha256(),
            'checkpoint_sha256': CHECKPOINT_SHA256, 'versions': versions, 'precision': 'float32-tf32-disabled'}
