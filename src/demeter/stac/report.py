"""Conservative timing bounds and explicit monitoring-coverage accounting.

Read polling state to distinguish acquisition time, first-seen availability,
left censoring, outages and MODIS composite observation windows. The seven-hour
campaign gate applies to the original six routes, with CDSE reported separately.
This is catalog-publication evidence, not Clay inference timing or alert latency.
No imagery, checkpoint or embedding is consumed; the report explains how much
usable discovery evidence exists before any downstream model processing.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import hashlib
import json
import math
import statistics
from datetime import timedelta
from pathlib import Path

from demeter.stac.schema import PAIRS, parse_time, timestamp, utc_now
from demeter.stac.watch import open_state

INTERVAL = 900
CAMPAIGN_SECONDS = 7 * 3600
CAMPAIGN_PAIRS = tuple(pair for pair in PAIRS if pair[0] != 'copernicus-dataspace')


def _stats(values):
    """Return count, median and nearest-rank p95 seconds, or nulls without samples."""
    values = sorted(values)
    return {'samples': len(values), 'median_seconds': statistics.median(values) if values else None,
            'p95_seconds': values[math.ceil(0.95 * len(values)) - 1] if values else None}


def _coverage(polls):
    """Measure distinct occupied 15-minute slots over a seven-hour complete span.

    Duplicate polls cannot fill extra slots. Return gaps and trailing failures
    separately; at least 90% coverage and fewer than three trailing failures
    are required for this route's campaign_complete flag.
    """
    complete = sorted({parse_time(p['completed_at']) for p in polls if p['complete']})
    qualifying = None
    for start in complete:
        end = start + timedelta(seconds=CAMPAIGN_SECONDS)
        if not complete or end > complete[-1]:
            break
        occupied = {round((t - start).total_seconds() / INTERVAL) for t in complete if start <= t <= end}
        fraction = len(occupied) / (CAMPAIGN_SECONDS // INTERVAL + 1)
        if fraction >= 0.9:
            qualifying = {'start': timestamp(start), 'end': timestamp(end), 'coverage_fraction': fraction}
            break
    trailing = 0
    for poll in reversed(polls):
        if poll['complete']:
            break
        trailing += 1
    gaps = [{'start': timestamp(a), 'end': timestamp(b), 'seconds': (b - a).total_seconds()}
            for a, b in zip(complete, complete[1:]) if (b - a).total_seconds() > INTERVAL * 1.5]
    return {
        'complete_polls': sum(bool(p['complete']) for p in polls),
        'failed_polls': sum(not p['complete'] for p in polls),
        'distinct_complete_times': len(complete),
        'first_complete_at': timestamp(complete[0]) if complete else None,
        'last_complete_at': timestamp(complete[-1]) if complete else None,
        'monitored_span_seconds': (complete[-1] - complete[0]).total_seconds() if complete else 0,
        'monitoring_gaps': gaps, 'qualifying_window': qualifying,
        'trailing_failed_polls': trailing, 'persistent_failure': trailing >= 3,
        'campaign_complete': qualifying is not None and trailing < 3,
    }


def _timing(row, polls, composite):
    """Derive conservative publication bounds from first-seen and prior absence.

    Keep baseline/partial observations censored and timestamp anomalies out of
    statistics. Composite products use observation end, not an invented pass.
    """
    metadata = json.loads(row['metadata_json'])
    output = {
        'item_id': row['item_id'], 'first_seen_at': row['first_seen_at'],
        'baseline': bool(row['baseline']), 'anomaly': False,
        **{k: metadata.get(k) for k in ('datetime', 'start_datetime', 'end_datetime', 'created', 'updated')},
        'lower_lag_seconds': None, 'upper_lag_seconds': None, 'metadata_proxy_seconds': {},
        'absence_bound_at': None, 'availability_upper_bound_at': row['first_seen_at'],
        'censored': bool(row['baseline']),
    }
    try:
        seen = parse_time(row['first_seen_at'])
        reference = metadata.get('end_datetime') if composite else metadata.get('datetime')
        if reference is None:
            raise ValueError('Missing observation time')
        acquired = parse_time(reference)
        if metadata.get('timing_anomaly') or acquired > seen:
            raise ValueError('Invalid observation time')
        if metadata.get('start_datetime') and parse_time(metadata['start_datetime']) > acquired:
            raise ValueError('Reversed observation interval')
        for key in ('created', 'updated'):
            if metadata.get(key):
                delta = (parse_time(metadata[key]) - acquired).total_seconds()
                if delta >= 0:
                    output['metadata_proxy_seconds'][key] = delta
        if row['baseline']:
            return output
        output['upper_lag_seconds'] = (seen - acquired).total_seconds()
        previous = polls.get(row['previous_complete_poll_id'])
        if previous and previous['complete']:
            query_start, query_end = parse_time(previous['query_start']), parse_time(previous['query_end'])
            interval_start = parse_time(metadata['start_datetime']) if composite and metadata.get('start_datetime') else acquired
            if query_start <= acquired and interval_start <= query_end:
                lower = parse_time(previous['started_at'])
                if lower <= seen:
                    output['absence_bound_at'] = timestamp(lower)
                    output['lower_lag_seconds'] = max(0, (lower - acquired).total_seconds())
        output['censored'] = output['lower_lag_seconds'] is None
    except (ValueError, TypeError):
        output.update(anomaly=True, upper_lag_seconds=None, lower_lag_seconds=None)
    return output


def build_report(state_path: Path) -> dict:
    """Report per-route first-seen bounds; never equate composite lag to pass latency.

    Coverage requires a seven-hour window with >=90% occupied 15-minute slots
    for the original six routes; CDSE is reported but not a completion gate.
    Three trailing failed polls flag persistent failure.
    No-sample statistics are null rather than a claimed zero latency.
    """
    db = open_state(state_path)
    try:
        polls = [dict(r) for r in db.execute('SELECT * FROM polls ORDER BY id')]
        rows = [dict(r) for r in db.execute('SELECT * FROM items ORDER BY provider,collection,item_id')]
    finally:
        db.close()
    by_id = {p['id']: p for p in polls}
    results = []
    for provider, collection in PAIRS:
        route_polls = [p for p in polls if (p['provider'], p['collection']) == (provider, collection)]
        composite = collection.startswith('modis-')
        items = [_timing(r, by_id, composite) for r in rows
                 if (r['provider'], r['collection']) == (provider, collection)]
        values = [item['upper_lag_seconds'] for item in items
                  if not item['anomaly'] and item['upper_lag_seconds'] is not None]
        results.append({
            'provider': provider, 'collection': collection,
            'required_for_campaign': (provider, collection) in CAMPAIGN_PAIRS,
            'metric': 'composite_observation_end_to_first_seen' if composite else 'acquisition_to_first_seen',
            **_coverage(route_polls), 'total_items': len(items),
            'baseline_items': sum(i['baseline'] for i in items),
            'new_items': sum(not i['baseline'] for i in items),
            'censored_items': sum(i['censored'] for i in items),
            'anomalous_items': sum(i['anomaly'] for i in items),
            'upper_bounds': _stats(values), 'insufficient_new_item_evidence': not values, 'items': items,
        })
    with state_path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {
        'schema_version': 1, 'generated_at': timestamp(utc_now()), 'state_sha256': digest,
        'expected_interval_seconds': INTERVAL, 'required_hours': 7,
        'campaign_complete': all(r['campaign_complete'] for r in results if r['required_for_campaign']),
        'results': results,
    }
