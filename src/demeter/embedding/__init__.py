"""Optional Clay v1.5 single-chip inference for the public California Central Valley example.

This package separates physical input preparation (chip), frozen encoder
inference (model), orchestration (cli), and device measurements (benchmark).
Clay produces one unnormalized 1024-value CLS vector, not a crop-health label.
Constants here bind that vector to a checkpoint, upstream code revision,
normalization metadata, and explicit zero time/location conditioning contract.

Install the embedding extra separately from the stacchip dev environment,
only after the dependency-security blocker documented in README is resolved.
No model or imagery is downloaded by importing this package. Source-level
interfaces do not establish that real inference acceptance has passed.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import hashlib
import json
from importlib.resources import files

UPSTREAM_REVISION = 'f14e698f3c237cabf8d28dec669a362d66625381'
CHECKPOINT_SHA256 = '21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0'
PREPROCESSING_VERSION = 's2-c1-clay15-v1'
CONDITIONING = 'omitted-zero-v1'


def metadata_bytes() -> bytes:
    """Return the packaged upstream metadata, reformatted as JSON-compatible YAML."""
    return files(__package__).joinpath('data/clay15-metadata.yaml').read_bytes()


def sensor_metadata() -> dict:
    """Return the pinned Sentinel-2 band order and DN-scale training statistics."""
    return json.loads(metadata_bytes())['sentinel-2-l2a']


def metadata_sha256() -> str:
    """Return the SHA-256 of the installed metadata resource."""
    return hashlib.sha256(metadata_bytes()).hexdigest()
