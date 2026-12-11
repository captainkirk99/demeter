"""Anonymous HTTPS JSON transport with bounded retries and host validation.

STAC discovery and signing requests use allowlisted services, explicit limits,
TLS verification and sanitized errors. Raster asset host checks are reused by
the probe and optical chip reader so external metadata cannot choose arbitrary
local or authenticated destinations. No Clay model is loaded here: transport
supports reproducible input acquisition before inference and must not silently
replace unavailable imagery or enable paid fallback.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""

import email.utils
import time
from urllib.parse import urlsplit

import requests
from pystac import Link
from pystac_client.stac_api_io import StacApiIO

from demeter.stac.schema import ROOTS, utc_now

CATALOG_HOSTS = {urlsplit(url).hostname for url in ROOTS.values()}
TRANSIENT = {429, 500, 502, 503, 504}


class ServiceError(RuntimeError):
    """A safe diagnostic that contains neither remote response bodies nor URLs."""

    def __init__(self, code: str, *, status: int | None = None, transient: bool = False):
        """Record a safe error code and optional HTTP/retry metadata, not a response."""
        self.code = code
        self.status = status
        self.transient = transient
        super().__init__(code if status is None else f'{code} (HTTP {status})')


def validate_service_url(url: str) -> None:
    """Reject local, authenticated, and unrelated service links before following them."""
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in CATALOG_HOSTS
            or parts.username or parts.password or parts.port not in (None, 443)):
        raise ServiceError('untrusted_service_url')


def validate_asset_url(provider: str, url: str) -> None:
    """Restrict remote raster access to known public storage namespaces."""
    parts = urlsplit(url)
    host = parts.hostname or ''
    if parts.username or parts.password or parts.port not in (None, 443):
        raise ServiceError('untrusted_asset_url')
    if provider == 'planetary-computer':
        valid = parts.scheme == 'https' and host.endswith('.blob.core.windows.net')
    elif provider == 'copernicus-dataspace':
        valid = parts.scheme == 's3' and host == 'eodata'
    elif provider == 'earth-search':
        valid = ((parts.scheme == 's3' and host == 'usgs-landsat') or
                 (parts.scheme == 'https' and host in {
                     'sentinel-cogs.s3.us-west-2.amazonaws.com',
                     'e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com',
                     'usgs-landsat.s3.us-west-2.amazonaws.com',
                 }))
    else:
        valid = False
    if not valid:
        raise ServiceError('untrusted_asset_url')


def _retry_delay(value: str | None) -> float:
    """Parse Retry-After seconds/date, enforcing a 5 s floor and deferring over 60 s."""
    if not value:
        return 5
    try:
        delay = max(0, float(value))
    except ValueError:
        try:
            delay = max(0, (email.utils.parsedate_to_datetime(value) - utc_now()).total_seconds())
        except (ValueError, TypeError):
            delay = 5
    if delay > 60:
        raise ServiceError('rate_limit_deferred', status=429)
    return max(5, delay)


class BoundedIO(StacApiIO):
    """Use one anonymous session and three attempts per STAC or signing request."""

    def __init__(self):
        """Create a 10 s bounded session without environment credentials/proxies."""
        super().__init__(timeout=(10, 10), max_retries=None)
        self.session.trust_env = False

    def read_text(self, source, *args, **kwargs) -> str:
        """Follow only trusted HTTPS links, never a local file named by metadata."""
        validate_service_url(source.get_href() if isinstance(source, Link) else str(source))
        return super().read_text(source, *args, **kwargs)

    def request(self, href, method=None, headers=None, parameters=None) -> str:
        """Read JSON over GET/POST with bounded redirects, size, and retries."""
        validate_service_url(href)
        method = method or 'GET'
        if method not in ('GET', 'POST'):
            raise ServiceError('unsupported_http_method')
        for attempt in range(3):
            try:
                with self.session.request(
                    method, href, params=parameters if method == 'GET' else None,
                    json=parameters if method == 'POST' else None,
                    headers={'Accept': 'application/json'}, timeout=(10, 10),
                    allow_redirects=False, stream=True,
                ) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        raise ServiceError('unexpected_service_redirect', status=response.status_code)
                    if response.status_code != 200:
                        error = ServiceError('http_error', status=response.status_code,
                                             transient=response.status_code in TRANSIENT)
                        delay = _retry_delay(response.headers.get('Retry-After')) if error.transient else 0
                        if not error.transient or attempt == 2:
                            raise error
                    else:
                        chunks = []
                        size = 0
                        for chunk in response.iter_content(chunk_size=65536):
                            size += len(chunk)
                            if size > 32_000_000:
                                raise ServiceError('response_too_large')
                            chunks.append(chunk)
                        return b''.join(chunks).decode('utf-8')
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise ServiceError('network_error', transient=True) from None
                delay = 5
            except requests.RequestException:
                raise ServiceError('request_error') from None
            time.sleep(delay)
        raise ServiceError('attempts_exhausted')
