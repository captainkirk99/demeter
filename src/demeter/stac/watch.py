"""Restartable, explicitly experimental first-seen catalog polling.

Each poll searches configured routes and transactionally records first-seen
items plus query success/failure in an AOI-bound SQLite experiment. Restarting
preserves history; failed/capped searches cannot establish absence evidence.
The scheduler skips missed slots instead of building a queue of delayed polls.
No imagery or Clay encoder is used: this measures catalog availability, not
model inference, quality-screened observations, or pass-to-alert delivery.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import json
import math
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from demeter.stac.catalog import query_catalog
from demeter.stac.schema import PAIRS, load_example_feature, scrub, timestamp, utc_now

DDL = """
CREATE TABLE polls (
 id INTEGER PRIMARY KEY, provider TEXT NOT NULL, collection TEXT NOT NULL,
 started_at TEXT NOT NULL, completed_at TEXT NOT NULL, query_start TEXT NOT NULL,
 query_end TEXT NOT NULL, status TEXT NOT NULL, complete INTEGER NOT NULL,
 error_code TEXT, error_message TEXT
);
CREATE TABLE items (
 provider TEXT NOT NULL, collection TEXT NOT NULL, item_id TEXT NOT NULL,
 first_seen_at TEXT NOT NULL, first_poll_id INTEGER NOT NULL,
 previous_complete_poll_id INTEGER, baseline INTEGER NOT NULL, metadata_json TEXT NOT NULL,
 PRIMARY KEY(provider, collection, item_id)
);
CREATE INDEX poll_route_time ON polls(provider, collection, started_at);
CREATE TABLE experiment (aoi_json TEXT NOT NULL);
"""


def open_state(path: Path, *, create: bool = False) -> sqlite3.Connection:
    """Open schema-1 state; require matching AOI identity before polling writes.

    New states bind their public AOI. Untagged historical states remain readable
    for reports but cannot be resumed under a different query experiment.
    """
    if not create and not path.is_file():
        raise ValueError('Polling state does not exist')
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version == 0 and create and not db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        db.executescript(DDL + '\nPRAGMA user_version=1;')
        with db:
            db.execute('INSERT INTO experiment VALUES(?)', (json.dumps(load_example_feature()),))
        version = 1
    if version != 1:
        db.close()
        raise ValueError('Unsupported polling state schema')
    if create:
        tagged = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='experiment'").fetchone()
        records = db.execute('SELECT aoi_json FROM experiment').fetchall() if tagged else []
        if len(records) != 1 or json.loads(records[0]['aoi_json']) != load_example_feature():
            db.close()
            raise ValueError('Polling state AOI is unknown or different; use a new state file')
    return db


def poll_once(state_path: Path, *, now, lookback_days: int = 60) -> dict:
    """Poll all routes and commit each completed result, preserving first-seen time.

    Failed or capped queries cannot establish absence evidence. The first complete
    query establishes a baseline; items seen before it remain left-censored.
    """
    timestamp(now)
    if lookback_days < 1:
        raise ValueError('Lookback must be at least one day')
    start = now - timedelta(days=lookback_days)
    db = open_state(state_path, create=True)
    statuses = []
    try:
        for provider, collection in PAIRS:
            result = query_catalog(provider, collection, start=start, end=now)
            started = result.get('started_at', timestamp(now))
            completed = result.get('completed_at', timestamp(utc_now()))
            complete = bool(result['complete'] and result['status'] in ('ok', 'empty'))
            with db:
                previous = db.execute(
                    'SELECT id FROM polls WHERE provider=? AND collection=? AND complete=1 ORDER BY id DESC LIMIT 1',
                    (provider, collection),
                ).fetchone()
                cursor = db.execute(
                    'INSERT INTO polls(provider,collection,started_at,completed_at,query_start,query_end,status,complete,error_code,error_message) '
                    'VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (provider, collection, started, completed, timestamp(start), timestamp(now),
                     result['status'], int(complete), result.get('error_code'), scrub(result.get('error_message'))),
                )
                for item in result['items']:
                    item_id = item['id']
                    if (item['provider'], item['collection']) != (provider, collection):
                        raise ValueError('Polling item route mismatch')
                    metadata = scrub(item)
                    existing = db.execute(
                        'SELECT metadata_json FROM items WHERE provider=? AND collection=? AND item_id=?',
                        (provider, collection, item_id),
                    ).fetchone()
                    if existing:
                        old = json.loads(existing['metadata_json'])
                        if old.get('timing_anomaly') or any(old.get(k) != metadata.get(k) for k in
                                                           ('datetime', 'start_datetime', 'end_datetime')):
                            metadata['timing_anomaly'] = True
                    db.execute(
                        'INSERT INTO items VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(provider,collection,item_id) '
                        'DO UPDATE SET metadata_json=excluded.metadata_json',
                        (provider, collection, item_id, completed, cursor.lastrowid,
                         previous['id'] if previous and complete else None,
                         int(not previous or not complete), json.dumps(metadata, allow_nan=False)),
                    )
            statuses.append({'provider': provider, 'collection': collection, 'status': result['status']})
    finally:
        db.close()
    return {'schema_version': 1, 'started_at': timestamp(now), 'results': statuses}


def watch(state_path: Path, *, duration_hours: float, interval_seconds: int,
          lookback_days: int = 60, clock=utc_now, monotonic=time.monotonic, sleep=time.sleep) -> int:
    """Poll sequentially on scheduled slots; restart state without rewriting history.

    Clock, monotonic timer, and sleeper can be injected in offline tests. Missed
    slots are skipped, never queued. Ctrl-C preserves completed transactions.
    """
    if not math.isfinite(duration_hours) or duration_hours <= 0 or interval_seconds <= 0 or lookback_days < 1:
        raise ValueError('Duration, interval, and lookback must be positive')
    began = monotonic()
    deadline = began + duration_hours * 3600
    try:
        while monotonic() < deadline:
            poll_once(state_path, now=clock(), lookback_days=lookback_days)
            elapsed = monotonic() - began
            next_slot = began + (math.floor(elapsed / interval_seconds) + 1) * interval_seconds
            sleep(max(0, min(next_slot, deadline) - monotonic()))
    except KeyboardInterrupt:
        return 130
    return 0
