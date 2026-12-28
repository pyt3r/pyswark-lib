"""
Headless/headed browser HTTP fetch for pyswark.core.io.

Used by :class:`pyswark.core.io.url.Url` when ``api.read('https://...', http_backend='browser')``
is requested. Drives a real Chromium via `Patchright <https://github.com/Kaliiiiiiiiii-Vinyzu/patchright>`_
(a Playwright fork with anti-detection patches for navigator.webdriver, CDP flags,
and other automation leaks) so JS-rendered SPAs (FanDuel, DraftKings, etc.) hydrate
before the HTML is captured.

Opt-in only: missing ``patchright`` does not break ``import pyswark.core.io``.
Install with ``uv pip install patchright`` and ``patchright install --with-deps chromium``;
in the production stack this lives in the ``browser`` optional dependency group
(see ``config/pyproject-defaults.toml``) and is baked into ``pyswark-exec-slim``.

In Docker, run headed Chromium inside ``Xvfb`` (``xvfb-run -a`` or
``DISPLAY=:99``); FanDuel's PerimeterX wall is more permissive against headed.
"""

from __future__ import annotations

import os
from typing import Any

from pyswark.util.log import logger


DEFAULT_TIMEOUT_MS  = 60_000
DEFAULT_VIEWPORT    = { "width": 1280, "height": 720 }
DEFAULT_LOCALE      = "en-US"
DEFAULT_TIMEZONE    = "America/New_York"

CHROMIUM_LAUNCH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-software-rasterizer",
]

_CRASH_MARKERS = ( "Page crashed", "Target crashed" )
_GOTO_MAX_RETRIES = 1
_FETCH_MAX_RETRIES = 1
_CLICK_SELECTOR_TIMEOUT_MS = 3_000

_INSTALL_HINT = (
    "patchright is not installed. Install the browser extra "
    "(`uv pip install patchright && patchright install --with-deps chromium`) "
    "or rebuild pyswark-exec-slim with the `browser` dependency group."
)


def _import_patchright():
    """Lazy import so module load does not require patchright."""
    try:
        from patchright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except ImportError as exc:
        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
        except ImportError:
            raise ImportError( _INSTALL_HINT ) from exc
    return sync_playwright


def _resolveHeadless( headless: bool | None ) -> bool:
    """Default to headed when a DISPLAY is available (Docker + Xvfb)."""
    if headless is not None:
        return headless
    return not bool( os.environ.get( "DISPLAY" ))


