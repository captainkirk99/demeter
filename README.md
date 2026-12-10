![Demeter](docs/images/demeter.png)

# demeter
Using Clay Earth Foundation Model to look at crop health, flooding, and fire.

Demeter is a free, ad-supported web service: a farmer draws their field on a map and receives an email when public satellite imagery (Sentinel-1/2, Landsat, MODIS) shows a change in crop health, flooding, or fire. See [docs/prfaq.md](docs/prfaq.md), [docs/prd.md](docs/prd.md), [docs/design.md](docs/design.md), and [docs/roadmap.md](docs/roadmap.md).

## Current state (2026-12-10)

The repository is in **v0.2**: a Python spike that verifies which free
satellite data Demeter can actually obtain. **v0.2 is not yet complete:**
the seven-day timing campaign and the Sentinel-1 chip-path decision
remain outstanding. There is no web service, field registry, embedding
pipeline, or alerting yet — see the roadmap for where this fits.

What exists today:

- `demeter-stac` CLI (`src/demeter/stac/`) that queries seven
  provider/product STAC routes — including Sentinel-1 GRD on the
  Copernicus Data Space Ecosystem — reads bounded raster windows, and
  runs a restartable SQLite polling campaign measuring
  pass-to-publication timing for a fixed public test polygon.
- Credentialed Sentinel-1 VV/VH bounded raster reads passed on
  2026-12-10 using a free Copernicus Data Space account. All other
  expected-readable routes passed on rerun; Earth Search Landsat
  remains requester-pays blocked, with no paid fallback. These reads
  prove transport/decoding, not usable field chips or model readiness.
  See [docs/data.md](docs/data.md) for products and limitations.
- The stacchip feasibility check (`demeter-stac s1-chip-check`) now
  imports successfully after pinning PyArrow 19.0.1 for compatibility
  with stacchip's NumPy <2 requirement. It still fails the indexer's
  projection-extension assertion on the reconstructed Sentinel-1 item;
  normalized metadata lacks CRS/transform information. The choice
  between stacchip and a separate SAR reader is **not settled**.
- Generated API documentation (pydoc) for all modules and CLI commands:
  <https://captainkirk99.github.io/demeter/> (deployed to GitHub Pages on
  every push to `main`; source in [docs/api/index.html](docs/api/index.html)).
- The timing campaign is incomplete: `evidence/state.sqlite` currently
  contains 19 complete polls spanning about 4.5 hours per original
  route, not the required seven days at ≥90% completeness. It has no
  CDSE polls yet; the sprint-1 seven-day gate applies to the original
  six routes. Saved state can be resumed with `watch`.
- Latest local verification: 84 offline tests passed on Python 3.13;
  `pip check`, pydoc freshness, and `git diff --check` passed. CI selects
  Python 3.12 and 3.13 explicitly; live checks are manual and separate
  from PR tests.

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
