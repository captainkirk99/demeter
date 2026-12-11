# Available Data

Author: Edward Hartnett, Intelligent Data Design, Inc.

This document describes satellite access investigated by the v0.2 STAC
prototype. The access findings below were collected over the historical
Kansas example, not the current California experiment. Planetary Computer
uses short-lived signing; CDSE pixels require a free account's S3 credentials.
No paid-access fallback is enabled.

## Current example area (2026-12-10)

The packaged query AOI is now an approximate, hand-drawn California Central
Valley corridor covering much of the Sacramento and San Joaquin valleys,
from the northern Sacramento Valley to south of Bakersfield. See
[the GeoJSON](../src/demeter/stac/data/central-valley-example.geojson).
Bounds are 122.45°W–118.75°W and 35.0°N–40.2°N. This is not an official
valley boundary, private field, or crop-ground-truth dataset. The old Kansas
GeoJSON is retained solely for historical reference; the loader does not use it.

Central Valley catalog polling has started as described below; live pixel
quality and model output are not yet verified.
The large query polygon does not request whole-region imagery: probes remain
bounded windows, and the draft embedding path reads one 256×256 chip near
120.60°W, 37.54°N. Use shorter date ranges if the 5000-item catalog cap is reached;
truncated results are not complete searches. Existing Kansas manifests are
rejected by the current manifest reader. New polling databases store the AOI;
untagged or different-AOI databases cannot be resumed for polling. Start a new
state file for California. Historical Kansas state/evidence remains unchanged
and reportable, and does not count toward California campaign coverage.

## Timing campaign (amended 2026-12-11)

Ed shortened the required campaign from seven days to seven hours. Poll every
15 minutes and require at least 90% of the 29 expected slots over a full
seven-hour span for each original route (both Sentinel-2 routes, both Landsat
routes, and both MODIS routes). Sentinel-1 is polled and reported but is not a
completion gate. Include baseline and endpoint polls; a seven-hour process
runtime alone does not establish seven hours between successful observations.
The report exposes `required_hours: 7` and per-route `required_for_campaign`.
A short campaign may see no new items; null latency statistics mean insufficient
new-item evidence, not zero latency or proof of typical publication delays.

A fresh public Central Valley run was started on 2026-12-11 in the ignored local
`artifacts/stac-spike/central-valley-7h-20261211/` directory. Its initial baseline
completed all seven routes; the seven-hour watch began at 15:19:25 UTC. Local
`state.sqlite` holds polling evidence, `watch.log` records orchestration, and
`latency.json` is written after the endpoint poll. Completion is not yet claimed;
inspect the report's per-route coverage, failures, and sample counts. Historical
Kansas state remains unchanged.

## Catalogs

| Catalog | Endpoint | Access |
|---|---|---|
| Microsoft Planetary Computer | `https://planetarycomputer.microsoft.com/api/stac/v1` | Free. Asset URLs must be signed with a short-lived SAS token immediately before reading. |
| Earth Search (Element 84) | `https://earth-search.aws.element84.com/v1` | Free, anonymous S3 (`AWS_NO_SIGN_REQUEST=YES`). Some collections sit in requester-pays buckets, which we do not pay for (see below). |
| Copernicus Data Space Ecosystem | `https://stac.dataspace.copernicus.eu/v1` | Catalog search is anonymous. Pixel access requires a free registered account with S3 credentials (`CDSE_S3_ACCESS_KEY`/`CDSE_S3_SECRET_KEY`, endpoint `eodata.dataspace.copernicus.eu`). Rate limits per CDSE docs: 10 RPS / 60 RPM anonymous, 10 RPS / 240 RPM authenticated. |

## Products and routes

Seven provider/product routes are queried independently. Failure of one
route never causes silent substitution of another.

### Sentinel-2 Level-2A (surface reflectance)

- **Routes:** `planetary-computer / sentinel-2-l2a`, `earth-search / sentinel-2-c1-l2a`
- **Content:** Bottom-of-atmosphere reflectance from Sentinel-2A/2B,
  13 spectral bands. 10 m (visible/NIR), 20 m (red-edge/SWIR), 60 m
  (coastal/water vapour) resolutions; ~5 day revisit.
- **Key assets:** per-band COGs (`B01`–`B12`, `B8A` on Planetary
  Computer; `coastal`, `blue`, `green`, `red`, `rededge1`–`3`, `nir`,
  `nir08`, `nir09`, `swir16`, `swir22` on Earth Search), `SCL` scene
  classification, `AOT`, `WVP`, quicklooks (`visual`, `preview`).
- **Pixel format:** uint16 COG with `raster:bands` scale 0.0001-style
  factors, nodata 0. Values are kept scaled; the prototype never
  converts reflectance itself.
- **Access:** readable on both catalogs. Live probes decoded bounded
  windows successfully; the sampled windows over the test AOI were
  entirely nodata, so transport is proven but usable field-chip
  coverage is not yet demonstrated.

### Landsat Collection 2 Level-2 (surface reflectance/temperature)

- **Routes:** `planetary-computer / landsat-c2-l2`, `earth-search / landsat-c2-l2`
- **Content:** Landsat 8 and 9 OLI/TIRS surface reflectance and surface
  temperature, 30 m (15 m panchromatic not used), ~16 day revisit per
  satellite (~8 days combined). Items are filtered to `landsat-8` and
  `landsat-9` platforms.
- **Key assets:** `coastal`, `blue`, `green`, `red`, `nir08`, `swir16`,
  `swir22`, `lwir11` (thermal), plus `qa_pixel`, `qa_radsat`,
  `qa_aerosol`, `mtl.json/txt/xml` metadata, and radiometric/geometry
  auxiliaries (`ang`, `atran`, `cdist`, `drad`, `emis`, `emsd`, `trad`,
  `urad`). QA bit fields are preserved but not interpreted by the
  prototype.