def fetch(
    url            : str,
    *,
    wait_until     : str = "domcontentloaded",
    wait_selector  : str | None = None,
    wait_selector_state: str = "attached",
    wait_for_json_ld: str | None = None,
    scroll_selector: str | None = None,
    scroll_max_rounds: int = 20,
    scroll_pause_ms: int = 500,
    scroll_min_count: int | None = None,
    timeout        : float = DEFAULT_TIMEOUT_MS / 1000,
    headless       : bool | None = None,
    proxy          : str | None = None,
    headers        : dict | None = None,
    storage_state  : str | dict | None = None,
    viewport       : dict | None = None,
    locale         : str = DEFAULT_LOCALE,
    timezone_id    : str = DEFAULT_TIMEZONE,
    user_agent     : str | None = None,
    extra_launch_args: list[ str ] | None = None,
    block_resource_types: list[ str ] | None = None,
    click_selectors  : list[ str ] | None = None,
    **kw : Any,
) -> str:
    """GET *url* via a real Chromium browser and return the rendered HTML.

    Parameters
    ----------
    url
        Absolute http(s) URL.
    wait_until
        Playwright ``page.goto`` wait condition: ``'load'``, ``'domcontentloaded'``,
        ``'networkidle'``, or ``'commit'``.
    wait_selector
        Optional CSS selector to wait for after navigation (e.g.
        ``'script[type="application/ld+json"][data-react-helmet="true"]'`` for
        FanDuel). Defaults to ``state='attached'`` because meta/script nodes are
        never visible in the layout.
    wait_selector_state
        Playwright selector state: ``'attached'``, ``'visible'``, ``'hidden'``,
        or ``'detached'``.
    wait_for_json_ld
        Optional JSON-LD ``@type`` value to wait for inside any
        ``<script type="application/ld+json">``. Convenience wrapper that polls
        until a JSON-LD script contains ``"@type":"<value>"``.
    scroll_selector
        Optional CSS selector for lazy-loaded nodes (typically the same anchor
        the scrape step parses). When set, the page is scrolled to the bottom
        in rounds until the locator's match count is stable for two
        consecutive rounds (or ``scroll_max_rounds`` is exhausted). Skipped
        when ``None``.
    scroll_max_rounds
        Maximum scroll iterations when ``scroll_selector`` is set.
    scroll_pause_ms
        Delay between scroll rounds (milliseconds) so lazy-load handlers can
        fire between counts.
    scroll_min_count
        Optional floor for the final match count. When set and the count
        stays below it after stabilising, a warning is logged; the caller's
        hydration gate (e.g. ``assert_hydrated``) is responsible for failing
        fast on under-hydrated captures.
    timeout
        Seconds (converted to ms internally). Applies to navigation and waits.
    headless
        ``None`` (default) → headed when ``DISPLAY`` is set, headless otherwise.
        Headed mode behind Xvfb is more reliable against PerimeterX-style walls.
    proxy
        Upstream proxy URL (``http://user:pass@host:port``).
    headers
        Extra HTTP headers merged onto every request from the page.
    storage_state
        Playwright ``storage_state`` path (cookies/localStorage from a previous
        session); supports ``file://`` URIs or dict.
    viewport, locale, timezone_id, user_agent
        Browser context overrides.
    extra_launch_args
        Additional Chromium ``--flag`` strings appended to defaults.
    block_resource_types
        Optional Playwright ``resource_type`` values to abort (e.g.
        ``[ "image", "media", "font" ]``) so heavy SPAs do not pull
        non-essential assets during navigation.
    click_selectors
        Optional CSS selectors to click after navigation (e.g. cookie-consent
        buttons). Each selector is attempted with a short timeout; misses are
        ignored so callers can list site-specific dismiss targets.
    **kw
        Forwarded to ``page.goto`` (e.g. ``referer``).
    """
    sync_playwright = _import_patchright()

    headless_       = _resolveHeadless( headless )
    timeout_ms      = int( timeout * 1000 )
    launch_args     = list( CHROMIUM_LAUNCH_ARGS )
    if extra_launch_args:
        launch_args.extend( extra_launch_args )

    storage_state_  = _coerceStorageState( storage_state )
    proxy_          = { "server": proxy } if proxy else None

    logger.info( f"http_browser.fetch: url={url!r} headless={headless_} timeout={timeout}s" )

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless = headless_,
            args     = launch_args,
            proxy    = proxy_,
        )
        try:
            attempts = 0
            while True:
                context = browser.new_context(
                    viewport       = viewport or DEFAULT_VIEWPORT,
                    locale         = locale,
                    timezone_id    = timezone_id,
                    user_agent     = user_agent,
                    storage_state  = storage_state_,
                    extra_http_headers = headers or None,
                )
                try:
                    html = _fetchOnce(
                        context,
                        url,
                        wait_until           = wait_until,
                        wait_selector        = wait_selector,
                        wait_selector_state  = wait_selector_state,
                        wait_for_json_ld     = wait_for_json_ld,
                        scroll_selector      = scroll_selector,
                        scroll_max_rounds    = scroll_max_rounds,
                        scroll_pause_ms      = scroll_pause_ms,
                        scroll_min_count     = scroll_min_count,
                        timeout_ms           = timeout_ms,
                        block_resource_types = block_resource_types,
                        click_selectors      = click_selectors,
                        **kw,
                    )
                    return html
                except Exception as exc:
                    if not _isFetchRetryable( exc ) or attempts >= _FETCH_MAX_RETRIES:
                        raise
                    attempts += 1
                    logger.info(
                        f"http_browser.fetch: retrying ({ attempts }/{ _FETCH_MAX_RETRIES })"
                    )
                finally:
                    context.close()
        finally:
            browser.close()


def _fetchOnce(
    context,
    url            : str,
    *,
    wait_until     : str,
    wait_selector  : str | None,
    wait_selector_state: str,
    wait_for_json_ld: str | None,
    scroll_selector: str | None,
    scroll_max_rounds: int,
    scroll_pause_ms: int,
    scroll_min_count: int | None,
    timeout_ms     : int,
    block_resource_types: list[ str ] | None,
    click_selectors: list[ str ] | None,
    **kw : Any,
) -> str:
    page = context.new_page()
    page.set_default_timeout( timeout_ms )
    if block_resource_types:
        _setupResourceBlocking( page, block_resource_types )
    page = _gotoWithRetry(
        context,
        page,
        url,
        wait_until  = wait_until,
        timeout_ms  = timeout_ms,
        block_types = block_resource_types,
        **kw,
    )

    if click_selectors:
        _clickSelectors( page, click_selectors )

    if wait_selector:
        page.wait_for_selector(
            wait_selector,
            timeout = timeout_ms,
            state   = wait_selector_state,
        )

    if wait_for_json_ld:
        _waitForJsonLd( page, wait_for_json_ld, timeout_ms )

    if scroll_selector:
        _scrollUntilStable(
            page,
            selector   = scroll_selector,
            maxRounds  = scroll_max_rounds,
            pauseMs    = scroll_pause_ms,
            minCount   = scroll_min_count,
        )

    return page.content()


