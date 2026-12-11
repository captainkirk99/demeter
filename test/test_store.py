"""Test immutable storage of synthetic Clay observations without loading a model."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import json
import re
import sqlite3
from pathlib import Path

import pytest

from demeter.stac.schema import parse_time
from demeter.stac.transport import ServiceError
from demeter.store.cli import main
from demeter.store.db import SCHEMA_VERSION, open_store, seed_public_field
from demeter.store.records import (decode_embedding, encode_embedding, get_embedding,
                                   ingest_record, list_observations, record_sha256, sensor_for)

ROOT = Path(__file__).resolve().parents[1]


def record(**changes):
    """Create a successful synthetic embedding record with configurable provenance."""
    base = {
        'schema_version': 1, 'preprocessing_version': 's2-c1-clay15-v1',
        'conditioning': 'omitted-zero-v1', 'generated_at': '2026-12-10T12:00:00Z',
        'status': 'ok', 'provider': 'earth-search', 'collection': 'sentinel-2-c1-l2a',
        'item_id': 'S2C_T11SKA_20261201T000000_L2A', 'platform': 'sentinel-2c',
        'acquisition_time': '2026-12-01T18:00:00Z', 'processing_baseline': '05.13',
        'aoi': 'central-valley-public-example', 'center': [-120.5, 37.0],
        'crs': 'EPSG:32610', 'transform': [10.0, 0.0, 500000.0, 0.0, -10.0, 4100000.0],
        'shape': [10, 256, 256], 'gsd': 10,
        'band_order': ['blue', 'green', 'red', 'rededge1', 'rededge2', 'rededge3',
                       'nir', 'nir08', 'swir16', 'swir22'],
        'radiometry': {key: {'scale': 0.0001, 'offset': -0.1, 'nodata': 0}
                       for key in ('blue', 'green', 'red')},
        'scl_counts': {'4': 50000, '5': 10000}, 'band_nodata_fraction': {'blue': 0.0},
        'valid_fraction': 0.97, 'invalid_fraction': 0.03, 'rejections': [],
        'checkpoint_sha256': 'a' * 64, 'metadata_sha256': 'b' * 64,
        'upstream_revision': 'f14e698f3c237cabf8d28dec669a362d66625381',
        'device': 'cpu', 'pooling': 'cls', 'embedding_dimension': 1024,
        'embedding': [i * 0.001 for i in range(1024)],
    }
    base.update(changes)
    return base


@pytest.fixture
def store(tmp_path):
    """Yield an isolated migrated SQLite store seeded with the public AOI."""
    db = open_store(tmp_path / 'store.sqlite', create=True)
    field_id = seed_public_field(db)
    yield db, field_id
    db.close()


def test_open_store_requires_existing(tmp_path):
    """Create databases only when the caller explicitly requests creation."""
    with pytest.raises(ValueError):
        open_store(tmp_path / 'missing.sqlite')
    db = open_store(tmp_path / 'new.sqlite', create=True)
    db.close()
    assert open_store(tmp_path / 'new.sqlite')


def test_migration_idempotent_and_versioned(tmp_path):
    """Set the expected schema version and refuse a future database version."""
    db = open_store(tmp_path / 's.sqlite', create=True)
    assert db.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION
    db.execute(f'PRAGMA user_version={SCHEMA_VERSION + 1}')
    with pytest.raises(ValueError):
        open_store(tmp_path / 's.sqlite')
    db.close()


def test_seed_public_field_idempotent(store):
    """Seed the public context footprint without duplicating its stable field ID."""
    db, field_id = store
    assert field_id == 'central-valley-public-example'
    assert seed_public_field(db) == field_id
    row = db.execute('SELECT * FROM fields').fetchone()
    assert json.loads(row['geometry'])['type'] == 'Polygon'


def test_sensor_for_rejects_unknown():
    """Accept the supported optical collection, not an unimplemented SAR contract."""
    assert sensor_for('sentinel-2-c1-l2a') == 'sentinel-2'
    with pytest.raises(ServiceError):
        sensor_for('sentinel-1-grd')


def test_embedding_round_trip_exact():
    """Round-trip exactly representable float32 values and reject wrong dimensions."""
    values = [i * 0.25 - 100 for i in range(1024)]
    blob = encode_embedding(values)
    assert len(blob) == 4096
    assert decode_embedding(blob) == values
    with pytest.raises(ServiceError):
        encode_embedding([0.0] * 10)


def test_ingest_insert_duplicate_conflict(store):
    """Insert once, tolerate identical re-ingest and refuse conflicting vectors."""
    db, field_id = store
    result = ingest_record(db, record(), field_id=field_id)
    assert result['outcome'] == 'inserted'
    assert ingest_record(db, record(), field_id=field_id) == {
        'observation_id': result['observation_id'], 'outcome': 'duplicate'}
    with pytest.raises(ServiceError, match='conflicting_observation'):
        ingest_record(db, record(embedding=[1.0] * 1024), field_id=field_id)


def test_ingest_new_preprocessing_is_distinct_row(store):
    """Reject unsupported preprocessing while allowing distinct same-contract items."""
    db, field_id = store
    first = ingest_record(db, record(), field_id=field_id)
    changed = record(preprocessing_version='s2-c1-clay15-v2')
    # A new contract is rejected today; a same-contract distinct item inserts.
    with pytest.raises(ServiceError):
        ingest_record(db, changed, field_id=field_id)
    second = ingest_record(db, record(item_id='S2C_T11SKA_20261202T000000_L2A'),
                           field_id=field_id)
    assert second['observation_id'] != first['observation_id']


def test_ingest_validation_rejections(store):
    """Refuse failed, incompatible, malformed or nonfinite observation records."""
    db, field_id = store
    bad = [
        record(status='error', reason='no_usable_scene'),
        record(schema_version=2), record(preprocessing_version='other-v9'),
        record(conditioning='other'), record(pooling='mean'),
        record(embedding=[0.0] * 100), record(embedding=[float('nan')] * 1024),
        record(collection='landsat-c2-l2'), record(acquisition_time='2026-12-01T18:00:00'),
        record(valid_fraction=1.5),
    ]
    for candidate in bad:
        with pytest.raises((ServiceError, ValueError)):
            ingest_record(db, candidate, field_id=field_id)
    assert list_observations(db, field_id=field_id) == []


def test_unknown_field_rejected(store):
    """Require an existing field association before inserting an observation."""
    db, _ = store
    with pytest.raises(ServiceError):
        ingest_record(db, record(), field_id='nope')


def test_list_observations_chronological_and_filtered(store):
    """Order metadata by acquisition time and apply field/date/contract filters."""
    db, field_id = store
    ingest_record(db, record(item_id='B', acquisition_time='2026-12-05T18:00:00Z'), field_id=field_id)
    ingest_record(db, record(item_id='A', acquisition_time='2026-12-01T18:00:00Z'), field_id=field_id)
    rows = list_observations(db, field_id=field_id)
    assert [r['item_id'] for r in rows] == ['A', 'B']
    assert 'embedding' not in rows[0]
    windowed = list_observations(db, field_id=field_id,
                                 start=parse_time('2026-12-03T00:00:00Z'),
                                 end=parse_time('2026-12-10T00:00:00Z'))
    assert [r['item_id'] for r in windowed] == ['B']
    assert list_observations(db, field_id=field_id, preprocessing_version='nope') == []


def test_get_embedding_hit_and_miss(store):
    """Decode an existing vector at float32 precision and report a missing ID."""
    db, field_id = store
    inserted = ingest_record(db, record(), field_id=field_id)
    stored = get_embedding(db, inserted['observation_id'])
    assert stored == pytest.approx([i * 0.001 for i in range(1024)], abs=1e-6)
    with pytest.raises(ServiceError):
        get_embedding(db, 9999)


def test_cli_init_ingest_list_show(tmp_path, capsys):
    """Exercise local store commands, duplicate/conflict outcomes and input errors."""
    db_path = tmp_path / 'cli.sqlite'
    assert main(['init', '--db', str(db_path)]) == 0
    assert 'central-valley-public-example' in capsys.readouterr().out
    assert main(['init', '--db', str(db_path)]) == 2

    source = tmp_path / 'run.json'
    source.write_text(json.dumps(record()))
    assert main(['ingest', '--db', str(db_path), str(source)]) == 0
    assert 'inserted observation_id=1' in capsys.readouterr().out
    assert main(['ingest', '--db', str(db_path), str(source)]) == 0
    assert 'duplicate observation_id=1' in capsys.readouterr().out

    source.write_text(json.dumps(record(embedding=[2.0] * 1024)))
    assert main(['ingest', '--db', str(db_path), str(source)]) == 1
    assert 'conflicting_observation' in capsys.readouterr().err

    assert main(['list', '--db', str(db_path)]) == 0
    assert 'S2C_T11SKA_20261201T000000_L2A' in capsys.readouterr().out
    assert main(['list', '--db', str(db_path), '--json']) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]['item_id'] == 'S2C_T11SKA_20261201T000000_L2A'
    assert main(['show', '--db', str(db_path), '1']) == 0
    assert json.loads(capsys.readouterr().out)[0] == 0.0
    assert main(['show', '--db', str(db_path), '42']) == 1

    assert main(['list', '--db', str(tmp_path / 'missing.sqlite')]) == 2
    bad = tmp_path / 'bad.json'
    bad.write_text('not json')
    assert main(['ingest', '--db', str(db_path), str(bad)]) == 2


def test_store_modules_are_unsigned():
    """Keep the storage implementation free of signed URLs and HTTP acquisition."""
    for path in (ROOT / 'src/demeter/store').glob('*.py'):
        text = path.read_text()
        assert not re.search(r'[?&](sig|token|se|sp|sv|X-Amz-Signature)=', text, flags=re.I), path
        assert 'requests.' not in text and 'urlopen' not in text, path


def test_store_needs_no_optional_imports():
    """Keep storage importable in the test environment without loading Clay."""
    import demeter.store.cli
    import demeter.store.db
    import demeter.store.records
    for module in (demeter.store.cli, demeter.store.db, demeter.store.records):
        assert module.__name__.startswith('demeter.store')
