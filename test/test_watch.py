# Author: Edward Hartnett, Intelligent Data Design, Inc.

import importlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from demeter.stac.report import build_report
from demeter.stac.schema import PAIRS, timestamp

watch = importlib.import_module('demeter.stac.watch')
NOW = datetime(2026, 12, 9, tzinfo=UTC)
PAIR = next(iter(PAIRS))


def install_query(monkeypatch, items=None, *, complete=True):
    def query(provider, collection, *, start, end):
        values = items(provider, collection, end) if items else []
        return {'provider': provider, 'collection': collection, 'items': values,
                'status': ('ok' if values else 'empty') if complete else 'error', 'complete': complete,
                'started_at': timestamp(end), 'completed_at': timestamp(end + timedelta(seconds=1))}

    monkeypatch.setattr(watch, 'query_catalog', query)


def item(provider, collection, item_id, acquired):
    return {'provider': provider, 'collection': collection, 'id': item_id, 'datetime': timestamp(acquired),
            'start_datetime': None, 'end_datetime': None, 'created': None, 'updated': None, 'assets': {}}


def one_item(item_id, acquired):
    return lambda p, c, now: [item(p, c, item_id, acquired)] if (p, c) == PAIR else []


def route(report, pair=PAIR):
    return next(r for r in report['results'] if (r['provider'], r['collection']) == pair)


def test_baseline_restart_immutable_first_seen(monkeypatch, tmp_path):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch, one_item('baseline', NOW - timedelta(days=2)))
    watch.poll_once(state, now=NOW)
    watch.poll_once(state, now=NOW + timedelta(minutes=15))
    result = route(build_report(state))
    assert result['baseline_items'] == 1 and result['total_items'] == 1
    assert result['items'][0]['first_seen_at'] == timestamp(NOW + timedelta(seconds=1))
    assert result['upper_bounds']['median_seconds'] is None
    assert not result['campaign_complete']


def test_new_item_bounds_and_outage(monkeypatch, tmp_path):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch)
    watch.poll_once(state, now=NOW)
    install_query(monkeypatch, complete=False)
    watch.poll_once(state, now=NOW + timedelta(minutes=15))
    acquired = NOW - timedelta(hours=1)
    install_query(monkeypatch, one_item('new', acquired))
    watch.poll_once(state, now=NOW + timedelta(minutes=45))
    result = route(build_report(state))
    record = result['items'][0]
    assert record['lower_lag_seconds'] == 3600
    assert record['upper_lag_seconds'] == 6301
    assert record['absence_bound_at'] == timestamp(NOW)
    assert result['failed_polls'] == 1
    assert len(result['monitoring_gaps']) == 1
    assert result['upper_bounds']['samples'] == 1


def test_partial_first_seen_remains_censored(monkeypatch, tmp_path):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch, one_item('partial', NOW - timedelta(days=1)), complete=False)
    watch.poll_once(state, now=NOW)
    install_query(monkeypatch, one_item('partial', NOW - timedelta(days=1)))
    watch.poll_once(state, now=NOW + timedelta(minutes=15))
    record = route(build_report(state))['items'][0]
    assert record['baseline'] and record['upper_lag_seconds'] is None


@pytest.mark.parametrize('age', [timedelta(days=90), timedelta(minutes=-10)])
def test_backfill_and_negative_time(monkeypatch, tmp_path, age):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch)
    watch.poll_once(state, now=NOW)
    install_query(monkeypatch, one_item('new', NOW - age))
    watch.poll_once(state, now=NOW + timedelta(minutes=1))
    record = route(build_report(state))['items'][0]
    assert record['lower_lag_seconds'] is None
    assert record['anomaly'] == (age < timedelta(0))


def test_per_provider_identity_and_modis_intervals(monkeypatch, tmp_path):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch)
    watch.poll_once(state, now=NOW)

    def observations(p, c, now):
        result = item(p, c, 'same-id', now - timedelta(hours=4))
        if c.startswith('modis'):
            result.update(datetime=None, start_datetime=timestamp(now - timedelta(days=8)),
                          end_datetime=timestamp(now - timedelta(days=1)))
        return [result]

    install_query(monkeypatch, observations)
    watch.poll_once(state, now=NOW + timedelta(minutes=15))
    report = build_report(state)
    assert all(r['new_items'] == 1 for r in report['results'])
    modis = route(report, ('planetary-computer', 'modis-09A1-061'))
    assert modis['metric'] == 'composite_observation_end_to_first_seen'
    assert modis['items'][0]['datetime'] is None
    assert modis['items'][0]['upper_lag_seconds'] == 86401


