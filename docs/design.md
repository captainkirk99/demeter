# Demeter — Design Overview

Author: Edward Hartnett, Intelligent Data Design, Inc.

See also: [prfaq.md](prfaq.md) · [prd.md](prd.md) · [roadmap.md](roadmap.md)

This is the v0.1 architecture sketch: components, data flow, and committed external dependencies. Provisional technology picks are marked **[provisional]** — they give later sprints a starting point, not a contract.

## System overview

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  STAC APIs  │────▶│  Ingestion    │────▶│  Embedding  │
│  + CDS API  │     │  scheduler    │     │  pipeline   │
└─────────────┘     └──────────────┘     │  (Clay v1.5)│
                                         └──────┬──────┘
┌─────────────┐     ┌──────────────┐            │
│   Farmer    │◀────│  Web app +   │◀───┐  ┌────▼──────┐
│  (email +   │     │  email alerts│    └──│ Per-field │
│   browser)  │     └──────┬───────┘       │ baseline  │
└─────────────┘            │               │ store     │
                  ┌────────▼───────┐       └───────────┘
                  │  Field registry│
                  │  (PostGIS)     │
                  └────────────────┘
```

## Data ingestion

Committed sources, all free/public:

| Source | Used for | Access |
|---|---|---|
| Microsoft Planetary Computer STAC | Sentinel-2 L2A, Landsat C2, MODIS | `https://planetarycomputer.microsoft.com/api/stac/v1` |
| Earth Search (Element 84 / AWS) | Sentinel-2, Landsat mirror | `https://earth-search.aws.element84.com/v1` |
| Copernicus Data Space Ecosystem | Sentinel-1 GRD/SAR (IW, VV+VH) | STAC API `stac.dataspace.copernicus.eu/v1`; anonymous catalog, free-account S3 credentials for pixels |

The current experimental CLIs use the packaged, approximate California Central Valley
polygon in `src/demeter/stac/data/central-valley-example.geojson`, spanning much of
the Sacramento and San Joaquin valleys. It replaces the earlier Kansas example;
old measurements remain Kansas evidence, not California verification. Searches
cover intersecting scenes, not whole-valley raster downloads. Embedding currently
selects only one small chip near the polygon's planar area centroid. New polling
state records its AOI; untagged or different-AOI state cannot receive new polls.
Historical states remain readable for reports, and old Kansas manifests must be
regenerated for the new AOI. The seven-hour timing experiment must restart in a
new Central Valley state file without modifying the historical database.

The ingestion scheduler **[provisional: Python APScheduler jobs]** runs per-sensor queries for "scenes intersecting any registered field since last check." Each hit is queued for chipping and embedding.

Near-real-time expectations:

- Sentinel-2: 5-day revisit (both satellites), products typically available within hours on STAC.
- Sentinel-1: 6–12 day revisit, cloud-independent.
- Landsat 8/9: 8-day combined revisit.
- MODIS: daily, 500 m — context and gap-filling only.

## Model: Clay v1.5

Clay v1.5 is a ViT-L/8 masked autoencoder conditioned on band wavelengths and ground sample distance; one frozen checkpoint embeds chips from different sensors and resolutions into a 1024-d vector.

- Code: `github.com/Clay-foundation/model` (Apache-2.0), pip-installable.
- Chipping pipeline: `github.com/Clay-foundation/stacchip` (Apache-2.0) — converts STAC items into model-ready chips; adopted **[provisional]** for ingestion preprocessing.
- Weights: `huggingface.co/made-with-clay/Clay`, file `v1.5/clay-v1.5.ckpt`, SHA-256 `21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0`.
- Loading: `ClayMAEModule.load_from_checkpoint("clay-v1.5.ckpt")`, then `model.encoder(chips, timestamps, wavelengths)` per the Clay quickstart.

