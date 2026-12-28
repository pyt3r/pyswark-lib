from pyswark.core.io import base, http_browser, http_fetch


_VALID_BACKENDS = ( "curl_cffi", "fsspec", "browser" )


class Url( base.AbstractDataHandler ):
    """HTTP(S) reader.

    Defaults to :mod:`curl_cffi` so requests carry a real browser's TLS and
    HTTP/2 fingerprint (see :mod:`pyswark.core.io.http_fetch`). Pass
    ``http_backend='fsspec'`` to fall back to the original fsspec / aiohttp
    path; ``proxy``, ``headers``, ``impersonate``, and ``timeout`` are
    forwarded to curl_cffi.

    For JS-rendered SPAs (FanDuel, DraftKings, ...) pass ``http_backend='browser'``
    to drive a real Chromium via :mod:`pyswark.core.io.http_browser`; that
    backend accepts ``wait_until``, ``wait_selector``, ``wait_for_json_ld``,
    ``scroll_selector`` (with ``scroll_max_rounds``, ``scroll_pause_ms``,
    ``scroll_min_count``), ``click_selectors``, ``headless``, ``proxy``,
    ``storage_state``, and other browser-context kwargs.
    """

    def _readWithContext( self, **kwargs ):
        backend = kwargs.pop( "http_backend", "curl_cffi" )

        if backend == "curl_cffi":
            return http_fetch.fetch( self.uri.fsspec, **kwargs )

        if backend == "browser":
            return http_browser.fetch( self.uri.fsspec, **kwargs )

        if backend != "fsspec":
            raise ValueError(
                f"Unknown http_backend={ backend !r}; expected one of { _VALID_BACKENDS }"
            )

        open_kw, read_kw = http_fetch.splitOpenKwargs( kwargs )
        with self.open( self.MODE_R, **open_kw ) as fp:
            return self._read( fp, **read_kw )

    def _read( self, fp, **kw ):
        return fp.read( **kw )
