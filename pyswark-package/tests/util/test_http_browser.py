import pytest
from pyswark.core import io
from pyswark.util import http_browser

from util.browser_helpers import make_playwright_stack


@pytest.mark.parametrize(
    "headless, expected",
    [(True, True), (False, False)],
    ids=["explicit-true", "explicit-false"],
)
def test_resolve_headless_honors_explicit_flag(headless, expected):
    assert http_browser._resolveHeadless(headless) is expected


def test_resolve_headless_auto_without_display(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)

    assert http_browser._resolveHeadless(None) is True


def test_resolve_headless_auto_with_display(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":99")

    assert http_browser._resolveHeadless(None) is False


@pytest.mark.parametrize(
    "state, expected",
    [
        (None, None),
        ({"cookies": []}, {"cookies": []}),
        ("file:///tmp/state.json", "/tmp/state.json"),
        ("/tmp/state.json", "/tmp/state.json"),
    ],
    ids=["none", "dict", "file-uri", "plain-path"],
)
def test_coerce_storage_state(state, expected):
    result = http_browser._coerceStorageState(state)

    if isinstance(expected, dict):
        assert result is state
    else:
        assert result == expected


def test_fetch_defaults_launch_chromium_with_blink_arg(monkeypatch):
    sync_pw, chromium, *_ = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    out = http_browser.fetch("https://example.com", headless=True)

    launch_kwargs = chromium.launch.call_args.kwargs
    assert out == "<rendered/>"
    assert launch_kwargs["headless"] is True
    assert "--disable-blink-features=AutomationControlled" in launch_kwargs["args"]
    assert "--disable-setuid-sandbox" in launch_kwargs["args"]
    assert "--disable-gpu" in launch_kwargs["args"]
    assert "--disable-software-rasterizer" in launch_kwargs["args"]
    assert launch_kwargs["proxy"] is None


def test_fetch_passes_proxy_to_launch(monkeypatch):
    sync_pw, chromium, *_ = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch("https://x", headless=True, proxy="http://p:1")

    assert chromium.launch.call_args.kwargs["proxy"] == {"server": "http://p:1"}


def test_fetch_appends_extra_launch_args(monkeypatch):
    sync_pw, chromium, *_ = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch("https://x", headless=True, extra_launch_args=["--foo"])

    assert "--foo" in chromium.launch.call_args.kwargs["args"]


def test_fetch_applies_context_overrides(monkeypatch):
    sync_pw, _, browser, _, _ = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://x",
        headless=True,
        headers={"X": "y"},
        user_agent="ua",
        viewport={"width": 800, "height": 600},
        timezone_id="UTC",
    )

    ctx_kwargs = browser.new_context.call_args.kwargs
    assert ctx_kwargs["extra_http_headers"] == {"X": "y"}
    assert ctx_kwargs["user_agent"] == "ua"
    assert ctx_kwargs["viewport"] == {"width": 800, "height": 600}
    assert ctx_kwargs["timezone_id"] == "UTC"


def test_fetch_waits_for_selector(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch("https://x", headless=True, wait_selector="#root")

    page.wait_for_selector.assert_called_once()
    assert page.wait_for_selector.call_args.args == ("#root",)
    assert page.wait_for_selector.call_args.kwargs["state"] == "attached"


def test_fetch_waits_for_json_ld(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch("https://x", headless=True, wait_for_json_ld="SportsEvent")

    page.wait_for_function.assert_called_once()
    assert "SportsEvent" in page.wait_for_function.call_args.kwargs["arg"]


def test_missing_patchright_raises_import_error(monkeypatch):
    def boom():
        raise ImportError(http_browser._INSTALL_HINT)

    monkeypatch.setattr(http_browser, "_import_patchright", boom)

    with pytest.raises(ImportError, match="patchright"):
        http_browser.fetch("https://x", headless=True)


def test_scroll_selector_loops_until_stable(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.side_effect = [2, 4, 6, 6, 6]
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=10,
    )

    page.locator.assert_any_call("div.EventCard")
    assert page.locator.return_value.count.call_count == 5
    assert page.locator.return_value.last.scroll_into_view_if_needed.call_count >= 2


def test_scroll_selector_respects_max_rounds(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.side_effect = list(range(1, 100))
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=3,
    )

    assert page.locator.return_value.count.call_count == 3


def test_scroll_min_count_warns_below_threshold(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.side_effect = [2, 2, 2]
    warnings = []
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)
    monkeypatch.setattr(http_browser.logger, "warning", lambda msg: warnings.append(msg))

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=3,
        scroll_min_count=6,
    )

    assert warnings
    assert "below min" in warnings[0]


def test_scroll_keeps_going_when_stable_below_min_count(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.side_effect = [5, 5, 5, 6, 6, 6]
    warnings = []
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)
    monkeypatch.setattr(http_browser.logger, "warning", lambda msg: warnings.append(msg))

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=10,
        scroll_min_count=6,
    )

    assert page.locator.return_value.count.call_count == 6
    assert warnings == []


