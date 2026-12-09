---
name: landsat-oli-tirs
description: Research Landsat 8/9 Collection 2 Level-2 STAC assets, reflectance scaling, quality metadata, and access for Demeter.
---

# Landsat 8/9 for Demeter

Read `docs/design.md`, `docs/prd.md`, and the selected sprint plan. Demeter uses public Landsat 8/9 optical imagery for crop-health observations and historical context; it does not implement a native-format C library.

## Mission and products

Landsat 8 and 9 each have a 16-day repeat cycle, phased for approximately 8-day combined coverage. Actual usable observations depend on processing, coverage, and clouds.

Collection 2 Level-2 surface reflectance for OLI uses bands 1–7. Do not assume Level-1 cirrus band 9 or both native thermal bands are Level-2 science assets. Surface-temperature availability depends on the product: `L2SR` and `L2SP` differ. Inspect the collection and item rather than requiring temperature for an optical reflectance spike.

## Verified STAC starting points

On 2026-12-09 both catalog roots exposed `landsat-c2-l2`:

- Planetary Computer: `https://planetarycomputer.microsoft.com/api/stac/v1`.
- Earth Search: `https://earth-search.aws.element84.com/v1`.

Sampled items exposed `coastal`, `blue`, `green`, `red`, `nir08`, `swir16`, `swir22`, `qa_pixel`, and `qa_radsat`. The sampled red-band metadata specified uint16, nodata 0, scale 0.0000275, offset -0.2, and 30 m spatial resolution. Recheck per-asset metadata; do not apply reflectance scaling to temperature or quality assets.

Collections also contain older Landsat missions. Restrict Demeter's committed spike to `landsat-8` and `landsat-9`; do not infer sensor compatibility from the collection name alone.

## Access

Sampled Planetary Computer raster assets used Azure HTTPS URLs. Sign immediately before access through the provider's supported signing API. Never persist signed query strings.

Sampled Earth Search Landsat raster assets used `s3://usgs-landsat/` URLs. A public catalog does not prove anonymous, cost-free pixel access. Verify requester-pays, credential, and transport requirements; do not silently enable billable access or substitute another provider while claiming this provider passed.

For the spike, read small reflectance and quality windows, preserve raw values and metadata, and report blocked access explicitly. Do not download full scenes or claim Clay preprocessing is complete.

## Quality and timing

Interpret `QA_PIXEL`, `QA_RADSAT`, and aerosol quality using product-specific authoritative definitions. Cloud cover at item level is not a per-field usable-pixel mask. Preserve acquisition time, provider-created/updated timestamps where present, and locally observed first-seen time separately; created/updated are not automatically publication timestamps.

Keep provider, collection, item ID, platform, asset key, band metadata, observation time, and access status in the probe output. Follow the approved plan's manifest schema rather than inventing a permanent observation-store schema.
