"""Test acquisition/timing edge cases without invoking the downstream Clay model."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

import importlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pystac
import pytest

from demeter.stac import catalog
from demeter.stac.report import _coverage, build_report
from demeter.stac.schema import PAIRS, timestamp, write_json
from pystac_client.exceptions import APIError

watch = importlib.import_module('demeter.stac.watch')
NOW = datetime(2026, 12, 9, tzinfo=UTC)


def test_sanitized_interval_fixture():
    """Preserve MODIS interval semantics and radiometry from unsigned fixtures."""
    path = Path(__file__).parent / 'fixtures/stac/modis-interval.json'
    value = catalog.normalize_item('planetary-computer', pystac.Item.from_dict(json.loads(path.read_text())), observed_at=NOW)
    assert value['datetime'] is None
    assert value['assets']['sur_refl_b01']['raster:bands'][0]['scale'] == 0.0001


def test_api_errors_are_sanitized_and_routes_continue(monkeypatch):
    """Report every failed route without leaking remote exception URL signatures."""
    def fail(*args, **kwargs):
        """Raise a synthetic API error containing a disposable test signature."""
        raise APIError('bad https://example.org/a?sig=TEST_SECRET')

    monkeypatch.setattr(catalog.Client, 'open', fail)
    results = catalog.search_all(start=NOW - timedelta(days=1), end=NOW)
    assert len(results) == len(PAIRS) and all(not r['complete'] for r in results)
    assert 'TEST_SECRET' not in json.dumps(results)


def test_atomic_serialization_failure_retains_previous_file(tmp_path):
    """Keep previous evidence intact on serialization failure and sanitize NaN."""
    path = tmp_path / 'evidence.json'
    write_json({'old': True}, path)
    with pytest.raises(TypeError):
        write_json({'invalid': object()}, path)
    assert json.loads(path.read_text()) == {'old': True}
    write_json({'nan': float('nan')}, path)
    assert json.loads(path.read_text()) == {'nan': None}


def test_coverage_tolerates_completion_jitter_but_not_duplicates():
    """Allow small timing jitter while rejecting duplicate-slot and failure inflation."""
    polls = [{'completed_at': timestamp(NOW + timedelta(seconds=n * 900 + (n % 3))), 'complete': True}
             for n in range(674)]
    assert _coverage(polls)['campaign_complete']
    assert not _coverage([polls[0]] * 700 + [polls[-1]])['campaign_complete']
    failures = [{'completed_at': timestamp(NOW + timedelta(days=8)), 'complete': False}] * 3
    result = _coverage(polls + failures)
    assert not result['campaign_complete'] and result['persistent_failure']


def test_revised_observation_time_is_excluded_without_rewriting_first_seen(monkeypatch, tmp_path):
    """Mark revised acquisition timestamps anomalous without changing first-seen time."""
    state = tmp_path / 'state.sqlite'
    observations = []

    def query(p, c, *, start, end):
        """Return current synthetic observations with deterministic poll timestamps."""
        return {'provider': p, 'collection': c, 'items': [dict(i, provider=p, collection=c) for i in observations],
                'status': 'ok', 'complete': True, 'started_at': timestamp(end), 'completed_at': timestamp(end)}

    monkeypatch.setattr(watch, 'query_catalog', query)
    watch.poll_once(state, now=NOW)
    observations.append({'id': 'revised', 'datetime': timestamp(NOW - timedelta(days=1)), 'assets': {}})
    watch.poll_once(state, now=NOW + timedelta(minutes=15))
    observations[0]['datetime'] = timestamp(NOW - timedelta(days=2))
    watch.poll_once(state, now=NOW + timedelta(minutes=30))
    report = build_report(state)
    assert all(r['anomalous_items'] == 1 for r in report['results'])
    assert all(r['items'][0]['first_seen_at'] == timestamp(NOW + timedelta(minutes=15)) for r in report['results'])
    assert all(r['upper_bounds']['samples'] == 0 for r in report['results'])
