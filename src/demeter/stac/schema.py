"""Shared schema-1 records, fixed experiment configuration, and safe serialization.

Provider routes and band names describe catalog/probe assets, not Clay's full
ten-band tensor contract. Public AOI loaders also locate the demonstration
context chip; UTC helpers and unsigned JSON serialization preserve acquisition
identity without credentials. This module neither initializes Clay nor interprets
embeddings. Its schemas keep discovery/provenance distinct from the separately
versioned model input and the later observation-store/change-detection layers.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import json
import math
import os
import re
import tempfile
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urlsplit, urlunsplit

ROOTS = {
    'planetary-computer': 'https://planetarycomputer.microsoft.com/api/stac/v1',
    'earth-search': 'https://earth-search.aws.element84.com/v1',
    'copernicus-dataspace': 'https://stac.dataspace.copernicus.eu/v1',
}
OPTICAL = ('blue', 'green', 'red', 'nir', 'swir16', 'swir22')
PAIRS = {
    ('planetary-computer', 'sentinel-2-l2a'): {
        'bands': dict(zip(OPTICAL, ('B02', 'B03', 'B04', 'B08', 'B11', 'B12'))),
        'quality': ['SCL'], 'probe': ['B04', 'SCL'],
    },
    ('earth-search', 'sentinel-2-c1-l2a'): {
        'bands': dict(zip(OPTICAL, OPTICAL)), 'quality': ['scl'], 'probe': ['red', 'scl'],
    },
    **{(p, 'landsat-c2-l2'): {
        'bands': dict(zip(OPTICAL, ('blue', 'green', 'red', 'nir08', 'swir16', 'swir22'))),
        'quality': ['qa_pixel', 'qa_radsat'], 'probe': ['red', 'qa_pixel'],
    } for p in ('planetary-computer', 'earth-search')},
    ('copernicus-dataspace', 'sentinel-1-grd'): {
        'bands': {'vv': 'vv', 'vh': 'vh'}, 'quality': [], 'probe': ['vv', 'vh'],
        'instrument_mode': 'IW',
    },
    ('planetary-computer', 'modis-09A1-061'): {
        'bands': {f'band{i}': f'sur_refl_b0{i}' for i in range(1, 8)},
        'quality': ['sur_refl_qc_500m', 'sur_refl_state_500m', 'sur_refl_day_of_year'],
        'probe': ['sur_refl_b01', 'sur_refl_state_500m'],
    },
    ('planetary-computer', 'modis-43A4-061'): {
        'bands': {f'band{i}': f'Nadir_Reflectance_Band{i}' for i in range(1, 8)},
        'quality': [f'BRDF_Albedo_Band_Mandatory_Quality_Band{i}' for i in range(1, 8)],
        'probe': ['Nadir_Reflectance_Band1', 'BRDF_Albedo_Band_Mandatory_Quality_Band1'],
    },
}


class AssetRecord(TypedDict):
    """Normalized per-asset metadata persisted in a manifest item."""

    key: str
    href: str
    type: str | None
    roles: list[str]
    projection: dict


class ItemRecord(TypedDict):
    """Normalized STAC item: unsigned metadata only, never signed URLs."""

    provider: str
    collection: str
    id: str
    platform: str | None
    datetime: str | None
    start_datetime: str | None
    end_datetime: str | None
    created: str | None
    updated: str | None
    observed_at: str
    bbox: list | None
    geometry: dict | None
    license: str | None
    published: str | None
    instrument_mode: str | None
    orbit_state: str | None
    polarizations: list | None
    product_type: str | None
    assets: dict[str, AssetRecord]
    missing_assets: list[str]


class CatalogResult(TypedDict):
    """Result of one provider/collection search: items plus status and errors."""

    provider: str
    collection: str
    status: str
    complete: bool
    items: list[ItemRecord]
    error_code: str | None
    error_message: str | None
    query_start: str
    query_end: str
    started_at: str
    completed_at: str
    collection_metadata: dict


def utc_now() -> datetime:
    """Return an aware UTC wall-clock timestamp."""
    return datetime.now(UTC)


def parse_time(value: str) -> datetime:
    """Parse an ISO8601 timestamp with a required timezone and normalize to UTC."""
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError('Timestamp must include a timezone')
    return result.astimezone(UTC)


def timestamp(value: datetime) -> str:
    """Serialize an aware timestamp as UTC RFC3339."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Timestamp must include a timezone')
    return value.astimezone(UTC).isoformat().replace('+00:00', 'Z')


