"""SQLite schema, versioned migrations, and the seeded public field.

The observation database preserves successful Clay results together with their
acquisition, grid, quality and model-contract provenance. A minimal public AOI
row associates context chips with the demonstration experiment, not a private
field-only aggregate. This module manages connections/schema and seeds that
row; it does not import Clay, recompute vectors, select baselines, or infer
agricultural conditions. Polling state is a separate database in stac.watch.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import json
import sqlite3
from pathlib import Path

from demeter.stac.schema import load_example_aoi, load_example_center, load_example_feature, timestamp, utc_now

SCHEMA_VERSION = 1

MIGRATIONS = [
    """
CREATE TABLE fields (
  field_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  aoi_id TEXT NOT NULL,
  geometry TEXT NOT NULL,
  center_lon REAL NOT NULL,
  center_lat REAL NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE observations (
  observation_id INTEGER PRIMARY KEY,
  field_id TEXT NOT NULL REFERENCES fields(field_id),
  provider TEXT NOT NULL,
  collection TEXT NOT NULL,
  sensor TEXT NOT NULL,
  platform TEXT,
  item_id TEXT NOT NULL,
  acquisition_time TEXT NOT NULL,
  processing_baseline TEXT,
  chip_center TEXT NOT NULL,
  crs TEXT NOT NULL,
  transform TEXT NOT NULL,
  shape TEXT NOT NULL,
  gsd REAL NOT NULL,
  band_order TEXT NOT NULL,
  radiometry TEXT NOT NULL,
  scl_counts TEXT NOT NULL,
  band_nodata_fraction TEXT NOT NULL,
  valid_fraction REAL NOT NULL,
  invalid_fraction REAL NOT NULL,
  preprocessing_version TEXT NOT NULL,
  conditioning TEXT NOT NULL,
  pooling TEXT NOT NULL,
  embedding_dimension INTEGER NOT NULL,
  embedding BLOB NOT NULL,
  checkpoint_sha256 TEXT NOT NULL,
  metadata_sha256 TEXT NOT NULL,
  upstream_revision TEXT NOT NULL,
  device TEXT,
  record_sha256 TEXT NOT NULL,
  rejections TEXT NOT NULL,
  generated_at TEXT NOT NULL,
  ingested_at TEXT NOT NULL,
  UNIQUE (field_id, platform, item_id, preprocessing_version)
);
CREATE INDEX observations_field_time ON observations(field_id, acquisition_time);
""",
]


def migrate(conn: sqlite3.Connection) -> None:
    """Apply pending schema migrations; idempotent and transactional."""
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    if version > SCHEMA_VERSION:
        raise ValueError('Unsupported observation store schema')
    with conn:
        for ddl in MIGRATIONS[version:]:
            conn.executescript(ddl)
        conn.execute(f'PRAGMA user_version={SCHEMA_VERSION}')


def seed_public_field(conn: sqlite3.Connection) -> str:
    """Insert the packaged public AOI as a field row; return its field_id.

    The stored footprint records where context chips are centered, not a
    polygon-masked field aggregate. Field-level sampling and aggregation
    remain explicit later work.
    """
    feature = load_example_feature()
    field_id = feature['id']
    lon, lat = load_example_center()
    with conn:
        conn.execute(
            'INSERT INTO fields(field_id, name, aoi_id, geometry, center_lon, center_lat, created_at) '
            'VALUES(?,?,?,?,?,?,?) ON CONFLICT(field_id) DO NOTHING',
            (field_id, feature.get('properties', {}).get('name') or 'Public example field',
             field_id, json.dumps(load_example_aoi(), allow_nan=False), lon, lat, timestamp(utc_now())),
        )
    return field_id


def open_store(path: Path, *, create: bool = False) -> sqlite3.Connection:
    """Open a migrated observation store; create only when explicitly asked.

    Mirrors watch.open_state conventions: missing databases are refused unless
    ``create``, and a newer schema version is an error, never a downgrade.
    """
    if not create and not path.is_file():
        raise ValueError('Observation store does not exist')
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        migrate(db)
    except Exception:
        db.close()
        raise
    return db
