"""
Browser-like HTTP fetch for pyswark.core.io.

Used by :class:`pyswark.core.io.url.Url` so that ``api.read('https://...')`` uses
:mod:`curl_cffi` by default. curl_cffi impersonates a real browser's TLS/JA3 and
HTTP/2 fingerprints, which avoids the most common bot-detection blocks that
plain ``aiohttp`` / ``requests`` trigger (e.g. PerimeterX, Cloudflare on light
settings ). Headers and an upstream ``proxy`` can be supplied to harden further;
the fsspec stack remains available as an explicit fallback via
``http_backend='fsspec'``.
"""

from curl_cffi import requests as _curl_requests


OPEN_KWARGS : frozenset[ str ] = frozenset({ 
    "headers",
    "client_kwargs",
    "auth",
    "cookies",
})

DEFAULT_IMPERSONATE = "chrome"
DEFAULT_TIMEOUT     = 30


def splitOpenKwargs( kwargs: dict ) -> tuple[ dict, dict ]:
    """Split *kwargs* into ``(open_kw, read_kw)``.

    ``open_kw`` carries HTTP transport options (``headers``, ``client_kwargs``,
    ``auth``, ``cookies``) that belong on ``fsspec.open`` in the fallback path.
    ``read_kw`` is whatever the underlying file-like ``.read()`` should receive.
    """
    open_kw : dict = {}
    read_kw : dict = {}
    for k, v in kwargs.items():
        if k in OPEN_KWARGS:
            open_kw[ k ] = v
        else:
            read_kw[ k ] = v
    return open_kw, read_kw


def fetch(
    url             : str,
    *,
    impersonate     : str = DEFAULT_IMPERSONATE,
    proxy           : str | None = None,
    timeout         : float | tuple[ float, float ] = DEFAULT_TIMEOUT,
    headers         : dict | None = None,
    raise_for_status: bool = True,
    **kw,
) -> str:
    """GET *url* via :mod:`curl_cffi` with browser TLS/HTTP2 impersonation.

    Parameters
    ----------
    url
        Absolute http(s) URL.
    impersonate
        curl_cffi browser label. ``'chrome'`` tracks the latest supported Chrome
        fingerprint; pin a specific build (``'chrome131'``, ``'safari17_2_ios'``,
        ...) for reproducibility.
    proxy
        Upstream proxy URL (``http://user:pass@host:port``). When ``None`` the
        request goes direct.
    timeout
        Seconds, or ``(connect, read)`` tuple.
    headers
        Extra request headers merged over curl_cffi's browser defaults.
    raise_for_status
        Raise on non-2xx so 403 surfaces immediately to the caller.
    **kw
        Remaining keyword arguments forwarded to ``curl_cffi.requests.get``
        (e.g. ``cookies``, ``allow_redirects``, ``default_headers``).
    """
    response = _curl_requests.get(
        url,
        impersonate=impersonate,
        proxy=proxy,
        timeout=timeout,
        headers=headers,
        **kw,
    )
    if raise_for_status:
        response.raise_for_status()
    return response.text