def unsigned_url(value: str) -> str:
    """Remove URL user info, query credentials, and fragments before persistence."""
    parts = urlsplit(value)
    if parts.scheme not in ('https', 's3') or not parts.hostname:
        raise ValueError('Only HTTPS and S3 URLs are allowed')
    return urlunsplit((parts.scheme, parts.hostname, parts.path, '', ''))


def scrub(value: Any) -> Any:
    """Recursively remove URL query strings and nonfinite values from output."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        return re.sub(r'(?:https|s3)://[^\s\"<>]+', lambda m: unsigned_url(m[0]), value)
    return value


def load_example_feature() -> dict:
    """Load the packaged synthetic, public example AOI Feature."""
    feature = json.loads(files('demeter.stac').joinpath('data/central-valley-example.geojson').read_text())
    geometry = feature['geometry']
    ring = geometry['coordinates'][0]
    if feature['type'] != 'Feature' or geometry['type'] != 'Polygon' or len(ring) < 4 or ring[0] != ring[-1]:
        raise ValueError('Invalid packaged example AOI')
    if any(not (-180 <= x <= 180 and -90 <= y <= 90) for x, y in ring):
        raise ValueError('Example AOI is outside geographic bounds')
    return feature


def load_example_center() -> tuple[float, float]:
    """Return the longitude/latitude area centroid of the public example polygon.

    This planar geographic centroid selects one demonstration chip, not a
    geodesic regional aggregate or a promise of complete imagery coverage.
    """
    ring = load_example_aoi()['coordinates'][0]
    edges = [(x1, y1, x2, y2, x1 * y2 - x2 * y1)
             for (x1, y1), (x2, y2) in zip(ring, ring[1:])]
    area = sum(edge[4] for edge in edges)
    if abs(area) < 1e-12:
        raise ValueError('Example AOI has zero area')
    return tuple(sum((edge[i] + edge[i + 2]) * edge[4] for edge in edges) / (3 * area)
                 for i in (0, 1))


def load_example_aoi() -> dict:
    """Return the fixed public polygon geometry for STAC intersects queries."""
    return load_example_feature()['geometry']


def write_json(value: Any, destination: Path) -> None:
    """Atomically write sanitized strict JSON; the parent directory must exist."""
    payload = json.dumps(scrub(value), indent=2, allow_nan=False) + '\n'
    fd, name = tempfile.mkstemp(prefix=destination.name + '.', suffix='.tmp', dir=destination.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)


def read_manifest(path: Path) -> dict:
    """Read schema 1 and enforce the fixed public AOI and each configured route."""
    if path.stat().st_size > 100_000_000:
        raise ValueError('Manifest exceeds the experiment size limit')
    manifest = json.loads(path.read_text())
    if manifest.get('schema_version') != 1 or manifest.get('aoi') != load_example_feature():
        raise ValueError('Unsupported manifest schema or AOI')
    routes = [(r['provider'], r['collection']) for r in manifest['results']]
    if len(routes) != len(PAIRS) or set(routes) != set(PAIRS):
        raise ValueError('Manifest must contain each configured route exactly once')
    for result in manifest['results']:
        for item in result['items']:
            if (item['provider'], item['collection']) != (result['provider'], result['collection']):
                raise ValueError('Item route does not match its catalog result')
    return manifest
