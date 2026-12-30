import gzip
import io as stdio
from types import SimpleNamespace

import pandas
import pytest
from curl_cffi import requests
from pyswark.core import io
from pyswark.core.io import transport


def _response(body=b"ok", status_error=None):
    def raise_for_status():
        if status_error:
            raise status_error

    text = body.decode(errors="replace")
    return SimpleNamespace(text=text, content=body, raise_for_status=raise_for_status)


@pytest.fixture
def http(monkeypatch):
    calls = []
    state = {"response": _response()}

    def fake_get(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return state["response"]

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(transport, "_fetchers", dict(transport._fetchers))
    return SimpleNamespace(calls=calls, state=state)


def test_fetch_defaults_impersonate_chrome(http):
    assert io.read("https://example.com") == "ok"
    assert http.calls == [
        {
            "url": "https://example.com",
            "impersonate": "chrome",
            "proxy": None,
            "timeout": 30,
            "headers": None,
        }
    ]


def test_transport_options_reach_the_fetcher(http):
    options = {"proxy": "http://p:1", "headers": {"X": "y"}, "timeout": (5, 25)}

    io.read("https://example.com", transport=options)

    assert options.items() <= http.calls[0].items()


def test_transport_options_outside_transport_raise(http):
    with pytest.raises(TypeError):
        io.read("https://example.com", proxy="http://p:1")


def test_fetch_raises_on_error_status(http):
    http.state["response"] = _response(status_error=RuntimeError("403"))

    with pytest.raises(RuntimeError, match="403"):
        io.read("https://example.com")


def test_raise_for_status_false_returns_body(http):
    http.state["response"] = _response(b"forbidden", RuntimeError("403"))

    body = io.read("https://example.com", transport={"raise_for_status": False})

    assert body == "forbidden"


def test_http_json_is_parsed(http):
    http.state["response"] = _response(b'{"a": 1}')

    assert io.read("https://example.com/data.json") == {"a": 1}


def test_format_options_and_transport_options_stay_separate(http):
    http.state["response"] = _response(b",a\n0,1\n1,2\n")

    frame = io.read("https://example.com/d.csv", transport={"timeout": 5}, nrows=1)

    assert frame["a"].tolist() == [1]
    assert http.calls[0]["timeout"] == 5


def test_explicit_format_applies_to_http(http):
    http.state["response"] = _response(b"[1]")

    assert io.read("https://example.com/api", format="json") == [1]


def test_http_binary_and_compressed_formats(http):
    frame = pandas.DataFrame({"a": [1, 2]})
    buffer = stdio.BytesIO()
    frame.to_parquet(buffer)
    http.state["response"] = _response(buffer.getvalue())
    pandas.testing.assert_frame_equal(io.read("https://example.com/d.parquet"), frame)

    http.state["response"] = _response(gzip.compress(frame.to_csv().encode()))
    pandas.testing.assert_frame_equal(io.read("https://example.com/d.csv.gz"), frame)


def test_registered_fetcher_is_selected_by_name(http):
    io.register_fetcher("fake", lambda url, tag: f"{url} {tag}".encode())

    assert io.read("https://x.io", transport={"fetcher": "fake", "tag": "t"}) == "https://x.io t"


def test_fsspec_fetcher_reads_through_fsspec(monkeypatch):
    monkeypatch.setattr(transport._fsspec, "open", lambda url, mode, **kw: stdio.BytesIO(b"old"))

    assert io.read("https://example.com", transport={"fetcher": "fsspec"}) == "old"


def test_unknown_fetcher_raises():
    with pytest.raises(ValueError, match="unknown fetcher 'selenium'"):
        io.read("https://example.com", transport={"fetcher": "selenium"})
