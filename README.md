![Demeter](docs/images/demeter.png)

# demeter
Using Clay Earth Foundation Model to look at crop health, flooding, and fire.

Demeter is a free, ad-supported web service: a farmer draws their field on a map and receives an email when public satellite imagery (Sentinel-1/2, Landsat, MODIS) shows a change in crop health, flooding, or fire. See [docs/prfaq.md](docs/prfaq.md), [docs/prd.md](docs/prd.md), [docs/design.md](docs/design.md), and [docs/roadmap.md](docs/roadmap.md).

## Current state (2026-12-11)

**v0.3 sprint 2 storage is implemented; v0.3 sprint 1 is partially
implemented; v0.2 still has unfinished acceptance work.** Package
metadata is now `0.3.0.dev0`, not a release or a claim of sprint
completion. There is no web service, field registry, validated
end-to-end embedding pipeline, change detection, or alerting.

### Working ingestion tools

- `demeter-stac` (`src/demeter/stac/`) queries seven provider/product
  STAC routes, reads bounded raster windows, and runs a restartable
  SQLite first-seen timing campaign over a fixed public polygon covering
  much of California's Central Valley (Sacramento and San Joaquin valleys).
  The approximate, hand-drawn corridor runs from 35.0°N to 40.2°N;
  it is not an official valley boundary or a private field boundary.
  Its coordinates are in
  [central-valley-example.geojson](src/demeter/stac/data/central-valley-example.geojson).
  Queries find intersecting scenes; probes still read only bounded
  windows, not imagery for the entire valley. Short query windows may be
  needed to stay below the existing 5000-item safety cap.
- Credentialed Sentinel-1 VV/VH bounded reads passed on 2026-12-10
  using a free Copernicus Data Space account. The other expected-readable
  routes also passed their access probes. Earth Search Landsat remains
  requester-pays blocked; there is no paid fallback. These probes prove
  transport/decoding, not model readiness. See [docs/data.md](docs/data.md).
- Generated API documentation is available at
  <https://captainkirk99.github.io/demeter/> (source:
  [docs/api/index.html](docs/api/index.html)). It now covers all
  `demeter.stac`, `demeter.embedding`, and `demeter.store` modules and
  all three CLIs; the drift check regenerates and compares pages in CI.

### Observation store (v0.3 sprint 2)

- `demeter-store` (`src/demeter/store/`) is a stdlib-only SQLite store
  for usable `demeter-embed` run records: a versioned schema, one seeded
  public-AOI field, and `observations` carrying full chip provenance,
  quality flags, contract identifiers, and the 1024-d vector as a
  float32 blob. Re-ingesting an identical record is a verified no-op;
  conflicting content under the same key is rejected. See
  [docs/storage.md](docs/storage.md) and the
  [sprint plan](docs/plan/v0.3-sprint2-embedding-store.md).
- Postgres/pgvector, vector similarity search, accounts, and multi-field
  storage are deliberately not included; they are revisited with the
  v0.5 field registry or v0.9 scale evidence.

### Embedding work in progress

- The accepted [v0.3 sprint 1 plan](docs/plan/v0.3-sprint1-chip-to-embedding-path.md)
  specifies Earth Search Sentinel-2 Collection 1, bounded Rasterio reads,
  ten aligned bands, a 256×256 chip at 10 m, and a single 1024-value
  Clay v1.5 CLS-token embedding. Detection remains later work; the
  observation store is now implemented (see above).
- New source under `src/demeter/embedding/` includes the optical chip
  reader and drafts of the frozen model adapter, `demeter-embed` CLI,
  and CPU/CUDA benchmark harness. These are not yet an accepted pipeline.