def test_scroll_stuck_below_min_count_exhausts_max_rounds_and_warns(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.return_value = 5
    warnings = []
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)
    monkeypatch.setattr(http_browser.logger, "warning", lambda msg: warnings.append(msg))

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=4,
        scroll_min_count=6,
    )

    assert page.locator.return_value.count.call_count == 4
    assert warnings
    assert "below min" in warnings[0]


def test_scroll_alternates_window_fallback_when_below_min(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.locator.return_value.count.return_value = 5
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://x",
        headless=True,
        scroll_selector="div.EventCard",
        scroll_pause_ms=1,
        scroll_max_rounds=4,
        scroll_min_count=6,
    )

    scroll_by_calls = [c for c in page.evaluate.call_args_list if "scrollBy" in c.args[0]]
    assert len(scroll_by_calls) >= 2


def test_scroll_disabled_when_selector_none(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch("https://x", headless=True)

    page.locator.assert_not_called()


def test_browser_closed_on_navigation_error(monkeypatch):
    sync_pw, _, browser, context, page = make_playwright_stack()
    page.goto.side_effect = RuntimeError("boom")
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    with pytest.raises(RuntimeError, match="boom"):
        http_browser.fetch("https://x", headless=True)

    context.close.assert_called_once()
    browser.close.assert_called_once()


def test_block_resource_types_registers_route(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    http_browser.fetch(
        "https://x",
        headless=True,
        block_resource_types=["image", "font"],
    )

    page.route.assert_called_once()
    assert page.route.call_args.args[0] == "**/*"


def test_goto_retries_once_on_page_crashed(monkeypatch):
    sync_pw, _, _, context, page = make_playwright_stack()
    retry_page = make_playwright_stack("<retry/>")[4]
    context.new_page.side_effect = [page, retry_page]
    page.goto.side_effect = [RuntimeError("Page.goto: Page crashed"), None]
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    out = http_browser.fetch("https://x", headless=True)

    assert out == "<retry/>"
    assert page.goto.call_count == 1
    retry_page.goto.assert_called_once()
    page.close.assert_called_once()


def test_goto_does_not_retry_on_non_crash_errors(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.goto.side_effect = RuntimeError("timeout exceeded")
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    with pytest.raises(RuntimeError, match="timeout exceeded"):
        http_browser.fetch("https://x", headless=True)

    assert page.goto.call_count == 1
    page.close.assert_not_called()


def test_click_selector_miss_is_ignored(monkeypatch):
    sync_pw, _, _, _, page = make_playwright_stack()
    page.click.side_effect = TimeoutError("missing")
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    out = http_browser.fetch("https://x", headless=True, click_selectors=["#gone"])

    assert out == "<rendered/>"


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


def test_importing_registers_the_browser_fetcher(monkeypatch):
    sync_pw, *_ = make_playwright_stack("<html>rendered</html>")
    monkeypatch.setattr(http_browser, "_import_patchright", lambda: sync_pw)

    html = io.read("https://example.com", transport={"fetcher": "browser"})

    assert html == "<html>rendered</html>"