- **Access:** readable on Planetary Computer. **Earth Search Landsat is
  blocked:** its bucket is requester-pays and rejects anonymous reads
  ("Anonymous users cannot invoke requests against Requester Pays
  buckets"). Under the free-only policy this route is recorded as
  `access_blocked`, not worked around.
- **Freshness gap:** for the test AOI, Earth Search's newest Landsat
  item was ~2 weeks fresher than Planetary Computer's at probe time.
  That gap matters for alerting latency and is a reason to keep polling
  both catalogs even though Earth Search pixels are unreachable.

### Sentinel-1 GRD (SAR backscatter)

- **Route:** `copernicus-dataspace / sentinel-1-grd`
- **Content:** C-band SAR ground-range-detected products as COG GeoTIFFs.
  We retain only IW (interferometric wide swath, the land/agriculture
  mode) items via the `sar:instrument_mode` property. Platforms now
  include Sentinel-1C and 1D in addition to 1A — no platform filter.
- **Key assets:** per-polarization COGs keyed `vv` and `vh`
  (`s3://eodata/...COG.SAFE/measurement/*.tiff`), uint16 amplitude,
  nodata 0. Each asset also exposes an authenticated HTTPS alternate via
  OData, which we do not use.
- **Access:** catalog search is anonymous; raster reads need CDSE S3
  credentials (env vars `CDSE_S3_ACCESS_KEY` / `CDSE_S3_SECRET_KEY`,
  GDAL `AWS_S3_ENDPOINT=eodata.dataspace.copernicus.eu`,
  `AWS_VIRTUAL_HOSTING=FALSE`). Without credentials the route reports
  `access_blocked` / `missing_cdse_credentials`.
- **Scaling:** values are raw uint16 amplitude — no dB or radiometric
  conversion is performed by the spike.
- **stacchip:** a dedicated Sentinel-1 indexer does not exist upstream
  (open WIP PR since Apr 2024); feasibility is tested by running
  `NoDataMaskChipIndexer` + `Chipper` on a real GRD item via
  `demeter-stac s1-chip-check`. Decision evidence lands in
  `artifacts/stac-spike/chipcheck.json`.
- **Verification (2026-12-10):** credentialed bounded VV and VH reads
  succeeded. Stacchip 0.1.38 requires NumPy <2; the dev extra pins
  PyArrow 19.0.1 because PyArrow 26.0.1 failed to import with NumPy
  1.26.4 on Python 3.13. The chip check now imports successfully but
  stops at the indexer's projection-extension assertion on the
  reconstructed item. Normalized VV metadata contains shape but no
  CRS or transform. This does not prove a separate reader is necessary:
  raw-item extension preservation and GRD georeferencing still need
  investigation before the chip-path decision can be finalized.

### MODIS Terra/Aqua reflectance (context, not per-pass observations)

- **Routes:** `planetary-computer / modis-09A1-061`, `planetary-computer / modis-43A4-061`
- **MOD09A1 (`modis-09A1-061`):** 8-day surface-reflectance composite,
  500 m, bands 1–7 (`sur_refl_b01`–`b07`) plus `sur_refl_qc_500m`,
  `sur_refl_state_500m`, solar/view geometry (`szen`, `vzen`, `raz`),
  and `sur_refl_day_of_year` (the actual acquisition day per pixel).
  Items use `start_datetime`/`end_datetime` intervals rather than a
  single `datetime`.
- **MCD43A4 (`modis-43A4-061`):** Nadir BRDF-adjusted reflectance,
  produced daily but representing a 16-day retrieval window —
  **not** a single daily pass. Assets are `Nadir_Reflectance_Band1`–`7`
  with per-band `BRDF_Albedo_Band_Mandatory_Quality_*` flags.
- **Access:** both readable on Planetary Computer.
- **Latency caveat:** catalog lag for these products is measured
  against the composite interval end, and is never reported as
  pass-to-publication latency. Scale factor 0.0001 reflectance; values
  preserved as stored.

## Metadata captured per item

For every item on every route the prototype records (unsigned,
sanitized): provider, collection, item ID, platform,
datetime/start/end, catalog `created`/`updated` timestamps, the time
Demeter first observed it, bbox/geometry, license, and per-asset key,
unsigned href, media type, roles, `eo:bands`, `raster:bands`, and
projection metadata. Signed URLs are never persisted.

## Known limitations

- **Earth Search Landsat pixels are unreachable for free**
  (requester-pays). Its catalog metadata is still usable for freshness
  comparison.
- **Licensing metadata is inconsistent across providers:** collections
  report STAC `license` values such as `proprietary` or license URLs,
  and some Planetary Computer collections omit a license entirely. The
  prototype records provider metadata verbatim and makes no legal
  claims beyond "free to access anonymously".
- **Sentinel-2 usable coverage unproven:** sampled windows were
  all-nodata. Raster access works; whether the AOI falls inside the
  read scenes' data region needs further checking.
- **Sentinel-1 reads require a free CDSE account:** the catalog is
  anonymous, but `s3://eodata` assets reject unsigned requests. The
  route reports `access_blocked` until `CDSE_S3_ACCESS_KEY` /
  `CDSE_S3_SECRET_KEY` are provided.
- **CDSE STAC endpoint migration:** CDSE announced the current STAC API
  will redirect to `stac.opensearch.dataspace.copernicus.eu/v1` in Q1
  2027; the endpoint is kept configurable in one place.
- **Not yet covered (later versions):** per-field clipping, Clay
  embeddings, change detection, and alerts.
