# Clay initialization and use in v0.4

Author: Edward Hartnett, Intelligent Data Design, Inc.

## Status and purpose

This guide describes the existing Demeter Clay adapter and its planned role in v0.4 Sprint 1. As of 2026-12-11, the adapter is implemented but real-checkpoint inference, secure ML installation, training-radiometry validation, and CPU/GPU acceptance remain unfinished v0.3 work. The v0.4 detector, index summaries, and calibration CLI are planned, not implemented. Examples below explain the interfaces; they are not evidence of successful inference.

The accepted [v0.4 Sprint 1 plan](https://github.com/captainkirk99/demeter/blob/main/docs/plan/v0.4-sprint1-change-detection.md) defines the detector and acceptance criteria. The [README status](https://github.com/captainkirk99/demeter/blob/main/README.md) records the ML dependency blocker. Do not install the currently blocked embedding extra or draft lockfile merely to run these examples. Secure replacement dependencies and their compatibility must be resolved first, in a separate ML environment from the stacchip development environment.

Clay is a frozen feature extractor. Each accepted satellite chip becomes one numerical representation; a separate detector compares those representations through time. Clay does not receive the observation history, train on the field, classify flood/fire/crop health, or generate alert text in this sprint.

## Actual implementation files

[model.py](https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/model.py) implements checkpoint verification, initialization, datacube construction, frozen inference, CLS extraction, and numerical comparisons.

[chip.py](https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/chip.py) implements bounded Earth Search scene selection, alignment, radiometry, quality screening, and model-input standardization.

[embedding/__init__.py](https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/__init__.py) pins the checkpoint hash, upstream revision, preprocessing and conditioning identifiers. [clay15-metadata.yaml](https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/data/clay15-metadata.yaml) supplies the band order, wavelengths, means, and standard deviations.

[cli.py](https://github.com/captainkirk99/demeter/blob/main/src/demeter/embedding/cli.py) connects selection, initialization, repeated inference, and unsigned JSON output. [store/records.py](https://github.com/captainkirk99/demeter/blob/main/src/demeter/store/records.py) persists and retrieves the resulting vectors and provenance. There is no detector source file to link yet; its proposed location is `src/demeter/detection/baseline.py`.

## Initialize the frozen encoder

The public entry point is `load_encoder(checkpoint: Path, *, device: str) -> object` in model.py. The checkpoint must already exist locally; Demeter does not automatically download it. `verify_checkpoint` streams its SHA-256 and rejects anything other than the pinned artifact before deserialization.

```python
from pathlib import Path
from demeter.embedding import CHECKPOINT_SHA256, UPSTREAM_REVISION
from demeter.embedding.model import load_encoder

checkpoint = Path("/absolute/local/path/clay-v1.5.ckpt")
device = "cpu"
encoder = load_encoder(checkpoint, device=device)
```

The expected checkpoint SHA-256 is `21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0`. The upstream source revision is `f14e698f3c237cabf8d28dec669a362d66625381`. Use Demeter's wrapper rather than copying a bare checkpoint-loading call: the wrapper enforces the checksum, serializes construction, and suppresses an upstream teacher's automatic pretrained-weight download.

Internally, the existing loader makes this call inside its scoped offline-teacher adapter. This is an excerpt, not a standalone initialization recipe:

```python
module = ClayMAEModule.load_from_checkpoint(
    str(checkpoint), map_location='cpu', strict=True, weights_only=False,
    model_size='large', metadata_path=str(metadata_path), mask_ratio=0.0,
    shuffle=False, dolls=[16, 32, 64, 128, 256, 768, 1024],
    doll_weights=[1, 1, 1, 1, 1, 1, 1])
encoder = module.model.encoder
```

`strict=True` requires checkpoint parameters to match. `weights_only=False` enables trusted-checkpoint deserialization only after the checksum gate; do not use it for arbitrary downloaded files. The temporary adapter forces `timm.create_model` to use `pretrained=False` during construction, then restores the original callable. The complete checkpoint still has to restore strictly. This is not permission to bypass the unresolved dependency-security gate.

Demeter retains only the encoder, releases the module's teacher/decoder references, calls `eval().requires_grad_(False)`, and transfers the encoder to the explicitly requested `cpu` or `cuda` device as float32. CUDA unavailability is an error, not a silent CPU fallback. Mask ratio zero and shuffle disabled select the unmasked inference path; no optimizer or training loop is created.

## Prepare one physically meaningful chip

The existing reader searches Earth Search v1 `sentinel-2-c1-l2a` over the packaged public Central Valley polygon, but reads only one 256×256 context chip near its centroid. At 10 m per pixel this covers approximately 2.56 km on each side. It is neither a whole-valley representation nor a polygon-masked farmer's field.

The ten-band order is `blue, green, red, rededge1, rededge2, rededge3, nir, nir08, swir16, swir22`: Sentinel-2 B02, B03, B04, B05, B06, B07, B08, B8A, B11, B12. B08 and B8A are distinct. Twenty-metre bands are aligned to the ten-metre grid; interpolation creates no new spatial detail.

The reader removes raw nodata, applies each asset's scale/offset, converts physical surface reflectance to 10000×reflectance, and standardizes by the pinned per-band means and standard deviations. Training-radiometry compatibility remains an open acceptance gate. SCL classes 4, 5, and 6 and finite data in all bands must jointly cover at least 95% of the chip. Invalid locations become zero only after standardization, equivalent to a mean fill. The valid mask is recorded by Demeter, not supplied as an extra Clay pixel-mask input.

```python
from datetime import datetime, timezone
from demeter.embedding.chip import select_scene

chip = select_scene(
    start=datetime(2026, 6, 1, tzinfo=timezone.utc),
    end=datetime(2026, 12, 1, tzinfo=timezone.utc),
)
pixels = chip["pixels"]
valid_mask = chip["valid_mask"]
provenance = chip["provenance"]
assert pixels.shape == (10, 256, 256)
assert valid_mask.shape == (256, 256)
```

This example performs live catalog/raster access and can legitimately fail for unavailable or unusable observations. The dates are illustrative, not verified event coverage. An explicit `item_id` can be passed to `select_scene` to reproduce a selected item within the same query interval. It still searches paginated catalog results, enforces caps, and checks quality; it is not an arbitrary URL loader. No provider or paid-access fallback is allowed.

## Build the datacube and run Clay

The input is a dictionary, not positional chip/timestamp/wavelength arguments. `build_datacube` reads wavelengths from the pinned metadata and puts tensors on the same device as the encoder. Wavelengths are in micrometres and ground sample distance in metres.

```python
from demeter.embedding.model import build_datacube, embed_chip

datacube = build_datacube(chip, device=device)
assert tuple(datacube["pixels"].shape) == (1, 10, 256, 256)
assert tuple(datacube["waves"].shape) == (10,)
assert tuple(datacube["time"].shape) == (1, 4)
assert tuple(datacube["latlon"].shape) == (1, 4)
assert datacube["gsd"].item() == 10.0
embedding = embed_chip(encoder, datacube)
assert embedding.shape == (1, 1024)
```

Time and location tensors are deliberately all zero under `conditioning='omitted-zero-v1'`. They do not encode the true date and coordinates. The real acquisition timestamp and chip center remain in provenance. Do not insert a new date/location encoding without changing and validating the processing contract.

The existing inference boundary uses `torch.inference_mode()`, highest float32 matmul precision, and disabled TF32. It checks finite inputs, calls the encoder, validates the token layout, and extracts CLS rather than averaging patch tokens. The essential operations are:

```python
with torch.inference_mode():
    tokens, *_ = encoder(datacube)
embedding = tokens[:, 0, :].detach().cpu().numpy().copy()
```

Use `embed_chip`, not just this excerpt, in application code: its `encoder_tokens` helper requires the full token shape `[1,1025,1024]` for this single chip and rejects nonfinite outputs. The result is one unnormalized float32 vector. No component is assigned a crop-health, water, or burn meaning.

The CLI runs inference twice and checks numerical agreement before writing a successful schema-1 record. It records acquisition/quality/grid provenance, preprocessing `s2-c1-clay15-v1`, conditioning, model hashes, dimension, pooling, and the vector. CPU/GPU agreement and benchmarks are separate acceptance work, not implied by a successful import or tensor-shape assertion.

## Existing command-line path

After the secure ML environment and trusted local checkpoint are ready, the existing CLI can request a run as follows. The command is illustrative and has not been established as a successful California model run:

```sh
demeter-embed run --start 2026-06-01T00:00:00Z --end 2026-12-01T00:00:00Z --checkpoint /absolute/local/path/clay-v1.5.ckpt --device cpu --output artifacts/embedding/cpu.json
```

Create the output parent explicitly first. Use `--item-id` for a reviewed scene and `--device cuda` only when CUDA is deliberately selected. Initialization errors, insufficient quality, or a numerical mismatch must not become a stored normal observation. Existing `demeter-store init`, `ingest`, and `list` commands persist successful outputs; they do not implement detection. Do not commit checkpoints, imagery, full real-scene vectors, private field boundaries, credentials, or signed asset URLs.

## Planned v0.4 use: compare representations outside Clay

Sprint 1 adds a stdlib detector, not a new Clay initialization path. The planned method compares a target vector with the arithmetic mean of the latest 12 compatible, distinct acquisition times in the preceding 180 days, with at least 5 required. All baseline observations must precede the target strictly. Compatibility includes the field/context footprint, provider/collection/platform, grid, model and metadata hashes, preprocessing, conditioning, pooling, and dimensions. Matching 1024-element shapes alone is insufficient.

The following is an explanatory calculation on already selected compatible vectors, not an implemented Demeter detector or complete validation/error-handling routine:

```python
import math

def illustrative_cosine_change(target, prior_vectors):
    """Illustrate distance to a preselected compatible history, not event classification."""
    mean = [math.fsum(column) / len(prior_vectors)
            for column in zip(*prior_vectors)]
    dot = math.fsum(a * b for a, b in zip(target, mean))
    norm_target = math.sqrt(math.fsum(a * a for a in target))
    norm_mean = math.sqrt(math.fsum(b * b for b in mean))
    if not norm_target or not norm_mean:
        raise ValueError("Zero-norm representation")
    return min(2.0, max(0.0, 1.0 - dot / (norm_target * norm_mean)))
```

The implementer must additionally enforce vector length/finiteness, history selection, provenance compatibility, and explicit insufficient-history statuses. The planned frozen threshold is the nearest-rank 95th percentile of at least 20 causally computed scores from a separate earlier calibration interval; evaluation uses `score > threshold`. No future target or evaluation label may influence that calibration. Stored embeddings remain unchanged.

Spectral evidence is separate: planned schema-2 embedding output will carry versioned NDVI `(B08-B04)/(B08+B04)`, MNDWI `(B03-B11)/(B03+B11)`, and NBR `(B08-B12)/(B08+B12)` summaries from the same aligned physical reflectance and final quality mask. These indices must not be computed directly from standardized Clay pixels or decoded from embedding dimensions. SQLite schema 2 will persist them, leaving legacy rows without fabricated indices. These schema changes are not implemented yet.

A high Clay distance means unusual representation change, not necessarily deterioration or an identified cause. Index agreement can support interpretation but is not independent ground truth. The sprint requires documented vegetation/flood/burn events and controls and compares against index-only baselines. Whether the fixed chip supplies those cases, and whether Clay adds value, remain open questions. Alert semantics belong to v0.4 Sprint 2; SAR, broad regional validation, field-only aggregation, and active-fire/thermal detection are not delivered by this experiment.
