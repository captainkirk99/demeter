# Available Data

Author: Edward Hartnett, Intelligent Data Design, Inc.

This document describes the satellite data Demeter can obtain for free,
as verified by the v0.2 sprint 1 STAC prototype. All access is anonymous
or token-signed at no cost; no credentials or paid tiers are used.

## Catalogs

| Catalog | Endpoint | Access |
|---|---|---|
| Microsoft Planetary Computer | `https://planetarycomputer.microsoft.com/api/stac/v1` | Free. Asset URLs must be signed with a short-lived SAS token immediately before reading. |
| Earth Search (Element 84) | `https://earth-search.aws.element84.com/v1` | Free, anonymous S3 (`AWS_NO_SIGN_REQUEST=YES`). Some collections sit in requester-pays buckets, which we do not pay for (see below). |

## Products and routes

Six provider/product routes are queried independently. Failure of one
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
- **Not yet covered (later versions):** Sentinel-1 SAR via Copernicus,
  per-field clipping, Clay embeddings, change detection, and alerts.
