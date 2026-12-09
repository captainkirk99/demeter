# Roadmap for Demeter - Global Crop Health, Flood, and Fire Monitoring Based on Public Data

## Version 0.1 - Getting Started

### Sprint 1 - Basic Docs and Project Goals
Produce the project's written foundation: `docs/prfaq.md`, `docs/prd.md`, `docs/design.md`, and a full 10-version roadmap (0.1–1.0) with sprint-level goals. Committed scope: Clay v1.5 foundation model; core satellites Sentinel-1, Sentinel-2, Landsat 8/9, MODIS; data via STAC APIs (Planetary Computer, Earth Search) and Copernicus Data Space Ecosystem. Sentinel-3/4/5/6, NISAR, and SWOT are documented as "evaluated later," not committed. Out of scope: any implementation, web/infra technology choices, CI/packaging.
Plan: [docs/plan/v0.1-sprint1-basic-docs-and-project-goals.md](plan/v0.1-sprint1-basic-docs-and-project-goals.md)

## Version 0.2 - Data Ingestion Spike

### Sprint 1 - STAC Query Prototype
- Build an installable Python query/probe CLI for one public example polygon: Sentinel-2 L2A and Landsat 8/9 C2 L2 on Planetary Computer and Earth Search; two MODIS reflectance products on Planetary Computer.
- Inventory bands, quality metadata, observation windows, and access constraints; verify bounded reflectance/quality raster reads without paid fallback.
- Collect seven days of 15-minute first-seen observations; report publication bounds, outages, censoring, and MODIS composite-product lag separately.
- Add offline Python 3.12/3.13 PR tests and a manually triggered live smoke job; document evidence and the v0.3 handoff.
- Out of scope: Copernicus/Sentinel-1 (sprint 2), Clay chips/embeddings (v0.3), MODIS fusion (v0.8), and production ingestion (v0.9).
Plan: [docs/plan/v0.2-sprint1-stac-query-prototype.md](plan/v0.2-sprint1-stac-query-prototype.md)

### Sprint 2 - Copernicus Data Space Access
- Add CDSE (`stac.dataspace.copernicus.eu/v1`) `sentinel-1-grd` as a seventh probe route: anonymous IW catalog search, free-account S3 credentials via `CDSE_S3_*` env vars, bounded VV/VH raster reads over `vsis3`, and documented quota/rate-limit evidence.
- Empirically decide stacchip (`NoDataMaskChipIndexer` + chipper) vs a separate SAR reader by attempting a real GRD chip; record the outcome.
- Complete pydoc docstrings across `src/demeter/`; commit generated `docs/api/` with an index of all modules and CLI commands; CI regenerates and fails on drift; README links to it.
- Out of scope: Planetary Computer Sentinel-1/RTC alternatives, EW/SLC, terrain correction or dB conversion, Clay embeddings (v0.3), SAR pipeline and change detection (v0.7), production scheduling (v0.9).
Plan: [docs/plan/v0.2-sprint2-copernicus-data-space-access.md](plan/v0.2-sprint2-copernicus-data-space-access.md)

## Version 0.3 - Clay Embedding Pipeline

### Sprint 1 - Chip-to-Embedding Path
- Stand up Clay v1.5 (`clay-v1.5.ckpt`) on a dev machine; produce an embedding for one real Sentinel-2 chip via `ClayMAEModule`.
- Establish GPU vs CPU inference cost model and pick the worker strategy.

### Sprint 2 - Embedding Store
- Define the per-field observation schema (timestamp, sensor, scene ID, embedding, quality flags).
- Pick storage: Postgres + pgvector vs binary column; write migration and a small ingest/query test harness.

## Version 0.4 - Change Detection Baseline (Crop Health, Flood, Fire)

### Sprint 1 - Change Detection
- Build rolling per-field baseline statistics over embedding time series.
- Implement detectors that flag significant change across three event families: vegetation-condition change, flooding, and fire; validate against NDVI, water/flood indices, and SWIR burn indices on known events (drought, flood, wildfire) over test fields.

### Sprint 2 - Alert Semantics
- Define what an alert says (plain-language change summary with the detected event family: crop health, flood, or fire) and suppression rules (one alert per field per pass, dedup of repeated changes).
- Precision target: alerts correspond to real, visible change in validation set.

## Version 0.5 - Field-Selection Web UI

### Sprint 1 - Accounts and Map
- Email-based signup/login; PostGIS field registry; Leaflet/OpenLayers map for drawing a polygon field.

### Sprint 2 - Field Pages
- Per-field page: map, observation timeline, current status; ad slots in the layout.

## Version 0.6 - Notifications

### Sprint 1 - Email Pipeline
- Pick an email delivery path; send templated alert emails wired to the change detector.

### Sprint 2 - End-to-End Wiring
- Connect ingestion → embedding → detection → email for a small set of test fields; measure pass-to-email latency.

## Version 0.7 - SAR Integration

### Sprint 1 - Sentinel-1 Pipeline
- Sentinel-1 GRD chips through Clay; verify embeddings are usable for change detection.
- Graceful degradation: SAR-only alerts during cloudy periods.

### Sprint 2 - Fusion Rules
- Combine optical and SAR observations in one field timeline and baseline.

## Version 0.8 - Multi-Sensor Accuracy

### Sprint 1 - Validation
- Broad validation over diverse fields/regions/crop types, including documented flood and fire events; tune thresholds; measure false-alert rate per event family.

### Sprint 2 - MODIS Gap-Filling
- Use daily MODIS passes for context and baseline support between Sentinel revisits.

## Version 0.9 - Hardening and Beta

### Sprint 1 - Scale and Reliability
- Ingestion at scale for a beta cohort; monitoring, retries, and "no usable observation" reporting.

### Sprint 2 - Beta
- Private beta with real users; fix onboarding friction; confirm <10 minute landing-to-watched-field flow.

## Version 1.0 - Launch

### Sprint 1 - Launch Readiness
- Public launch of basic functionality: register, draw a field, receive email alerts per usable pass.
- Advertising live on site; docs and support path in place.

### Sprint 2 - Post-Launch
- Operational runbook, feedback triage, and backlog grooming for post-1.0 (multi-field accounts, trend charts, API).