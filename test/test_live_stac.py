"""Manually test catalog/pixel access, not Clay inference or model readiness."""

# Author: Edward Hartnett, Intelligent Data Design, Inc.

from datetime import timedelta
from pathlib import Path

import pytest

from demeter.stac.catalog import search_all, write_manifest
from demeter.stac.cds import credentials_available
from demeter.stac.probe import probe_assets
from demeter.stac.schema import utc_now, write_json

pytestmark = pytest.mark.live


def test_live_catalog_and_asset_routes():
    """Require readable routes or their explicit known no-paid-access limitations."""
    end = utc_now()
    directory = Path('artifacts/stac-spike')
    directory.mkdir(parents=True, exist_ok=True)
    results = search_all(start=end - timedelta(days=60), end=end)
    write_manifest(results, directory / 'manifest.json')
    assert all(r['complete'] and r['items'] for r in results), [
        (r['provider'], r['collection'], r['status']) for r in results]
    access = probe_assets({'schema_version': 1, 'results': results})
    write_json(access, directory / 'access.json')
    for route in access['results']:
        for asset in route['assets']:
            if (route['provider'], route['collection']) == ('earth-search', 'landsat-c2-l2'):
                assert asset['status'] == 'access_blocked', asset
                assert asset['error_code'] == 'anonymous_requester_pays', asset
            elif (route['provider'], route['collection']) == ('copernicus-dataspace', 'sentinel-1-grd'):
                if credentials_available():
                    assert asset['status'] == 'readable', asset
                else:
                    assert asset['status'] == 'access_blocked', asset
                    assert asset['error_code'] == 'missing_cdse_credentials', asset
            else:
                assert asset['status'] == 'readable', asset
    assert any(r['collection'].startswith('sentinel-2') and all(a['status'] == 'readable' for a in r['assets'])
               for r in access['results'])
