"""Command-line entry point for the fixed public STAC experiment.

The demeter-stac commands discover scenes, probe small raster windows, collect
first-seen polling state, report timing bounds, and test Sentinel-1 chipping
feasibility. They establish data access before the separate demeter-embed Clay
path, but do not load a checkpoint, create Clay embeddings, or detect events.
Public AOI and no-paid-fallback restrictions apply to every command; nonzero
exit statuses distinguish incomplete evidence from successful operations.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import argparse
import sqlite3
import sys
from pathlib import Path

from demeter.stac.catalog import search_all, write_manifest
from demeter.stac.probe import probe_assets
from demeter.stac.report import build_report
from demeter.stac.sar_chip import newest_iw_record, s1_chip_check
from demeter.stac.schema import parse_time, read_manifest, timestamp, utc_now, write_json
from demeter.stac.watch import watch


def main(argv: list[str] | None = None) -> int:
    """Run search/probe/watch/report; return 0 for success, 1 incomplete, 2 bad input."""
    parser = argparse.ArgumentParser(description='Demeter fixed-AOI STAC experiment (no paid access)')
    sub = parser.add_subparsers(dest='command', required=True)
    search = sub.add_parser('search', help='Query all configured provider/product routes')
    search.add_argument('--start', required=True, type=parse_time)
    search.add_argument('--end', required=True, type=parse_time)
    search.add_argument('--output', required=True, type=Path)
    probe = sub.add_parser('probe', help='Read bounded reflectance/quality windows')
    probe.add_argument('--input', required=True, type=Path)
    probe.add_argument('--output', required=True, type=Path)
    poll = sub.add_parser('watch', help='Collect first-seen evidence in local SQLite state')
    poll.add_argument('--state', required=True, type=Path)
    poll.add_argument('--duration-hours', required=True, type=float)
    poll.add_argument('--interval-seconds', required=True, type=int)
    poll.add_argument('--lookback-days', type=int, default=60)
    report = sub.add_parser('report', help='Report timing bounds and campaign coverage')
    report.add_argument('--state', required=True, type=Path)
    report.add_argument('--output', required=True, type=Path)
    chip = sub.add_parser('s1-chip-check', help='Test whether stacchip can chip a Sentinel-1 GRD item')
    chip.add_argument('--input', required=True, type=Path)
    chip.add_argument('--item-id', default=None)
    chip.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'search':
            if args.start >= args.end:
                raise ValueError('Query start must precede end')
            results = search_all(start=args.start, end=args.end)
            write_manifest(results, args.output)
            return int(not all(r['complete'] for r in results))
        if args.command == 'probe':
            result = probe_assets(read_manifest(args.input))
            write_json(result, args.output)
            return int(any(a['status'] != 'readable' for r in result['results'] for a in r['assets']))
        if args.command == 'watch':
            return watch(args.state, duration_hours=args.duration_hours,
                         interval_seconds=args.interval_seconds, lookback_days=args.lookback_days)
        if args.command == 'report':
            result = build_report(args.state)
            write_json(result, args.output)
            return int(not result['campaign_complete'])
        record = newest_iw_record(read_manifest(args.input), args.item_id)
        result = s1_chip_check(record)
        write_json({'schema_version': 1, 'generated_at': timestamp(utc_now()), 'check': result},
                   args.output)
        return int(not (result['indexer_ok'] and result['chip_reads_ok']))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        print(f'Invalid input or state ({type(exc).__name__}); check arguments and schema.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
