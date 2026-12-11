# Demeter — Observation Store

Author: Edward Hartnett, Intelligent Data Design, Inc.

See also: [design.md](design.md) · [roadmap.md](roadmap.md) ·
[plan](plan/v0.3-sprint2-embedding-store.md)

The observation store persists each usable `demeter-embed run` schema-1 JSON
record as a versioned row so later time-series work can recover where the
pixels came from, when they were acquired, which preprocessing contract
produced the vector, and whether quality gates passed. It is experiment
storage: chronological queries and traceability, not a retrieval index, a
field registry, or alert state.

## Layout

- `src/demeter/store/db.py` — schema DDL, `migrate()`, `open_store()`,
  `seed_public_field()`; stdlib `sqlite3` only, `PRAGMA user_version`
  migrations following `stac/watch.py` conventions.
- `src/demeter/store/records.py` — `validate_record`, `encode_embedding` /
  `decode_embedding`, `ingest_record`, `list_observations`, `get_embedding`.
- `src/demeter/store/cli.py` — the `demeter-store` command.

## Schema version 1

`fields(field_id, name, aoi_id, geometry, center_lon, center_lat, created_at)`
holds one seeded row for the packaged public AOI
(`central-valley-public-example`). `observations` stores per-record provider,
collection, sensor, platform, item id, UTC acquisition time, processing
baseline, chip center/CRS/transform/shape/gsd, band order, per-asset
radiometry, SCL class counts, per-band nodata fractions, valid/invalid
fractions, `preprocessing_version`, `conditioning`, pooling, the 1024-value
embedding as a 4096-byte little-endian float32 `BLOB`, checkpoint and
metadata SHA-256, upstream revision, device, a canonical-record SHA-256,
rejection evidence, and generated/ingested timestamps.

The stored footprint is the context chip's center and grid, not a
polygon-masked field aggregate; associating a chip with the seeded field does
not make its CLS vector a field-only average.

## Uniqueness and conflicts

`(field_id, platform, item_id, preprocessing_version)` is unique.
Re-ingesting an identical record is a verified no-op reported as
`duplicate`; the same key with different content raises
`conflicting_observation` and writes nothing. Changed preprocessing inserts a
distinct row under its own contract identifier — but `ingest_record`
currently accepts only `s2-c1-clay15-v1` / `omitted-zero-v1` / `cls` /
1024-dimension records; a new contract needs a new ingest path, not silent
acceptance. Only `status == "ok"` records become rows; "no usable
observation" is a query-time absence.

## CLI

```sh
demeter-store init --db observations.sqlite
demeter-store ingest --db observations.sqlite artifacts/embedding/cpu.json
demeter-store list --db observations.sqlite --start 2026-12-01T00:00:00Z --json
demeter-store show --db observations.sqlite 1
```

`init` refuses to overwrite an existing file. `ingest` prints
`path: inserted|duplicate observation_id=N` per file; a conflict or invalid
record exits 1 with a sanitized reason and earlier files stay committed.
`list` prints chronological metadata or a JSON array; `show` prints one
decoded vector. Exit codes: 0 success, 1 operation failure, 2 invalid input.
The store never uses the network.

## Limitations and deferred work

- No vector similarity search, Postgres, PostGIS, or pgvector: deferred to
  v0.5/v0.9 reconsideration with the field registry and scale evidence.
- No accounts, ownership, private geometry, or multi-field registry: v0.5.
- No backfill or migration of disposable sprint-1 JSON outputs; migrations
  cover future schema versions only.
- Sentinel-1/Landsat/MODIS records are rejected until their embedding
  contracts exist (v0.7/v0.8). SQLite capacity at production scale is
  unmeasured (v0.9).
