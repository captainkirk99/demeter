"""Validation, ingest, and chronological queries for embedding observations.

Successful demeter-embed JSON records become immutable observations containing
Clay's unnormalized 1024-value CLS vector and its acquisition/input/model
provenance. This module validates the supported contract, encodes little-endian
float32 blobs, rejects conflicting re-ingest, and retrieves chronological data.
It never loads Clay or normalizes, pools, classifies, or compares embeddings;
those responsibilities belong to the embedding adapter and planned detector.
The implementation uses only the standard library, not NumPy or PyTorch.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import array
import hashlib
import json
import math
import sqlite3
import sys

from demeter.stac.schema import parse_time, scrub, timestamp, utc_now
from demeter.stac.transport import ServiceError

COLLECTION_SENSORS = {'sentinel-2-c1-l2a': 'sentinel-2'}
EXPECTED_PREPROCESSING = 's2-c1-clay15-v1'
EXPECTED_CONDITIONING = 'omitted-zero-v1'
EMBEDDING_DIMENSION = 1024

_TEXT_COLUMNS = ('provider', 'collection', 'sensor', 'platform', 'item_id', 'acquisition_time',
                 'processing_baseline', 'chip_center', 'crs', 'transform', 'shape', 'band_order',
                 'radiometry', 'scl_counts', 'band_nodata_fraction', 'preprocessing_version',
                 'conditioning', 'pooling', 'checkpoint_sha256', 'metadata_sha256',
                 'upstream_revision', 'device', 'record_sha256', 'rejections', 'generated_at',
                 'ingested_at')
LIST_COLUMNS = ('observation_id', 'field_id', 'acquisition_time', 'platform', 'item_id',
                'valid_fraction', 'preprocessing_version')


def sensor_for(collection: str) -> str:
    """Map a STAC collection to a stored sensor label; unknown collections fail."""
    try:
        return COLLECTION_SENSORS[collection]
    except KeyError:
        raise ServiceError('unsupported_collection') from None


def encode_embedding(values) -> bytes:
    """Pack exactly 1024 finite float32 values as little-endian bytes."""
    blob = array.array('f', values)
    if sys.byteorder == 'big':
        blob = blob[:]
        blob.byteswap()
    if len(blob) != EMBEDDING_DIMENSION:
        raise ServiceError('invalid_embedding')
    return blob.tobytes()


def decode_embedding(blob: bytes) -> list[float]:
    """Unpack a stored little-endian float32 embedding blob."""
    values = array.array('f')
    values.frombytes(blob)
    if sys.byteorder == 'big':
        values.byteswap()
    if len(values) != EMBEDDING_DIMENSION:
        raise ServiceError('invalid_stored_embedding')
    return list(values)


def record_sha256(record: dict) -> str:
    """Hash the canonical JSON form of an ingested record for conflict checks."""
    return hashlib.sha256(json.dumps(scrub(record), sort_keys=True, allow_nan=False).encode()).hexdigest()


def _require_json(value, name):
    """Serialize a required provenance list/dict; reject non-container values.

    name identifies the caller's field; errors intentionally expose only the
    shared invalid_record code rather than its potentially sensitive content.
    """
    if not isinstance(value, (dict, list)):
        raise ServiceError('invalid_record')
    return json.dumps(scrub(value), allow_nan=False)


def validate_record(record: dict) -> dict:
    """Validate a schema-1 successful embedding output into column values.

    Only ``status == 'ok'`` run records become observations; new preprocessing
    or conditioning contracts need a new ingest path, not silent acceptance.
    """
    if not isinstance(record, dict) or record.get('schema_version') != 1:
        raise ServiceError('invalid_record')
    if record.get('status') != 'ok':
        raise ServiceError('unsuccessful_record')
    if (record.get('pooling') != 'cls' or record.get('embedding_dimension') != EMBEDDING_DIMENSION
            or record.get('preprocessing_version') != EXPECTED_PREPROCESSING
            or record.get('conditioning') != EXPECTED_CONDITIONING):
        raise ServiceError('unsupported_contract')
    embedding = record.get('embedding')
    if (not isinstance(embedding, list) or len(embedding) != EMBEDDING_DIMENSION
            or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in embedding)):
        raise ServiceError('invalid_embedding')
    for name in ('provider', 'collection', 'item_id', 'crs', 'generated_at',
                 'checkpoint_sha256', 'metadata_sha256', 'upstream_revision'):
        if not isinstance(record.get(name), str) or not record[name]:
            raise ServiceError('invalid_record')
    acquisition = parse_time(record.get('acquisition_time') or '')
    sensor_for(record['collection'])
    if not isinstance(record.get('platform'), str):
        raise ServiceError('invalid_record')
    for name in ('valid_fraction', 'invalid_fraction', 'gsd'):
        value = record.get(name)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ServiceError('invalid_record')
    if not 0 <= record['valid_fraction'] <= 1:
        raise ServiceError('invalid_record')
    return {
        'provider': record['provider'], 'collection': record['collection'],
        'sensor': sensor_for(record['collection']), 'platform': record['platform'],
        'item_id': record['item_id'], 'acquisition_time': timestamp(acquisition),
        'processing_baseline': record.get('processing_baseline'),
        'chip_center': _require_json(record.get('center'), 'center'),
        'crs': record['crs'], 'transform': _require_json(record.get('transform'), 'transform'),
        'shape': _require_json(record.get('shape'), 'shape'), 'gsd': float(record['gsd']),
        'band_order': _require_json(record.get('band_order'), 'band_order'),
        'radiometry': _require_json(record.get('radiometry'), 'radiometry'),
        'scl_counts': _require_json(record.get('scl_counts'), 'scl_counts'),
        'band_nodata_fraction': _require_json(record.get('band_nodata_fraction'), 'band_nodata_fraction'),
        'valid_fraction': float(record['valid_fraction']),
        'invalid_fraction': float(record['invalid_fraction']),
        'preprocessing_version': record['preprocessing_version'],
        'conditioning': record['conditioning'], 'pooling': 'cls',
        'embedding_dimension': EMBEDDING_DIMENSION,
        'embedding': encode_embedding(embedding),
        'checkpoint_sha256': record['checkpoint_sha256'],
        'metadata_sha256': record['metadata_sha256'],
        'upstream_revision': record['upstream_revision'],
        'device': record.get('device'),
        'record_sha256': record_sha256(record),
        'rejections': json.dumps(scrub(record.get('rejections') or []), allow_nan=False),
        'generated_at': timestamp(parse_time(record['generated_at'])),
        'ingested_at': timestamp(utc_now()),
    }


def ingest_record(conn: sqlite3.Connection, record: dict, *, field_id: str) -> dict:
    """Insert one validated observation; identical re-ingest is a no-op.

    The uniqueness key is (field_id, platform, item_id, preprocessing_version).
    A conflicting record under the same key is rejected, never upserted.
    """
    if not conn.execute('SELECT 1 FROM fields WHERE field_id=?', (field_id,)).fetchone():
        raise ServiceError('unknown_field')
    columns = validate_record(record)
    columns['field_id'] = field_id
    names = ['field_id'] + [name for name in columns if name != 'field_id']
    try:
        with conn:
            cursor = conn.execute(
                f'INSERT INTO observations({",".join(names)}) VALUES({",".join("?" for _ in names)})',
                tuple(columns[name] for name in names))
        return {'observation_id': cursor.lastrowid, 'outcome': 'inserted'}
    except sqlite3.IntegrityError:
        pass
    existing = conn.execute(
        'SELECT observation_id, record_sha256, embedding FROM observations '
        'WHERE field_id=? AND platform=? AND item_id=? AND preprocessing_version=?',
        (field_id, columns['platform'], columns['item_id'], columns['preprocessing_version'])).fetchone()
    if existing is None:
        raise ServiceError('ingest_conflict')
    if existing['record_sha256'] != columns['record_sha256'] or existing['embedding'] != columns['embedding']:
        raise ServiceError('conflicting_observation')
    return {'observation_id': existing['observation_id'], 'outcome': 'duplicate'}


def list_observations(conn: sqlite3.Connection, *, field_id: str, start=None, end=None,
                      preprocessing_version: str | None = None) -> list[dict]:
    """Return chronological observation metadata without embedding blobs."""
    clauses, params = ['field_id=?'], [field_id]
    if start is not None:
        clauses.append('acquisition_time>=?')
        params.append(timestamp(start))
    if end is not None:
        clauses.append('acquisition_time<?')
        params.append(timestamp(end))
    if preprocessing_version is not None:
        clauses.append('preprocessing_version=?')
        params.append(preprocessing_version)
    rows = conn.execute(
        f'SELECT {",".join(LIST_COLUMNS)} FROM observations WHERE {" AND ".join(clauses)} '
        'ORDER BY acquisition_time, observation_id', params).fetchall()
    return [dict(row) for row in rows]


def get_embedding(conn: sqlite3.Connection, observation_id: int) -> list[float]:
    """Decode the stored vector for one observation; missing ids fail."""
    row = conn.execute('SELECT embedding FROM observations WHERE observation_id=?',
                       (observation_id,)).fetchone()
    if row is None:
        raise ServiceError('observation_not_found')
    return decode_embedding(row['embedding'])
