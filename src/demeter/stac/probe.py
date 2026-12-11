"""Read only tiny representative raster windows, with no paid-access fallback.

For each configured route, probe the newest item with its required assets and
report whether bounded reflectance/quality or VV/VH reads are possible. Signing,
credentials, retry limits and log redaction stay inside the access operation.
The centered windows prove transport/decoding only: they are not AOI-centered,
quality-screened, calibrated Clay chips. No checkpoint is loaded and no feature
vector is computed here; embedding.chip owns the model-input contract.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import json
import logging
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

import rasterio
from planetary_computer.sas import SASToken
from rasterio.errors import RasterioIOError
from rasterio.windows import Window

from demeter.stac import cds
from demeter.stac.schema import PAIRS, parse_time, scrub, timestamp, unsigned_url, utc_now
from demeter.stac.transport import BoundedIO, ServiceError, validate_asset_url

GDAL_OPTIONS = {
    'AWS_NO_SIGN_REQUEST': 'YES', 'AWS_REQUEST_PAYER': '', 'AWS_REGION': 'us-west-2',
    'GDAL_DISABLE_READDIR_ON_OPEN': 'EMPTY_DIR', 'GDAL_HTTP_TIMEOUT': 10,
    'GDAL_HTTP_CONNECTTIMEOUT': 10, 'GDAL_HTTP_MAX_RETRY': 0,
    'GDAL_HTTP_UNSAFESSL': 'NO', 'CPL_VSIL_CURL_ALLOWED_EXTENSIONS': '.tif,.TIF,.tiff',
    'CPL_CURL_VERBOSE': False, 'CPL_DEBUG': False,
}


def _sign(href: str) -> str:
    """Sign an Azure asset in memory using bounded token transport; never persist it."""
    parts = urlsplit(href)
    account = parts.hostname.split('.')[0]
    container = parts.path.strip('/').split('/')[0]
    io = BoundedIO()
    try:
        body = json.loads(io.request(
            f'https://planetarycomputer.microsoft.com/api/sas/v1/token/{account}/{container}'))
        return SASToken(**body).sign(href).href
    except (ValueError, TypeError, KeyError):
        raise ServiceError('invalid_signing_metadata') from None
    finally:
        io.session.close()


class _RedactLog(logging.Filter):
    """Scrub URLs and exception details out of rasterio log records."""

    def filter(self, record):
        """Replace the message with its scrubbed form and drop exception info."""
        record.msg = scrub(record.getMessage())
        record.args = ()
        record.exc_info = None
        return True


@contextmanager
def _safe_raster_logs():
    """Temporarily redact rasterio diagnostics so signed URLs cannot escape via logs."""
    loggers = [logging.getLogger(name) for name in
               ('rasterio._env', 'rasterio._err', 'rasterio._io', 'rasterio._base', 'rasterio.env', 'rasterio')]
    redactor = _RedactLog()
    for logger in loggers:
        logger.addFilter(redactor)
    try:
        yield
    finally:
        for logger in loggers:
            logger.removeFilter(redactor)


def _read_window(href: str, env: dict | None = None) -> dict:
    """Read a centered band-1 window of at most 32 by 32 pixels.

    ``env`` is merged over GDAL_OPTIONS so credentialed providers can supply
    their own endpoint and keys without changing global state.
    """
    options = {**GDAL_OPTIONS, **(env or {})}
    with _safe_raster_logs(), rasterio.Env(**options), rasterio.open(href) as dataset:
        width, height = min(32, dataset.width), min(32, dataset.height)
        if width < 1 or height < 1 or dataset.count < 1:
            raise ServiceError('empty_raster')
        window = Window((dataset.width - width) // 2, (dataset.height - height) // 2, width, height)
        pixels = dataset.read(1, window=window, masked=True)
        return {
            'shape': list(pixels.shape), 'dtype': str(pixels.dtype),
            'crs': dataset.crs.to_string() if dataset.crs else None,
            'transform': list(dataset.window_transform(window))[:6],
            'nodata': dataset.nodata, 'scale': dataset.scales[0], 'offset': dataset.offsets[0],
            'masked_fraction': float(pixels.mask.sum() / pixels.size),
        }


def _probe_one(provider: str, key: str, asset: dict) -> dict:
    """Return sanitized access/read metadata for one asset using bounded retries.

    Sign PC assets only in memory and scope CDSE credentials to reads. Access
    denial and requester-pays are reported explicitly, never bypassed.
    """
    result = {name: None for name in (
        'shape', 'dtype', 'crs', 'transform', 'nodata', 'scale', 'offset', 'masked_fraction',
        'error_code', 'error_message')}
    result.update(asset_key=key, status='error', media_type=asset.get('type'))
    started = time.monotonic()
    try:
        if provider == 'copernicus-dataspace' and not cds.credentials_available():
            result.update(status='access_blocked', error_code='missing_cdse_credentials',
                          error_message='CDSE S3 credentials are not configured; catalog access stays anonymous')
            return result
        validate_asset_url(provider, asset['href'])
        href = unsigned_url(asset['href'])
        media = (asset.get('type') or '').lower()
        if 'tiff' not in media or not urlsplit(href).path.lower().endswith(('.tif', '.tiff')):
            result.update(status='unsupported', error_code='unsupported_media_type')
            return result
        for attempt in range(3):
            try:
                signed = _sign(href) if provider == 'planetary-computer' else href
                if provider == 'copernicus-dataspace':
                    with cds.s3_credentials():
                        result.update(_read_window(signed, env=cds.s3_env()), status='readable')
                else:
                    result.update(_read_window(signed), status='readable')
                bands = asset.get('raster:bands') or []
                if bands:
                    for source, target in (('scale', 'scale'), ('offset', 'offset'), ('nodata', 'nodata')):
                        if source in bands[0]:
                            result[target] = bands[0][source]
                break
            except ServiceError:
                raise
            except RasterioIOError as exc:
                message = str(exc).lower()
                if 'requester pays' in message or 'requesterpays' in message:
                    result.update(status='access_blocked', error_code='anonymous_requester_pays',
                                  error_message='Requester-pays bucket rejects anonymous access; no paid fallback attempted')
                    break
                if any(code in message for code in ('403', '401', 'accessdenied', 'access denied')):
                    result.update(status='access_blocked', error_code='anonymous_access_denied',
                                  error_message='Anonymous raster access denied; no credential or paid fallback attempted')
                    break
                transient = any(word in message for word in
                                ('timeout', 'timed out', '429', '500', '502', '503', '504', 'connection'))
                if not transient or attempt == 2:
                    result.update(error_code='raster_read_failed', error_message='Raster open/read failed')
                    break
                time.sleep(5)
    except ServiceError as exc:
        result.update(status='access_blocked' if exc.status in (401, 403) else 'error',
                      error_code=exc.code, error_message=str(exc))
    except (ValueError, TypeError, KeyError):
        result.update(error_code='invalid_asset', error_message='Invalid asset metadata')
    finally:
        result['elapsed_seconds'] = round(time.monotonic() - started, 3)
    return scrub(result)


def probe_assets(manifest: dict) -> dict:
    """Probe the newest complete reflectance/quality pair in every configured route.

    A centered window tests access only, not field overlap, usable pixels, QA
    interpretation, reflectance conversion, or model-ready chipping.
    """
    if manifest.get('schema_version') != 1:
        raise ValueError('Unsupported manifest schema')
    results = []
    by_pair = {(r['provider'], r['collection']): r for r in manifest['results']}
    for (provider, collection), config in PAIRS.items():
        items = by_pair.get((provider, collection), {}).get('items', [])
        keys = config['probe']
        candidates = [item for item in items if all(key in item['assets'] for key in keys)]
        output = {'provider': provider, 'collection': collection, 'item_id': None, 'assets': []}
        if not candidates:
            status = 'missing_asset' if items else 'no_items'
            output['assets'] = [{'asset_key': key, 'status': status} for key in keys]
        else:
            def order(item):
                """Rank candidates by acquisition/interval-end time, then item ID."""
                value = item.get('datetime') or item.get('end_datetime')
                return (parse_time(value), item['id'])

            item = max(candidates, key=order)
            output['item_id'] = item['id']
            output['observation'] = {key: item.get(key) for key in
                                     ('datetime', 'start_datetime', 'end_datetime', 'platform')}
            output['assets'] = [_probe_one(provider, key, item['assets'][key]) for key in keys]
        results.append(output)
    return {'schema_version': 1, 'generated_at': timestamp(utc_now()), 'results': results}
