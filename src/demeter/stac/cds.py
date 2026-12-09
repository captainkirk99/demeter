"""Copernicus Data Space Ecosystem credentials, IW filtering, and S3 raster access."""

import os
from contextlib import contextmanager

CDSE_S3_ENDPOINT = 'eodata.dataspace.copernicus.eu'
ACCESS_KEY_ENV = 'CDSE_S3_ACCESS_KEY'
SECRET_KEY_ENV = 'CDSE_S3_SECRET_KEY'


def credentials_available() -> bool:
    """Return True when both CDSE S3 credential environment variables are set.

    Catalog search is anonymous and works without credentials; bounded raster
    reads over the eodata S3 endpoint require a free registered account.
    """
    return bool(os.environ.get(ACCESS_KEY_ENV) and os.environ.get(SECRET_KEY_ENV))


def s3_env() -> dict:
    """GDAL config options for the CDSE eodata S3 endpoint (no credentials)."""
    return {
        'AWS_S3_ENDPOINT': CDSE_S3_ENDPOINT,
        'AWS_VIRTUAL_HOSTING': 'FALSE',
        'AWS_HTTPS': 'YES',
        'AWS_NO_SIGN_REQUEST': 'NO',
        'AWS_REGION': 'us-east-1',
    }


@contextmanager
def s3_credentials():
    """Expose the CDSE keys as AWS_* env vars for the duration of a read.

    GDAL derives credentials from process environment variables (rasterio.Env
    refuses AWS credential keys); they are restored afterwards.
    """
    if not credentials_available():
        raise ValueError('CDSE S3 credentials are not configured')
    keys = ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY')
    previous = {key: os.environ.get(key) for key in keys}
    os.environ['AWS_ACCESS_KEY_ID'] = os.environ[ACCESS_KEY_ENV]
    os.environ['AWS_SECRET_ACCESS_KEY'] = os.environ[SECRET_KEY_ENV]
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def is_iw_grd(item) -> bool:
    """Return True for Sentinel-1 IW GRD items using CDSE STAC properties."""
    props = item.properties
    mode = props.get('sar:instrument_mode')
    if mode is not None:
        return mode == 'IW'
    return str(props.get('product:type') or '').startswith('IW_GRD')
