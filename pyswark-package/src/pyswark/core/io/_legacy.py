"""Translate options saved before transport and format options were split."""

from collections.abc import Mapping
from typing import Any

from pyswark.core import io
from pyswark.core.io.transport import HTTP_SCHEMES
from pyswark.core.models.uri import Uri

_HTTP_OPTIONS = frozenset({
    "http_backend", "fetcher", "impersonate", "proxy", "timeout", "headers",
    "raise_for_status", "auth", "cookies", "client_kwargs", "allow_redirects",
    "verify", "params",
})


def read(uri, datahandler: str | None = None, options: Mapping[str, Any] | None = None):
    options = dict(options or {})
    datahandler = (datahandler or "").lower() or None
    if datahandler == "string":
        return io.parse(uri)

    transport = dict(options.pop("transport", None) or {})
    if datahandler == "python":
        text = str(uri)
        uri = text if text.startswith("python:") else f"python://{text}"
        datahandler = None

    scheme = Uri.parse(uri).scheme
    if scheme == "python":
        transport.update({k: v for k, v in options.items() if k in ("reload", "reloadmodule")})
        options = {}
    elif scheme in HTTP_SCHEMES:
        if "http_backend" in options:
            backend = options.pop("http_backend")
            if backend == "browser":
                from pyswark.util import http_browser  # noqa: F401  (registers itself)
            transport["fetcher"] = backend
        # The old URL reader passed every option to the HTTP client.
        whole = datahandler == "url" or transport.get("fetcher") == "browser"
        for key in [k for k in options if whole or k in _HTTP_OPTIONS]:
            transport[key] = options.pop(key)
    return io.read(uri, format=datahandler, transport=transport, **options)


def write(data, uri, datahandler: str | None = None, options: Mapping[str, Any] | None = None):
    return io.write(data, uri, format=datahandler or None, **(options or {}))
