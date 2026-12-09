# demeter
Using Clay Earth Foundation Model to look at crop health, flooding, and fire.

Demeter is a free, ad-supported web service: a farmer draws their field on a map and receives an email when public satellite imagery (Sentinel-1/2, Landsat, MODIS) shows a change in crop health, flooding, or fire. See [docs/prfaq.md](docs/prfaq.md), [docs/prd.md](docs/prd.md), [docs/design.md](docs/design.md), and [docs/roadmap.md](docs/roadmap.md).

## Current state

The repository is in **v0.2**: a Python spike that verifies which free
satellite data Demeter can actually obtain. There is no web service,
field registry, or alerting yet — see the roadmap for where this fits.

What exists today:

- `demeter-stac` CLI (`src/demeter/stac/`) that queries six
  provider/product STAC routes, reads bounded raster windows, and runs
  a restartable SQLite polling campaign measuring pass-to-publication
  timing for a fixed public test polygon.
- Verified free data access — see [docs/data.md](docs/data.md) for what
  we can get, from where, and the known limitations (Earth Search
  Landsat is requester-pays and therefore unused; no credentials are
  required or accepted).
- A seven-day first-seen polling campaign is in progress; results land
  in `evidence/` and feed the v0.3 embedding work.

## Usage

Requires Python 3.12–3.13.

```sh
pip install -e .
demeter-stac search --start <ISO> --end <ISO> --output manifest.json
demeter-stac probe --input manifest.json --output probe.json
demeter-stac watch --state state.sqlite --duration-hours 168 --interval-seconds 900
demeter-stac report --state state.sqlite --output latency.json
```

Pinned spike dependencies are in `requirements-spike.lock`. Offline
tests: `pytest`. Live catalog checks run only via a manually triggered
CI workflow.

## License

See [LICENSE](LICENSE). Author: Edward Hartnett, Intelligent Data
Design, Inc.