Embeddings are the intermediate representation. The alert signal is a separate change-detection layer over a field's embedding time series (built in v0.4) covering three event families: vegetation-condition change (crop health), flooding (new standing water), and fire (burn/thermal signature). It is validated against classic indices like NDVI for health, water indices and SAR backscatter for flood, and SWIR burn indices for fire. This doc does not specify the detector algorithms — v0.4's plan will.

## Storage

- **Field registry:** PostgreSQL + PostGIS **[provisional]** storing account, field polygons (GeoJSON), and alert settings.
- **Observation store:** per-field time series of {pass timestamp, sensor, scene ID, embedding vector, quality flags}. **Decided in v0.3 sprint 2:** stdlib SQLite (`demeter.store`, `demeter-store` CLI) with the 1024-d vector as a little-endian float32 `BLOB`, full chip provenance, and uniqueness on `(field_id, platform, item_id, preprocessing_version)` — see [storage.md](storage.md). pgvector/Postgres reconsidered with the field registry (v0.5) or scale evidence (v0.9).
- **No imagery stored long-term**; scenes are streamed from STAC at processing time. Small preview thumbnails may be cached.

## Web application

Python backend **[provisional: FastAPI]**, server-rendered or SPA frontend **[provisional: React + Leaflet/OpenLayers for field drawing]**, all behind one deployable service.

- Pages: landing/signup, field list, per-field detail (map + timeline), account.
- Ads: ad slots reserved in the page layout; network choice deferred.
- Auth: email + password, or email magic-link **[provisional, decided in v0.5]**.

## Notifications

Email only for 1.0. **[Provisional: SMTP via a transactional provider or self-hosted; decided in v0.6.]** An alert email contains: field name, date/sensor of the triggering pass, a plain-language summary of the detected change, and a link to the field page. One alert per field per pass maximum; repeated identical changes are suppressed.

## Satellite commitment

### Core set (committed)

| Mission | Type | Resolution | Revisit | Notes |
|---|---|---|---|---|
| Sentinel-1 | C-band SAR (VV, VH) | 10 m | 6–12 d | Cloud-independent; key flood signal; Clay-supported |
| Sentinel-2 | Optical MSI, 10+ bands | 10–20 m | 5 d | Primary health signal; SWIR bands for burn mapping |
| Landsat 8/9 | Optical, 6–11 bands | 30 m | 8 d combined | Historical baseline to 2013+; SWIR for burn scars |
| MODIS (Terra/Aqua) | Optical, 7+ bands | 500 m | Daily | Context, gap-filling; daily flood/fire context |

### Evaluated later (not committed)

| Mission | Why deferred |
|---|---|
| Sentinel-3 | 300–1200 m ocean/land monitoring; too coarse for field-scale alerts |
| Sentinel-4/5P | Atmospheric chemistry (geostationary/LEO trace gas); not vegetation imaging |
| Sentinel-6 | Radar altimetry for ocean topography; no land-imaging role |
| NISAR | L/S-band SAR, promising for biomass/structure; operational products and Clay compatibility unproven — revisit when data are flowing |
| SWOT | Ka-band swath altimetry for water surface elevation; not a crop imager |

## Open questions

Deferred to the sprint that owns each, per the roadmap:

1. Web framework/frontend stack details (v0.5).
2. Embedding storage format — decided in v0.3 sprint 2 (SQLite store, [storage.md](storage.md)); baseline statistics remain v0.4.
3. Change-detection algorithm and alert thresholding (v0.4).
4. Email delivery provider (v0.6).
5. Ad network and slot layout (v0.5/v0.6).
6. GPU vs CPU inference cost model — Clay v1.5 ViT-L is heavy; whether to batch embeddings on a GPU worker or accept CPU latency is decided when the pipeline lands (v0.3).
7. Copernicus Data Space credential/quota limits at scale — partially answered in v0.2 sprint 2: free-account S3 credentials, documented limits 10 RPS / 60 RPM anonymous and 240 RPM authenticated; behavior at production scale still open (v0.9).
