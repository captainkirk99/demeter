"""Bounded, public-AOI Sentinel-2 Collection 1 chipping and Clay normalization.

Clay requires physically interpretable spectral channels, not arbitrary image
colors. This module searches Earth Search, selects a usable observation, reads
a 256x256 context chip at the public AOI centroid, aligns ten bands to a 10 m
grid, applies asset scale/offset, and screens nodata and SCL classes. Values
are converted to the pinned Clay training-unit interpretation and standardized;
invalid pixels are mean-filled only after the joint quality gate passes.

The returned pixels, mask, and unsigned provenance feed model.build_datacube.
This module never initializes Clay or computes embeddings, spectral indices,
field-only aggregates, or change scores. Radiometry compatibility with training
remains an empirical acceptance gate; correct tensor shape alone is not proof.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import math
import time
from datetime import datetime
from urllib.parse import urlsplit

from demeter.embedding import CONDITIONING, PREPROCESSING_VERSION, sensor_metadata
from demeter.stac.schema import ROOTS, load_example_aoi, load_example_center, load_example_feature, parse_time, timestamp
from demeter.stac.transport import BoundedIO, ServiceError, validate_asset_url

COLLECTION = 'sentinel-2-c1-l2a'
BANDS = tuple(sensor_metadata()['band_order'])
MAX_ITEMS = 5000
MAX_CANDIDATES = 20


def _query_items(*, start, end):
    """Return raw Earth Search items in UTC bounds, failing on the pagination cap."""
    from pystac_client import Client

    io = BoundedIO()
    try:
        client = Client.open(ROOTS['earth-search'], stac_io=io)
        search = client.search(collections=[COLLECTION], intersects=load_example_aoi(),
                               datetime=f'{timestamp(start)}/{timestamp(end)}', limit=100)
        items = []
        for item in search.items():
            items.append(item.to_dict())
            if len(items) >= MAX_ITEMS:
                raise ServiceError('item_cap')
        return items
    finally:
        io.session.close()


def select_scene(*, start: datetime, end: datetime, item_id: str | None = None) -> dict:
    """Search all pages, then return the newest usable chip and rejection evidence.

    Only the packaged public AOI and Earth Search v1 Collection 1 are supported.
    At most 20 candidates are read. Incomplete catalog traversal is never accepted.
    """
    timestamp(start)
    timestamp(end)
    if start >= end:
        raise ValueError('Query start must precede end')
    items = _query_items(start=start, end=end)
    items = [item for item in items if item_id is None or item['id'] == item_id]
    items.sort(key=lambda item: (parse_time(item['properties']['datetime']), item['id']), reverse=True)
    rejections = []
    seen = set()
    for item in items:
        if item['id'] in seen:
            continue
        seen.add(item['id'])
        try:
            result = read_chip(item)
            result['provenance']['rejections'] = rejections
            return result
        except ServiceError as exc:
            rejections.append({'item_id': item['id'], 'reason': exc.code})
        if len(rejections) >= MAX_CANDIDATES or item_id is not None:
            break
    error = ServiceError('no_usable_scene')
    error.rejections = rejections
    raise error


def _open_raster(href):
    """Open a previously validated raster asset inside the caller's GDAL context."""
    import rasterio

    return rasterio.open(href)


def _asset(item, key):
    """Return a trusted HTTPS TIFF href and required finite asset radiometry.

    Reflectance bands require positive scale plus offset/nodata; SCL requires
    nodata only. Reject missing metadata instead of inventing sensor values.
    """
    try:
        asset = item['assets'][key]
        href = asset['href']
        validate_asset_url('earth-search', href)
        if (urlsplit(href).scheme != 'https' or urlsplit(href).query
                or 'tiff' not in asset.get('type', '').lower()):
            raise ServiceError('unsupported_asset')
        band = asset['raster:bands'][0]
        names = ('nodata',) if key == 'scl' else ('scale', 'offset', 'nodata')
        if any(not isinstance(band.get(name), (int, float))
               or not math.isfinite(band[name]) for name in names):
            raise ServiceError('missing_radiometry')
        if key != 'scl' and band['scale'] <= 0:
            raise ServiceError('invalid_scale')
        return href, {name: band[name] for name in names}
    except (KeyError, IndexError, TypeError):
        raise ServiceError('missing_radiometry') from None


def _validate_grid(dataset, resolution):
    """Require a projected metre-based, single-band, north-up grid at the resolution."""
    import numpy as np

    t = dataset.transform
    if (dataset.crs is None or not dataset.crs.is_projected
            or dataset.crs.linear_units != 'metre' or dataset.count != 1
            or not np.allclose([t.a, t.b, t.d, t.e], [resolution, 0, 0, -resolution])):
        raise ServiceError('unsupported_grid')


