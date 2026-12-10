![Demeter](docs/images/demeter.png)

# demeter
Using Clay Earth Foundation Model to look at crop health, flooding, and fire.

Demeter is a free, ad-supported web service: a farmer draws their field on a map and receives an email when public satellite imagery (Sentinel-1/2, Landsat, MODIS) shows a change in crop health, flooding, or fire. See [docs/prfaq.md](docs/prfaq.md), [docs/prd.md](docs/prd.md), [docs/design.md](docs/design.md), and [docs/roadmap.md](docs/roadmap.md).

## Current state (2026-12-10)

**v0.3 sprint 1 is partially implemented; v0.2 still has unfinished
acceptance work.** Package metadata is now `0.3.0.dev0`, not a release
or a claim of sprint completion. There is no web service, field registry,
validated end-to-end embedding pipeline, change detection, or alerting.

### Working ingestion tools

- `demeter-stac` (`src/demeter/stac/`) queries seven provider/product
  STAC routes, reads bounded raster windows, and runs a restartable
  SQLite first-seen timing campaign over a fixed public Kansas polygon.
- Credentialed Sentinel-1 VV/VH bounded reads passed on 2026-12-10
  using a free Copernicus Data Space account. The other expected-readable
  routes also passed their access probes. Earth Search Landsat remains
  requester-pays blocked; there is no paid fallback. These probes prove
  transport/decoding, not model readiness. See [docs/data.md](docs/data.md).
- Existing generated STAC API documentation is available at
  <https://captainkirk99.github.io/demeter/> (source:
  [docs/api/index.html](docs/api/index.html)). It does not yet cover the
  new embedding modules; the local pydoc freshness check currently fails
  on `demeter.html`. Recursive module/CLI discovery and regeneration
  remain part of the sprint work.

### Embedding work in progress

- The accepted [v0.3 sprint 1 plan](docs/plan/v0.3-sprint1-chip-to-embedding-path.md)
  specifies Earth Search Sentinel-2 Collection 1, bounded Rasterio reads,
  ten aligned bands, a 256×256 chip at 10 m, and a single 1024-value
  Clay v1.5 CLS-token embedding. Storage and detection remain later work.
- New source under `src/demeter/embedding/` includes the optical chip
  reader and drafts of the frozen model adapter, `demeter-embed` CLI,
  and CPU/CUDA benchmark harness. These are not yet an accepted pipeline.
- A live read produced a usable ten-band chip over the public example:
  `S2C_T14SPH_20261109T171526_L2A`, acquired
  `2026-11-09T17:23:09.670Z`. It passed the spike's SCL 4/5/6 policy with
  100% jointly valid pixels. Fifteen newer candidates were rejected for
  raster-read failures or insufficient quality; there was no provider
  substitution. Unsigned provenance is local at
  `artifacts/embedding/chip-provenance.json`; pixels were not persisted.
  This proves this reader's quality gate passed, not that the chip's
  radiometry has been validated against Clay training inputs.
- Optional ML packaging and a hash-locked dependency file have been
  drafted, but **do not install the current embedding extra or
  `requirements-embedding.lock` yet**. An OSV audit found published
  vulnerabilities in the initial PyTorch 2.7.1 and Lightning 2.5.2 pins,
  including checkpoint-loading issues; that installation was stopped.
- Approval is pending to replace those pins with PyTorch 2.15.0,
  torchvision 0.29.2, and Lightning 2.6.6. Those candidates returned no
  OSV advisories in the 2026-12-10 check, but their clean installation
  and Clay compatibility have not been verified. The existing stacchip
  dev environment and the new ML environment must remain separate.
- The approximately 5.16 GB checkpoint download was started locally;
  its completion and SHA-256 have not been verified. No real Clay
  inference, CPU/GPU numerical comparison, completed benchmark, or
  worker-strategy decision has been demonstrated. The machine has an
  RTX 3060 with 12 GB VRAM; hardware availability is not an inference
  acceptance result. Training-radiometry interpretation, data-license
  obligations, and documented compute-cost assumptions also remain open.

### Outstanding gates and verification

- **v0.2 timing campaign:** a read-only check of `evidence/state.sqlite`
  still finds 19 complete polls spanning about 4.5 hours per original
  route, not the required seven days at ≥90% completeness. No CDSE polls
  are present; the seven-day gate applies to the original six routes.
  Saved state can be resumed with `watch`.
- **v0.2 SAR chip path:** `s1-chip-check` imports after the PyArrow
  compatibility pin, but the reconstructed item still fails stacchip's
  projection-extension assertion. The stacchip-versus-separate-reader
  decision is not settled. Raw GRD amplitude is not Clay-ready RTC data.
- **Latest local tests:** 103 offline tests passed on Python 3.13,
  three optional-ML tests skipped, and one live test deselected; pytest
  reported 180 warnings. Skipped ML tests do not establish model
  compatibility. Five chip-reader tests pass, and the existing STAC
  tests remain passing. Pydoc freshness is currently failing as noted
  above; packaging, installed-wheel checks, embedding CI, and the full
  CPU/GPU acceptance gates remain unfinished.
- Existing CI explicitly selects Python 3.12 and 3.13 for STAC tests;
  live STAC checks are manually dispatched. The new embedding CI and
  documentation integration have not yet been added. No commit or
  push has been made for the in-progress sprint.

## Usage

Requires Python 3.12–3.13.

```sh
pip install -e .
demeter-stac search --start <ISO> --end <ISO> --output manifest.json
demeter-stac probe --input manifest.json --output probe.json
demeter-stac watch --state state.sqlite --duration-hours 168 --interval-seconds 900
demeter-stac report --state state.sqlite --output latency.json
demeter-stac s1-chip-check --input manifest.json --output chipcheck.json
```

Sentinel-1 pixel reads need a free Copernicus Data Space account: export
`CDSE_S3_ACCESS_KEY` and `CDSE_S3_SECRET_KEY` (generated in the CDSE
dashboard) before running `probe` or `s1-chip-check`. Without them the
Copernicus catalog still returns items, but raster reads report
`access_blocked`.

Pinned spike dependencies are in `requirements-spike.lock`. Offline
tests: `pytest`. Live catalog checks run only via a manually triggered
CI workflow.

## License

See [LICENSE](LICENSE). Author: Edward Hartnett, Intelligent Data
Design, Inc.
