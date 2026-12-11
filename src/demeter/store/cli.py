"""demeter-store: initialize, ingest, and list stored embedding observations.

The CLI persists successful Clay observation candidates, lists chronological
metadata, or shows one decoded vector using the stdlib SQLite store. Clay is
not initialized or run here: inputs are existing local demeter-embed outputs,
not pixels or checkpoints. Listing/showing a vector does not assign it a health
meaning or create an alert; immutable ingest and provenance support later work.

Author: Edward Hartnett, Intelligent Data Design, Inc.

Usage: demeter-store init --db PATH; demeter-store ingest --db PATH FILE...;
demeter-store list --db PATH [--field ID] [--start UTC] [--end UTC] [--json].
The store never uses the network; unsigned local JSON files only.
"""

import argparse
import json
import sys
from pathlib import Path

from demeter.stac.schema import parse_time
from demeter.stac.transport import ServiceError
from demeter.store.db import open_store, seed_public_field
from demeter.store.records import get_embedding, ingest_record, list_observations


def parser() -> argparse.ArgumentParser:
    """Build the import-safe store CLI parser."""
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init', help='Create and migrate a store, seeding the public field')
    ingest = commands.add_parser('ingest', help='Insert demeter-embed run JSON records')
    listing = commands.add_parser('list', help='Show chronological observation metadata')
    show = commands.add_parser('show', help='Print one stored embedding vector')
    for command in (init, ingest, listing, show):
        command.add_argument('--db', type=Path, required=True)
    ingest.add_argument('files', type=Path, nargs='+')
    listing.add_argument('--field')
    listing.add_argument('--start')
    listing.add_argument('--end')
    listing.add_argument('--preprocessing-version')
    listing.add_argument('--json', action='store_true')
    show.add_argument('observation_id', type=int)
    return root


def main(argv: list[str] | None = None) -> int:
    """Run init/ingest/list/show; return 0 success, 1 failure, 2 bad input."""
    args = parser().parse_args(argv)
    try:
        if args.command == 'init':
            if args.db.exists():
                raise ValueError('Store already exists; refusing to overwrite')
            db = open_store(args.db, create=True)
            try:
                print(f'field_id: {seed_public_field(db)}')
            finally:
                db.close()
            return 0
        db = open_store(args.db)
        try:
            if args.command == 'ingest':
                for path in args.files:
                    record = json.loads(path.read_text())
                    result = ingest_record(db, record, field_id=_default_field(db))
                    print(f'{path}: {result["outcome"]} observation_id={result["observation_id"]}')
                return 0
            if args.command == 'show':
                print(json.dumps(get_embedding(db, args.observation_id)))
                return 0
            start = parse_time(args.start) if args.start else None
            end = parse_time(args.end) if args.end else None
            if start and end and start >= end:
                raise ValueError('Start must precede end')
            field = args.field or _default_field(db)
            rows = list_observations(db, field_id=field, start=start, end=end,
                                     preprocessing_version=args.preprocessing_version)
            if args.json:
                print(json.dumps(rows, indent=2, allow_nan=False))
            else:
                for row in rows:
                    print(f"{row['observation_id']} {row['acquisition_time']} "
                          f"{row['platform']} {row['item_id']} {row['valid_fraction']:.4f}")
            return 0
        finally:
            db.close()
    except ServiceError as exc:
        print(exc.code, file=sys.stderr)
        return 1
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print('invalid_input' if not isinstance(exc, json.JSONDecodeError) else 'invalid_json',
              file=sys.stderr)
        return 2
    except OSError:
        print('local_io_error', file=sys.stderr)
        return 2


def _default_field(db) -> str:
    """Return the first seeded field ID, or fail when the store contains no field."""
    row = db.execute('SELECT field_id FROM fields ORDER BY field_id LIMIT 1').fetchone()
    if row is None:
        raise ServiceError('no_fields')
    return row['field_id']


if __name__ == '__main__':
    raise SystemExit(main())