def _isRendererCrash( exc: BaseException ) -> bool:
    msg = str( exc )
    return any( marker in msg for marker in _CRASH_MARKERS )


def _isFetchRetryable( exc: BaseException ) -> bool:
    if _isRendererCrash( exc ):
        return True
    if isinstance( exc, TimeoutError ):
        return True
    msg = str( exc )
    if "has been closed" in msg:
        return True
    return type( exc ).__name__ == "TimeoutError"


def _clickSelectors( page, selectors: list[ str ] ) -> None:
    for selector in selectors:
        try:
            page.click( selector, timeout=_CLICK_SELECTOR_TIMEOUT_MS )
        except Exception:
            pass


def _setupResourceBlocking( page, types: list[ str ] ) -> None:
    blocked = set( types )

    def _handler( route ):
        if route.request.resource_type in blocked:
            route.abort()
        else:
            route.continue_()

    page.route( "**/*", _handler )


def _gotoWithRetry(
    context,
    page,
    url            : str,
    *,
    wait_until     : str,
    timeout_ms     : int,
    block_types    : list[ str ] | None,
    **kw : Any,
):
    """Navigate *page* to *url*, retrying once on renderer crash."""
    attempts = 0
    while True:
        try:
            page.goto( url, wait_until=wait_until, timeout=timeout_ms, **kw )
            return page
        except Exception as exc:
            if not _isRendererCrash( exc ) or attempts >= _GOTO_MAX_RETRIES:
                raise
            attempts += 1
            logger.info(
                f"http_browser.fetch: renderer crash on goto, "
                f"retrying ({ attempts }/{ _GOTO_MAX_RETRIES })"
            )
            page.close()
            page = context.new_page()
            page.set_default_timeout( timeout_ms )
            if block_types:
                _setupResourceBlocking( page, block_types )


def _coerceStorageState( state: str | dict | None ) -> str | dict | None:
    if state is None or isinstance( state, dict ):
        return state
    if state.startswith( "file://" ):
        return state[ len( "file://" ): ]
    return state


_JSON_LD_PROBE = """
(needle) => {
    const scripts = document.querySelectorAll('script[type="application/ld+json"]');
    for (const s of scripts) {
        const text = (s.textContent || '').replace(/\\s+/g, '');
        if (text.includes(needle)) {
            return true;
        }
    }
    return false;
}
"""


def _scrollUntilStable(
    page,
    *,
    selector  : str,
    maxRounds : int,
    pauseMs   : int,
    minCount  : int | None,
) -> None:
    """Scroll the page until ``selector`` match count stops growing.

    Stops once the count is unchanged for two consecutive rounds **and** has
    reached ``minCount`` (when set), or ``maxRounds`` is exhausted. When the
    count is stable below ``minCount`` the loop keeps scrolling and alternates
    scroll strategies to nudge IntersectionObserver-driven lazy loaders that
    don't fire from ``scroll_into_view_if_needed`` alone (e.g. Caesars'
    ``loadMoreBoundary``). When ``minCount`` is set and the final count still
    falls short, log a warning so caller-side hydration gates can fail fast.
    """
    locator = page.locator( selector )
    previous = -1
    stable   = 0
    final    = 0
    for round_ in range( maxRounds ):
        count = locator.count()
        final = count
        reached_min = minCount is None or count >= minCount
        if count == previous:
            stable += 1
            if stable >= 2 and reached_min:
                break
        else:
            stable = 0
            previous = count
        # Scroll the last match into view so IntersectionObserver-driven
        # "load more" boundaries fire (Caesars uses ``loadMoreBoundary``;
        # window-scroll alone overshoots it). When stuck below ``minCount``,
        # alternate with a viewport-sized window scroll so lazy loaders that
        # don't trigger from element-level scroll get a chance to fire.
        if count > 0:
            use_window_fallback = not reached_min and round_ % 2 == 1
            if use_window_fallback:
                page.evaluate(
                    "() => window.scrollBy(0, window.innerHeight)"
                )
            else:
                try:
                    locator.last.scroll_into_view_if_needed( timeout=pauseMs )
                except Exception:
                    page.evaluate( "() => window.scrollTo(0, document.body.scrollHeight)" )
        else:
            page.evaluate( "() => window.scrollTo(0, document.body.scrollHeight)" )
        page.wait_for_timeout( pauseMs )
    if minCount is not None and final < minCount:
        logger.warning(
            f"http_browser._scrollUntilStable: selector={ selector !r} "
            f"final count={ final } below min={ minCount }"
        )


def _waitForJsonLd( page, type_value: str, timeout_ms: int ) -> None:
    """Poll until any JSON-LD script contains ``"@type":"<type_value>"``."""
    needle = f'"@type":"{ type_value }"'
    page.wait_for_function(
        _JSON_LD_PROBE,
        arg     = needle,
        timeout = timeout_ms,
    )