def test_polling_refuses_unbound_or_different_aoi_state(monkeypatch, tmp_path):
    state = tmp_path / 'state.sqlite'
    install_query(monkeypatch)
    watch.poll_once(state, now=NOW)
    with sqlite3.connect(state) as db:
        db.execute("UPDATE experiment SET aoi_json='{}'")
        before = db.execute('SELECT COUNT(*) FROM polls').fetchone()[0]
    with pytest.raises(ValueError, match='AOI'):
        watch.poll_once(state, now=NOW)
    with sqlite3.connect(state) as db:
        assert db.execute('SELECT COUNT(*) FROM polls').fetchone()[0] == before
        db.execute('DROP TABLE experiment')
    assert build_report(state)['results']
    with pytest.raises(ValueError, match='AOI'):
        watch.poll_once(state, now=NOW)


def test_schema_validation_and_missing_state(tmp_path):
    with pytest.raises(ValueError, match='does not exist'):
        build_report(tmp_path / 'missing.sqlite')
    state = tmp_path / 'future.sqlite'
    with sqlite3.connect(state) as db:
        db.execute('PRAGMA user_version=2')
    with pytest.raises(ValueError, match='schema'):
        watch.open_state(state, create=True)
    with pytest.raises(ValueError):
        watch.poll_once(state, now=NOW, lookback_days=0)


def test_seven_day_coverage_and_duplicate_polls(tmp_path):
    state = tmp_path / 'state.sqlite'
    db = watch.open_state(state, create=True)
    with db:
        for p, c in PAIRS:
            rows = [(p, c, timestamp(NOW + timedelta(seconds=900 * n)),
                     timestamp(NOW + timedelta(seconds=900 * n)), timestamp(NOW - timedelta(days=60)),
                     timestamp(NOW + timedelta(seconds=900 * n)), 'empty', 1) for n in range(673)]
            db.executemany('INSERT INTO polls(provider,collection,started_at,completed_at,query_start,query_end,status,complete) '
                           'VALUES(?,?,?,?,?,?,?,?)', rows)
    db.close()
    assert build_report(state)['campaign_complete']
    db = watch.open_state(state)
    with db:
        db.execute('UPDATE polls SET complete=0 WHERE id % 2=0')
    db.close()
    assert not build_report(state)['campaign_complete']


def test_duplicates_do_not_fake_coverage(tmp_path):
    state = tmp_path / 'state.sqlite'
    db = watch.open_state(state, create=True)
    with db:
        for p, c in PAIRS:
            for n in range(700):
                at = timestamp(NOW if n < 699 else NOW + timedelta(days=7))
                db.execute('INSERT INTO polls(provider,collection,started_at,completed_at,query_start,query_end,status,complete) '
                           'VALUES(?,?,?,?,?,?,?,?)', (p, c, at, at, at, at, 'empty', 1))
    db.close()
    assert not build_report(state)['campaign_complete']


def test_schedule_skips_overruns_and_interrupt(monkeypatch, tmp_path):
    ticks, calls = [0.0], []

    def poll(*args, **kwargs):
        calls.append(ticks[0])
        ticks[0] += 1500

    monkeypatch.setattr(watch, 'poll_once', poll)
    assert watch.watch(tmp_path / 'state', duration_hours=1, interval_seconds=900,
                       clock=lambda: NOW, monotonic=lambda: ticks[0],
                       sleep=lambda seconds: ticks.__setitem__(0, ticks[0] + seconds)) == 0
    assert calls == [0, 1800]

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(watch, 'poll_once', interrupt)
    assert watch.watch(tmp_path / 'state', duration_hours=1, interval_seconds=900) == 130
    for hours in (0, -1, float('nan'), float('inf')):
        with pytest.raises(ValueError):
            watch.watch(tmp_path / 'state', duration_hours=hours, interval_seconds=900)
