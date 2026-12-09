---
name: modis
description: Research MODIS Terra/Aqua products, observation windows, STAC assets, and quality metadata for Demeter ingestion and context.
---

# MODIS for Demeter

Demeter commits to MODIS for coarse-resolution context and gap-filling, not field-scale diagnoses. Read `docs/design.md`, `docs/prd.md`, and the selected sprint plan before choosing products or interfaces.

## Products and observation time

Terra and Aqua carry MODIS, with 36 spectral bands at 250 m, 500 m, or 1 km depending on band. Near-daily satellite coverage is not the same as daily availability of a particular processed product.

- MOD09/MYD09: surface-reflectance product families. Verify the exact suffix: daily and multi-day products are not interchangeable.
- MOD09A1/MYD09A1: 8-day surface-reflectance composites at 500 m.
- MCD43A4: Terra+Aqua nadir BRDF-adjusted reflectance, produced daily using a multi-day observation window. Do not treat its nominal date as a single satellite pass.
- MOD13/MYD13: vegetation-index products with product-specific composite intervals.
- MOD11/MYD11: land-surface-temperature products, not substitute reflectance bands for Clay.

## Verified catalog starting points

On 2026-12-09, Planetary Computer's STAC catalog exposed:

- `modis-09A1-061`: `sur_refl_b01` through `sur_refl_b07`, quality assets, and `hdf`. A sampled item had `datetime: null` with `start_datetime` and `end_datetime`.
- `modis-43A4-061`: `Nadir_Reflectance_Band1` through `Nadir_Reflectance_Band7`, per-band mandatory quality assets, and `hdf`. A sampled item supplied both nominal datetime and an observation interval.

Catalog root: `https://planetarycomputer.microsoft.com/api/stac/v1`.

Recheck collection descriptions, licensing, coverage, asset media types, scale/offset, nodata, projection, spatial resolution, and quality-bit definitions. Inspect reflectance assets rather than blindly selecting the first `data` asset: the HDF container can appear first. Standard products may use HDF4; verify the actual selected STAC asset format instead of requiring a custom reader or assuming every asset is GeoTIFF.

## Band and quality handling

Bands 1 and 2 are red and NIR; bands 3–7 cover blue, green, and shortwave infrared. Confirm wavelength metadata and ordering against the selected product before any future Clay integration. Preserve raw scale/offset and nodata metadata; do not assume stored integers are physical reflectance.

Carry quality assets and their product-specific interpretation forward. Scene intersection and asset readability do not prove a cloud-free, usable field observation.

## Access and verification

Use the provider adapter and signing path approved in the sprint plan. Read only bounded windows for access tests. Do not store signed URLs. Report missing collections, access denials, unsupported formats, and empty searches explicitly.

Catalog metadata does not by itself establish first-publication time. Preserve observation intervals and measure first-seen time with polling when requested. Multi-day composite lag is not pass-to-catalog latency.

This is a Demeter STAC/Python reference. It does not prescribe another project's C APIs, UDF handlers, NetCDF mapping, plugins, or build options. Direct HDF4 decoding and production MODIS fusion require their own approved scope.