def _read_aligned(href, radiometry, *, transform, crs, quality=False):
    """Read a bounded source window onto the 256x256 target grid plus validity.

    Mask nodata before interpolation; reflectance becomes 10000xreflectance
    with bilinear resampling. SCL stays categorical with nearest resampling.
    Reject incompatible CRS, edge coverage and unexpectedly large windows.
    """
    import numpy as np
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    from rasterio.windows import Window, bounds, from_bounds

    with _open_raster(href) as dataset:
        _validate_grid(dataset, 20 if quality else abs(dataset.transform.a))
        if dataset.crs != crs or abs(dataset.transform.a) not in (10, 20):
            raise ServiceError('incompatible_grid')
        window = from_bounds(*bounds(Window(0, 0, 256, 256), transform), dataset.transform)
        left, top = math.floor(window.col_off) - 1, math.floor(window.row_off) - 1
        right, bottom = math.ceil(window.col_off + window.width) + 1, math.ceil(window.row_off + window.height) + 1
        if left < 0 or top < 0 or right > dataset.width or bottom > dataset.height:
            raise ServiceError('chip_outside_raster')
        window = Window(left, top, right - left, bottom - top)
        if window.width > 260 or window.height > 260:
            raise ServiceError('source_window_too_large')
        raw = dataset.read(1, window=window, masked=True)
        valid = ~np.ma.getmaskarray(raw) & (raw.data != radiometry['nodata']) & np.isfinite(raw.data)
        values = raw.data.astype('float32')
        if not quality:
            values = (values * radiometry['scale'] + radiometry['offset']) * 10000
        values[~valid] = np.nan
        destination = np.full((256, 256), np.nan, dtype='float32')
        source_transform = dataset.window_transform(window)
        kwargs = dict(src_transform=source_transform, src_crs=crs, dst_transform=transform,
                      dst_crs=crs, num_threads=1)
        reproject(values, destination, src_nodata=np.nan, dst_nodata=np.nan,
                  resampling=Resampling.nearest if quality else Resampling.bilinear, **kwargs)
        valid_target = np.zeros((256, 256), dtype='uint8')
        reproject(valid.astype('uint8'), valid_target, resampling=Resampling.nearest, **kwargs)
        return destination, valid_target.astype(bool) & np.isfinite(destination)


def _read_chip(item):
    """Prepare one ten-band Clay chip, joint quality mask and unsigned provenance.

    Center and snap the public AOI to B02, align SCL and spectral bands,
    standardize against pinned metadata, and require 95% joint validity.
    Return pixels [10,256,256] with invalid normalized locations set to zero;
    no encoder is loaded and no pixels are written to disk.
    """
    import numpy as np
    from rasterio.warp import transform as project
    from rasterio.windows import Window

    if item.get('collection') != COLLECTION:
        raise ServiceError('unsupported_collection')
    try:
        acquired = timestamp(parse_time(item['properties']['datetime']))
        assets = {key: _asset(item, key) for key in (*BANDS, 'scl')}
        with _open_raster(assets['blue'][0]) as blue:
            _validate_grid(blue, 10)
            crs = blue.crs
            lon, lat = load_example_center()
            xs, ys = project('EPSG:4326', crs, [lon], [lat])
            row, col = blue.index(xs[0], ys[0])
            target = blue.window_transform(Window(col - 128, row - 128, 256, 256))
        scl, valid = _read_aligned(*assets['scl'], transform=target, crs=crs, quality=True)
        valid &= np.isin(scl, [4, 5, 6])
        pixels, nodata = [], {}
        metadata = sensor_metadata()['bands']
        for key in BANDS:
            values, band_valid = _read_aligned(*assets[key], transform=target, crs=crs)
            nodata[key] = float(1 - band_valid.mean())
            valid &= band_valid
            pixels.append((values - metadata['mean'][key]) / metadata['std'][key])
        fraction = float(valid.mean())
        if fraction < 0.95:
            raise ServiceError('insufficient_valid_pixels')
        pixels = np.stack(pixels).astype('float32')
        pixels[:, ~valid] = 0
        if not np.isfinite(pixels).all():
            raise ServiceError('nonfinite_chip')
        center_x, center_y = target * (128, 128)
        longitudes, latitudes = project(crs, 'EPSG:4326', [center_x], [center_y])
        classes, counts = np.unique(scl[np.isfinite(scl)], return_counts=True)
        provenance = {
            'provider': 'earth-search', 'collection': COLLECTION, 'item_id': item['id'],
            'platform': item['properties'].get('platform'), 'acquisition_time': acquired,
            'processing_baseline': item['properties'].get('s2:processing_baseline'),
            'aoi': load_example_feature()['id'], 'center': [longitudes[0], latitudes[0]],
            'crs': crs.to_string(), 'transform': list(target)[:6], 'shape': [10, 256, 256],
            'gsd': 10, 'band_order': list(BANDS),
            'radiometry': {key: assets[key][1] for key in (*BANDS, 'scl')},
            'scl_counts': {str(int(k)): int(v) for k, v in zip(classes, counts)},
            'band_nodata_fraction': nodata, 'valid_fraction': fraction,
            'invalid_fraction': 1 - fraction, 'preprocessing_version': PREPROCESSING_VERSION,
            'conditioning': CONDITIONING,
        }
        return {'pixels': pixels, 'valid_mask': valid, 'provenance': provenance}
    except (KeyError, TypeError, ValueError, IndexError):
        raise ServiceError('invalid_scene_metadata') from None


def read_chip(item: dict) -> dict:
    """Read bounded source windows into a quality-gated normalized ten-band chip.

    Raw nodata is removed before radiometry/interpolation. SCL 4/5/6 and finite
    values in every band must cover at least 95% of the whole context chip.
    Invalid pixels are zero-filled only after upstream standardization.
    """
    import rasterio
    from rasterio.errors import RasterioIOError
    from demeter.stac.probe import GDAL_OPTIONS, _safe_raster_logs

    for attempt in range(3):
        try:
            with _safe_raster_logs(), rasterio.Env(**GDAL_OPTIONS):
                return _read_chip(item)
        except RasterioIOError as exc:
            text = str(exc).lower()
            transient = any(code in text for code in ('timeout', 'timed out', '429', '500', '502', '503', '504', 'connection'))
            if not transient or attempt == 2:
                raise ServiceError('raster_read_failed') from None
            time.sleep(5)
    raise ServiceError('raster_read_failed')