- Before the AOI change, a live read produced a usable ten-band chip
  over the **old Kansas example**, not California:
  `S2C_T14SPH_20261109T171526_L2A`, acquired
  `2026-11-09T17:23:09.670Z`. It passed the spike's SCL 4/5/6 policy with
  100% jointly valid pixels. Fifteen newer candidates were rejected for
  raster-read failures or insufficient quality; there was no provider
  substitution. Unsigned provenance is local at
  `artifacts/embedding/chip-provenance.json`; pixels were not persisted.
  This proves this reader's quality gate passed in Kansas, not that the
  chip's radiometry has been validated against Clay training inputs.
  No live California chip or model result has yet been verified. The
  draft embedding reader now takes one 256×256 chip near the new
  polygon's area centroid (approximately 120.60°W, 37.54°N), not a
  tiled or aggregated representation of the whole Central Valley.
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
  route, not the required seven hours at ≥90% completeness. No CDSE polls
  are present; the seven-hour gate applies to the original six routes.
  These are historical **Kansas** observations. Keep that database for
  historical reports; do not append California polls. New polling
  databases record their AOI, and `watch` refuses to resume an untagged
  or different-AOI database. Start a new Central Valley campaign/state
  file; its seven-hour coverage must be measured independently. Ed shortened
  the gate from seven days on 2026-12-11; 15-minute polling and ≥90%
  completeness are unchanged. A fresh Central Valley campaign is running
  locally; see [campaign details](docs/data.md#timing-campaign-amended-2026-12-11).
- **v0.2 SAR chip path:** `s1-chip-check` imports after the PyArrow
  compatibility pin, but the reconstructed item still fails stacchip's
  projection-extension assertion. The stacchip-versus-separate-reader
  decision is not settled. Raw GRD amplitude is not Clay-ready RTC data.
- **Latest local tests:** 121 offline tests passed on Python 3.13,
  three optional-ML tests skipped, and one live test deselected.
  Skipped ML tests do not establish model compatibility. The new store
  suite passes alongside the existing STAC and chip-reader tests. Pydoc
  freshness passes across all subpackages; full sprint
  packaging/installed-wheel checks, embedding CI, and the CPU/GPU
  acceptance gates remain unfinished.
- CI explicitly selects Python 3.13 only for STAC tests; Python 3.12
  remains allowed by package metadata but is not tested in CI.
  Live STAC checks are manually dispatched. The new embedding CI and
  documentation integration have not yet been added. The AOI/table
  update does not complete those remaining sprint tasks.

## Data sources and software milestones

The versions below are roadmap targets, **not released capabilities**.
“Fetch” means catalog search and bounded access probing, not complete
regional downloads or model-ready observations. Current access findings
come from the earlier Kansas experiment unless stated otherwise; they
have not been revalidated over the Central Valley. “Use” means model or
context processing, not validated alerts. No end-to-end Clay inference
has passed yet. See [the roadmap](docs/roadmap.md) and
[data details](docs/data.md) for scope and access qualifications.

| Data source / provider | Product / collection | Fetch milestone | Current pixel access | Planned use milestone |
|---|---|---|---|---|
| Earth Search v1 (Element 84 / AWS) | Sentinel-2 L2A Collection 1: `sentinel-2-c1-l2a` | v0.2 sprint 1: catalog + bounded probes implemented | Anonymous HTTPS; Kansas chip read passed; California not yet verified | v0.3 sprint 1: single-chip Clay embedding (partial); v0.4: optical change-detection baseline |
| Microsoft Planetary Computer | Sentinel-2 L2A: `sentinel-2-l2a` | v0.2 sprint 1: catalog + bounded probes implemented | Short-lived SAS signing; bounded reads passed | Alternate embedding provider is unscheduled; v0.3 sprint 1 uses Earth Search only |
| Microsoft Planetary Computer | Landsat 8/9 C2 L2: `landsat-c2-l2` | v0.2 sprint 1: catalog + bounded probes implemented | SAS-signed bounded reads passed | Committed by v1.0; Landsat embedding implementation has no assigned sprint yet; reassess during v0.8 multi-sensor planning |
| Earth Search v1 (Element 84 / AWS) | Landsat 8/9 C2 L2: `landsat-c2-l2` | v0.2 sprint 1: catalog implemented; pixel probe reports blocked | Requester-pays rejects anonymous reads; no paid fallback | Catalog freshness comparison only today; pixel/model use through this mirror is unscheduled and blocked under the free-only policy |
| Copernicus Data Space Ecosystem | Sentinel-1 IW GRD, VV/VH: `sentinel-1-grd` | v0.2 sprint 2: catalog + credentialed bounded probes implemented; chip-path decision unfinished | Anonymous catalog; free-account S3 credentials for pixels; VV/VH reads passed | v0.7 sprint 1: calibrated SAR chip/Clay path; v0.7 sprint 2: optical/SAR fusion; raw GRD amplitude is not Clay-ready RTC data |
| Microsoft Planetary Computer | MODIS MOD09A1: `modis-09A1-061` | v0.2 sprint 1: catalog + bounded probes implemented | SAS-signed reads passed; 8-day reflectance composite | v0.8 sprint 2: evaluate/use for context and gap-filling; not a daily per-pass observation |
| Microsoft Planetary Computer | MODIS MCD43A4: `modis-43A4-061` | v0.2 sprint 1: catalog + bounded probes implemented | SAS-signed reads passed; daily-produced NBAR with a 16-day retrieval window | v0.8 sprint 2: evaluate/use for context and gap-filling; not a single daily pass |
| No provider committed | Sentinel-3/4/5/6, NISAR, SWOT | No committed version | Not implemented or verified by Demeter | Evaluated later; outside the committed v1.0 ingestion scope |

All committed sensors ultimately feed the v1.0 product, but v0.9 owns
production ingestion hardening. Public catalog metadata does not imply
free pixel access, complete geographic coverage, or permission for every
redistribution use. No paid imagery fallback is enabled.

## Usage

Requires Python 3.12–3.13.

```sh
pip install -e .
demeter-stac search --start <ISO> --end <ISO> --output manifest.json
demeter-stac probe --input manifest.json --output probe.json
demeter-stac watch --state central-valley-state.sqlite --duration-hours 7 --interval-seconds 900
demeter-stac report --state central-valley-state.sqlite --output latency.json
demeter-stac s1-chip-check --input manifest.json --output chipcheck.json
demeter-store init --db observations.sqlite
demeter-store ingest --db observations.sqlite artifacts/embedding/cpu.json
demeter-store list --db observations.sqlite --json
```

Sentinel-1 pixel reads need a free Copernicus Data Space account: export
`CDSE_S3_ACCESS_KEY` and `CDSE_S3_SECRET_KEY` (generated in the CDSE
dashboard) before running `probe` or `s1-chip-check`. Without them the
Copernicus catalog still returns items, but raster reads report
`access_blocked`.

Pinned spike dependencies are in `requirements-spike.lock`. Offline
tests: `pytest`. Live catalog checks run only via a manually triggered
CI workflow.

## Python documentation

Every Python module and named function in `src/`, `tools/`, and `test/` must
have a nonempty pydoc docstring, including private helpers, methods, and nested
callbacks. Module docstrings explain the file's purpose, its pipeline inputs
and outputs, and whether it actually runs Clay or only supports its inputs or
results. Keep implemented behavior separate from planned detection and unfinished
real-model acceptance. The offline documentation tests enforce docstring coverage.

Generate the browser-readable module pages and Clay guide with
`python tools/build_pydoc.py`; check freshness with
`python tools/build_pydoc.py --check`. The [documentation main page](docs/api/index.html)
links every application module and the [Clay guide](docs/clay_v0_4.md).
Module pages include internal helpers and links to their actual source files.

## License

See [LICENSE](LICENSE). Author: Edward Hartnett, Intelligent Data
Design, Inc.
