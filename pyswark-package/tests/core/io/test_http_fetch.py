from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pyswark.core.io import api, http_browser, http_fetch, url

from core.io.helpers import make_playwright_stack


def test_split_open_kwargs_separates_transport_from_read_kwargs():
    open_kw, read_kw = http_fetch.splitOpenKwargs(
        {
            "headers": {"User-Agent": "x"},
            "client_kwargs": {"trust_env": True},
            "index_col": 0,
            "compression": "gzip",
        }
    )

    assert open_kw == {
        "headers": {"User-Agent": "x"},
        "client_kwargs": {"trust_env": True},
    }
    assert read_kw == {"index_col": 0, "compression": "gzip"}


def test_split_open_kwargs_empty():
    assert http_fetch.splitOpenKwargs({}) == ({}, {})


def test_fetch_defaults_impersonate_chrome(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return SimpleNamespace(text="<html>ok</html>", raise_for_status=lambda: None)

    monkeypatch.setattr(http_fetch._curl_requests, "get", fake_get)

    out = http_fetch.fetch("https://example.com")

    assert out == "<html>ok</html>"
    assert captured["url"] == "https://example.com"
    assert captured["impersonate"] == "chrome"
    assert captured["proxy"] is None
    assert captured["timeout"] == http_fetch.DEFAULT_TIMEOUT
    assert captured["headers"] is None


def test_fetch_forwards_proxy_and_headers(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(text="ok", raise_for_status=lambda: None)

    monkeypatch.setattr(http_fetch._curl_requests, "get", fake_get)

    http_fetch.fetch(
        "https://example.com",
        proxy="http://user:pw@proxy:8080",
        headers={"Referer": "https://example.com/"},
        impersonate="chrome131",
        timeout=(5, 25),
    )

    assert captured["proxy"] == "http://user:pw@proxy:8080"
    assert captured["headers"] == {"Referer": "https://example.com/"}
    assert captured["impersonate"] == "chrome131"
    assert captured["timeout"] == (5, 25)


def test_fetch_raises_on_non_2xx(monkeypatch):
    def raise_for_status():
        raise RuntimeError("403 Client Error")

    response = SimpleNamespace(text="forbidden", raise_for_status=raise_for_status)
    monkeypatch.setattr(http_fetch._curl_requests, "get", lambda *a, **k: response)

    with pytest.raises(RuntimeError, match="403"):
        http_fetch.fetch("https://example.com")


def test_fetch_raise_for_status_false_returns_body(monkeypatch):
    def raise_for_status():
        raise AssertionError("should not be called")

    response = SimpleNamespace(text="forbidden", raise_for_status=raise_for_status)
    monkeypatch.setattr(http_fetch._curl_requests, "get", lambda *a, **k: response)

    assert http_fetch.fetch("https://example.com", raise_for_status=False) == "forbidden"


def test_https_read_defaults_to_curl_cffi(monkeypatch):
    monkeypatch.setattr(http_fetch, "fetch", lambda url, **kw: "<html/>")

    assert api.read("https://example.com") == "<html/>"


def test_https_read_forwards_proxy_and_headers(monkeypatch):
    captured = {}

    def fake_fetch(url, **kwargs):
        captured.update(kwargs)
        return "ok"

    monkeypatch.setattr(http_fetch, "fetch", fake_fetch)

    api.read("https://example.com", proxy="http://p:1", headers={"X": "y"})

    assert captured["proxy"] == "http://p:1"
    assert captured["headers"] == {"X": "y"}


def test_fsspec_backend_reads_through_handler_open(monkeypatch):
    fake_fp = MagicMock()
    fake_fp.__enter__.return_value.read.return_value = "<legacy/>"
    handler = url.Url("https://example.com")
    monkeypatch.setattr(handler, "open", lambda *a, **k: fake_fp)

    out = handler._readWithContext(http_backend="fsspec", headers={"A": "b"})

    assert out == "<legacy/>"


def test_unknown_http_backend_raises():
    handler = url.Url("https://example.com")

    with pytest.raises(ValueError, match="Unknown http_backend"):
        handler._readWithContext(http_backend="selenium")


def test_browser_backend_routes_to_http_browser(monkeypatch):
    captured = {}

    def fake_fetch(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return "<rendered/>"

    monkeypatch.setattr(http_browser, "fetch", fake_fetch)

    out = api.read(
        "https://example.com",
        http_backend="browser",
        wait_selector="#root",
        proxy="http://p:1",
    )

    assert out == "<rendered/>"
    assert captured["url"] == "https://example.com"
    assert captured["wait_selector"] == "#root"
    assert captured["proxy"] == "http://p:1"
    assert "http_backend" not in captured


def test_click_selectors_attempted_after_goto(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://example.com",
        click_selectors=["#accept", "#dismiss"],
    )

    assert page.click.call_count == 2
    page.click.assert_any_call("#accept", timeout=3000)
    page.click.assert_any_call("#dismiss", timeout=3000)


def test_retries_once_on_wait_selector_timeout(monkeypatch):
    sync_pw, _, browser, _, page = make_playwright_stack("<html>ok</html>")
    page.wait_for_selector.side_effect = [
        TimeoutError("wait_for_selector timed out"),
        None,
    ]
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    out = http_browser.fetch("https://example.com", wait_selector="#root")

    assert out == "<html>ok</html>"
    assert browser.new_context.call_count == 2
    assert page.wait_for_selector.call_count == 2


def test_does_not_retry_on_non_retryable_error(monkeypatch):
    sync_pw, _, browser, _, page = make_playwright_stack()
    page.wait_for_selector.side_effect = ValueError("bad selector")
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    with pytest.raises(ValueError, match="bad selector"):
        http_browser.fetch("https://example.com", wait_selector="#root")

    assert browser.new_context.call_count == 1
