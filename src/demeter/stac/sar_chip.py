"""Feasibility check: whether stacchip can produce chips from a Sentinel-1 GRD item.

The decision recorded by this experiment is empirical: "stacchip" only when
``NoDataMaskChipIndexer`` builds an index for a real GRD item and ``Chipper``
reads a bounded chip window back successfully; anything else is evidence for
a separate SAR reader.

This module never loads Clay. A successful raw-amplitude GRD window establishes
a chip access path, not terrain correction, calibration, model compatibility,
or flood detection. The later SAR sprint must define and validate those inputs
before reusing the frozen encoder; the optical embedding path is independent.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import numpy as np
import pystac

from demeter.stac import cds
from demeter.stac.schema import parse_time, scrub

SAR_PROPERTIES = ('sar:instrument_mode', 'sar:polarizations', 'sat:orbit_state',
                  'product:type', 'platform', 'constellation')


def item_from_record(record: dict) -> pystac.Item:
    """Reconstruct a pystac.Item from a normalized manifest item record.

    Asset-level ``proj:*`` fields recorded at search time are restored to
    ``extra_fields`` so stacchip's indexer can find shape/transform/CRS the
    same way it would on the raw catalog item. Missing fields stay missing;
    the indexer is then expected to fail and that failure is the evidence.
    """
    if record.get('collection') != 'sentinel-1-grd':
        raise ValueError('Chip check applies to sentinel-1-grd records only')
    assets = {}
    for key, asset in record.get('assets', {}).items():
        assets[key] = pystac.Asset(
            href=asset['href'], media_type=asset.get('type'), roles=asset.get('roles') or [],
            extra_fields=asset.get('projection') or {})
    dt = parse_time(record['datetime']) if record.get('datetime') else None
    properties = {name: record.get(name) for name in SAR_PROPERTIES if record.get(name) is not None}
    if record.get('instrument_mode'):
        properties['sar:instrument_mode'] = record['instrument_mode']
    if record.get('orbit_state'):
        properties['sat:orbit_state'] = record['orbit_state']
    if record.get('polarizations'):
        properties['sar:polarizations'] = record['polarizations']
    if record.get('product_type'):
        properties['product:type'] = record['product_type']
    if dt is None:
        for source, target in (('start_datetime', 'start_datetime'), ('end_datetime', 'end_datetime')):
            if record.get(source):
                properties[target] = record[source]
    item = pystac.Item(id=record['id'], geometry=record.get('geometry'), bbox=record.get('bbox'),
                       datetime=dt, properties=properties, collection=record['collection'],
                       assets=assets)
    return item


def s1_chip_check(record: dict, *, chip_size: int = 256, max_chips: int = 4) -> dict:
    """Attempt a stacchip index and bounded chip reads for one GRD item record.

    Returns ``{indexer_ok, n_chips, chip_reads_ok, shape, dtype, errors[]}``.
    Requires CDSE credentials for the chip reads; the index itself is metadata
    only. The nodata mask is a placeholder zeros array: real GRD nodata masks
    belong to the v0.7 SAR pipeline, not this feasibility check.
    """
    result = {'item_id': record.get('id'), 'indexer_ok': False, 'n_chips': 0,
              'chip_reads_ok': False, 'shape': None, 'dtype': None, 'errors': []}
    try:
        from stacchip.chipper import Chipper
        from stacchip.indexer import NoDataMaskChipIndexer
    except ModuleNotFoundError as exc:
        result['errors'].append('stacchip_not_installed' if exc.name == 'stacchip'
                                else 'stacchip_dependency_missing')
        return result
    except ImportError:
        result['errors'].append('stacchip_dependency_incompatible')
        return result
    try:
        item = item_from_record(record)
        indexer = NoDataMaskChipIndexer(item, nodata_mask=None, chip_size=chip_size)
        indexer.nodata_mask = np.zeros(indexer.shape, dtype=bool)
        index = indexer.create_index()
        result.update(indexer_ok=True, n_chips=int(index.num_rows))
    except Exception as exc:  # indexer failures are the decision evidence
        result['errors'].append(f'indexer:{type(exc).__name__}')
        return result
    if not cds.credentials_available():
        result['errors'].append('missing_cdse_credentials')
        return result
    try:
        import rasterio
        chipper = Chipper(indexer, assets=['vv'])
        reads = 0
        shape = dtype = None
        with cds.s3_credentials(), rasterio.Env(**cds.s3_env()):
            for offset in range(min(max_chips, len(chipper))):
                _, _, chip = chipper[offset]
                shape, dtype = list(chip.shape), str(chip.dtype)
                reads += 1
        result.update(chip_reads_ok=reads > 0, shape=shape, dtype=dtype)
    except Exception as exc:
        result['errors'].append(f'chipper:{type(exc).__name__}')
    return scrub(result)


def newest_iw_record(manifest: dict, item_id: str | None = None) -> dict:
    """Select the newest IW GRD item record in a manifest, or a named one."""
    records = [item for result in manifest.get('results', [])
               if (result['provider'], result['collection']) == ('copernicus-dataspace', 'sentinel-1-grd')
               for item in result.get('items', [])]
    if item_id:
        records = [item for item in records if item['id'] == item_id]
    if not records:
        raise ValueError('No Sentinel-1 GRD item record in manifest')
    if item_id:
        return records[0]
    return max(records, key=lambda item: (parse_time(item['datetime'] or item['end_datetime']), item['id']))
