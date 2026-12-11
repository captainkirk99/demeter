"""Query the fixed public AOI and preserve provider-specific metadata.

Each provider/collection is searched independently with pagination, explicit
item caps and platform filtering. Unsigned manifests retain band, radiometry,
projection and observation-time metadata needed to investigate downstream
inputs. Catalog access does not prove free pixels, usable coverage, or quality.
This module does not initialize Clay or produce model tensors or embeddings;
the optical embedding reader performs its own raw-item query for its stricter
ten-band contract rather than mistaking this normalized manifest for that input.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

from datetime import datetime
from pathlib import Path

import pystac
from pystac_client import Client
from pystac_client.exceptions import APIError

from demeter.stac.cds import is_iw_grd
from demeter.stac.schema import (
    PAIRS, ROOTS, CatalogResult, load_example_aoi, load_example_feature, parse_time,
    scrub, timestamp, unsigned_url, utc_now, write_json,
)
from demeter.stac.transport import BoundedIO, ServiceError


def _time(value):
    """Normalize a present provider timestamp to UTC, preserving absence as None."""
    return timestamp(parse_time(value)) if value else None


def normalize_item(provider: str, item: pystac.Item, *, observed_at: datetime,
                   collection_metadata: dict | None = None) -> dict:
    """Normalize one item without fetching links or retaining signed URLs.

    Collection metadata optionally supplies license and item-assets defaults.
    Missing scale, nodata, wavelengths, and timestamps remain null.
    """
    collection = item.collection_id
    config = PAIRS[provider, collection]
    metadata = collection_metadata or {}
    props = item.properties
    assets = {}
    for key, asset in item.assets.items():
        inherited = (metadata.get('item_assets') or {}).get(key, {})
        definition = {**inherited, **asset.to_dict()}
        projection = {k: v for k, v in props.items() if k.startswith('proj:')}
        projection.update({k: v for k, v in definition.items() if k.startswith('proj:')})
        assets[key] = {
            'key': key, 'href': unsigned_url(asset.href), 'type': definition.get('type'),
            'roles': definition.get('roles', []), 'eo:bands': definition.get('eo:bands'),
            'raster:bands': definition.get('raster:bands'), 'projection': projection,
        }
    required = list(config['bands'].values()) + config['quality']
    return scrub({
        'provider': provider, 'collection': collection, 'id': item.id,
        'platform': props.get('platform'),
        **{name: _time(props.get(name)) for name in
           ('datetime', 'start_datetime', 'end_datetime', 'created', 'updated')},
        'observed_at': timestamp(observed_at), 'bbox': item.bbox, 'geometry': item.geometry,
        'license': props.get('license', metadata.get('license')),
        'published': _time(props.get('published')),
        'instrument_mode': props.get('sar:instrument_mode'),
        'orbit_state': props.get('sat:orbit_state'),
        'polarizations': props.get('sar:polarizations'),
        'product_type': props.get('product:type'),
        'assets': assets, 'missing_assets': [key for key in required if key not in assets],
    })


def query_catalog(provider: str, collection: str, *, start, end, max_items: int = 5000) -> dict:
    """Search all pages for one configured route, reporting partial results honestly.

    Datetimes must be aware and ordered. The safety cap counts raw items before
    platform filtering/deduplication; reaching it always marks the query incomplete.
    """
    if (provider, collection) not in PAIRS or max_items <= 0:
        raise ValueError('Unknown route or invalid item cap')
    start_text, end_text = timestamp(start), timestamp(end)
    if start >= end:
        raise ValueError('Query start must precede end')
    result: CatalogResult = {
        'provider': provider, 'collection': collection, 'status': 'error', 'complete': False,
        'items': [], 'error_code': None, 'error_message': None,
        'query_start': start_text, 'query_end': end_text,
        'started_at': timestamp(utc_now()), 'completed_at': '', 'collection_metadata': {},
    }
    io = BoundedIO()
    try:
        client = Client.open(ROOTS[provider], stac_io=io)
        definition = client.get_collection(collection).to_dict()
        metadata = {key: definition.get(key) for key in
                    ('title', 'description', 'license', 'extent', 'item_assets', 'summaries')}
        metadata['license_links'] = [unsigned_url(link['href']) for link in definition.get('links', [])
                                     if link.get('rel') == 'license']
        result['collection_metadata'] = scrub(metadata)
        seen = set()
        search = client.search(
            collections=[collection], intersects=load_example_aoi(),
            datetime=f'{start_text}/{end_text}', limit=100,
        )
        for count, item in enumerate(search.items(), 1):
            keep = item.id not in seen
            if collection == 'landsat-c2-l2':
                keep = keep and item.properties.get('platform') in ('landsat-8', 'landsat-9')
            elif collection == 'sentinel-1-grd':
                keep = keep and is_iw_grd(item)
            if keep:
                if item.collection_id != collection:
                    raise ServiceError('unexpected_item_collection')
                result['items'].append(normalize_item(provider, item, observed_at=utc_now(),
                                                       collection_metadata=metadata))
                seen.add(item.id)
            if count >= max_items:
                result.update(status='truncated', error_code='item_cap', error_message='Raw item safety cap reached')
                break
        else:
            result.update(status='ok' if result['items'] else 'empty', complete=True)
    except ServiceError as exc:
        result.update(status='unavailable' if exc.status == 404 else 'error',
                      error_code=f'http_{exc.status}' if exc.status else exc.code,
                      error_message=str(exc))
    except (ValueError, KeyError, TypeError, pystac.STACError, APIError):
        result.update(status='error', error_code='invalid_metadata', error_message='Invalid catalog metadata')
    finally:
        io.session.close()
        result['completed_at'] = timestamp(utc_now())
    return result


def search_all(*, start, end) -> list[dict]:
    """Search all configured routes independently, retaining each success or failure."""
    return [query_catalog(provider, collection, start=start, end=end) for provider, collection in PAIRS]


def write_manifest(results: list[dict], destination: Path) -> None:
    """Atomically write schema-1 results and the fixed public experiment context."""
    if not results:
        raise ValueError('A manifest needs catalog results')
    write_json({
        'schema_version': 1, 'aoi': load_example_feature(), 'generated_at': timestamp(utc_now()),
        'query_start': results[0]['query_start'], 'query_end': results[0]['query_end'], 'results': results,
    }, destination)
