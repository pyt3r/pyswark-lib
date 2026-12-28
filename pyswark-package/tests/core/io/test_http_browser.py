import unittest
from unittest import mock

from pyswark.core.io import http_browser


def _makeSyncPlaywrightMock( html: str = "<rendered/>" ):
    """Build a mock chain matching patchright.sync_api.sync_playwright()."""
    page = mock.MagicMock()
    page.content.return_value = html
    locator = mock.MagicMock()
    locator.count.return_value = 0
    page.locator.return_value = locator

    context = mock.MagicMock()
    context.new_page.return_value = page

    browser = mock.MagicMock()
    browser.new_context.return_value = context

    chromium_obj = mock.MagicMock()
    chromium_obj.launch.return_value = browser

    p_namespace = mock.MagicMock()
    p_namespace.chromium = chromium_obj

    cm = mock.MagicMock()
    cm.__enter__.return_value = p_namespace
    cm.__exit__.return_value = False

    sync_pw = mock.MagicMock( return_value=cm )
    return sync_pw, chromium_obj, browser, context, page


class TestResolveHeadless( unittest.TestCase ):

    def test_explicit_true( self ):
        self.assertTrue( http_browser._resolveHeadless( True ))

    def test_explicit_false( self ):
        self.assertFalse( http_browser._resolveHeadless( False ))

    def test_auto_headless_without_display( self ):
        with mock.patch.dict( http_browser.os.environ, {}, clear=True ):
            self.assertTrue( http_browser._resolveHeadless( None ))

    def test_auto_headed_with_display( self ):
        with mock.patch.dict( http_browser.os.environ, { "DISPLAY": ":99" }, clear=True ):
            self.assertFalse( http_browser._resolveHeadless( None ))


class TestCoerceStorageState( unittest.TestCase ):

    def test_none( self ):
        self.assertIsNone( http_browser._coerceStorageState( None ))

    def test_dict_passthrough( self ):
        d = { "cookies": [] }
        self.assertIs( http_browser._coerceStorageState( d ), d )

    def test_strips_file_prefix( self ):
        self.assertEqual(
            http_browser._coerceStorageState( "file:///tmp/state.json" ),
            "/tmp/state.json",
        )

    def test_plain_path( self ):
        self.assertEqual(
            http_browser._coerceStorageState( "/tmp/state.json" ),
            "/tmp/state.json",
        )


class TestFetch( unittest.TestCase ):

    def test_defaults_call_chromium_launch_with_blink_arg( self ):
        sync_pw, chromium_obj, browser, context, page = _makeSyncPlaywrightMock()

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            out = http_browser.fetch( "https://example.com", headless=True )

        self.assertEqual( out, "<rendered/>" )
        launch_kwargs = chromium_obj.launch.call_args.kwargs
        self.assertTrue( launch_kwargs[ "headless" ] )
        self.assertIn(
            "--disable-blink-features=AutomationControlled",
            launch_kwargs[ "args" ],
        )
        self.assertIn( "--disable-setuid-sandbox", launch_kwargs[ "args" ] )
        self.assertIn( "--disable-gpu", launch_kwargs[ "args" ] )
        self.assertIn( "--disable-software-rasterizer", launch_kwargs[ "args" ] )
        self.assertIsNone( launch_kwargs[ "proxy" ] )

    def test_proxy_passes_to_launch( self ):
        sync_pw, chromium_obj, *_ = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch( "https://x", headless=True, proxy="http://p:1" )

        self.assertEqual(
            chromium_obj.launch.call_args.kwargs[ "proxy" ],
            { "server": "http://p:1" },
        )

    def test_context_overrides( self ):
        sync_pw, chromium_obj, browser, context, page = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless    = True,
                headers     = { "X": "y" },
                user_agent  = "ua",
                viewport    = { "width": 800, "height": 600 },
                timezone_id = "UTC",
            )

        ctx_kwargs = browser.new_context.call_args.kwargs
        self.assertEqual( ctx_kwargs[ "extra_http_headers" ], { "X": "y" })
        self.assertEqual( ctx_kwargs[ "user_agent" ], "ua" )
        self.assertEqual( ctx_kwargs[ "viewport" ], { "width": 800, "height": 600 })
        self.assertEqual( ctx_kwargs[ "timezone_id" ], "UTC" )

    def test_wait_selector_invoked( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch( "https://x", headless=True, wait_selector="#root" )

        page.wait_for_selector.assert_called_once()
        self.assertEqual( page.wait_for_selector.call_args.args, ( "#root", ))
        self.assertEqual( page.wait_for_selector.call_args.kwargs[ "state" ], "attached" )

    def test_wait_for_json_ld_invokes_wait_for_function( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless         = True,
                wait_for_json_ld = "SportsEvent",
            )

        page.wait_for_function.assert_called_once()
        call_kwargs = page.wait_for_function.call_args.kwargs
        self.assertIn( "SportsEvent", call_kwargs[ "arg" ] )

    def test_missing_patchright_raises_import_error( self ):
        with mock.patch.object( http_browser, "_import_patchright" ) as imp:
            imp.side_effect = ImportError( http_browser._INSTALL_HINT )
            with self.assertRaises( ImportError ) as ctx:
                http_browser.fetch( "https://x", headless=True )

        self.assertIn( "patchright", str( ctx.exception ))

    def test_scroll_selector_loops_until_stable( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        # Simulated lazy-load: counts grow then stabilise at 6.
        page.locator.return_value.count.side_effect = [ 2, 4, 6, 6, 6 ]

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless         = True,
                scroll_selector  = "div.EventCard",
                scroll_pause_ms  = 1,
                scroll_max_rounds= 10,
            )

        page.locator.assert_any_call( "div.EventCard" )
        # Counts: 2,4,6 (growing), then 6,6 (stable for two rounds → break).
        self.assertEqual( page.locator.return_value.count.call_count, 5 )
        # Counts are >0 each round, so scroll uses scroll_into_view_if_needed
        # on the last match (IntersectionObserver trigger) rather than window
        # scroll; window scroll is only the fallback.
        self.assertGreaterEqual(
            page.locator.return_value.last.scroll_into_view_if_needed.call_count, 2
        )

    def test_scroll_selector_respects_max_rounds( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        # Counts keep growing → loop terminates on max_rounds.
        page.locator.return_value.count.side_effect = list( range( 1, 100 ) )
        page.locator.return_value.last.scroll_into_view_if_needed.return_value = None

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless          = True,
                scroll_selector   = "div.EventCard",
                scroll_pause_ms   = 1,
                scroll_max_rounds = 3,
            )

        self.assertEqual( page.locator.return_value.count.call_count, 3 )

    def test_scroll_min_count_warning_below_threshold( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        page.locator.return_value.count.side_effect = [ 2, 2, 2 ]

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            with mock.patch.object( http_browser.logger, "warning" ) as warn:
                http_browser.fetch(
                    "https://x",
                    headless          = True,
                    scroll_selector   = "div.EventCard",
                    scroll_pause_ms   = 1,
                    scroll_max_rounds = 3,
                    scroll_min_count  = 6,
                )

        self.assertTrue( warn.called )
        self.assertIn( "below min", warn.call_args.args[ 0 ] )

    def test_scroll_keeps_going_when_stable_below_min_count( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        # Eager batch stabilises at 5 (two unchanged rounds) but minCount is 6,
        # so the loop must keep scrolling; lazy-load eventually adds the 6th
        # card and the loop exits cleanly once it stabilises at or above min.
        page.locator.return_value.count.side_effect = [ 5, 5, 5, 6, 6, 6 ]

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            with mock.patch.object( http_browser.logger, "warning" ) as warn:
                http_browser.fetch(
                    "https://x",
                    headless          = True,
                    scroll_selector   = "div.EventCard",
                    scroll_pause_ms   = 1,
                    scroll_max_rounds = 10,
                    scroll_min_count  = 6,
                )

        # Loop must not stop at round 3 (count==previous==5 with stable==2 but
        # below minCount); it reaches 6 and exits once the count is stable at
        # or above min for two consecutive rounds.
        self.assertEqual( page.locator.return_value.count.call_count, 6 )
        self.assertFalse( warn.called )

    def test_scroll_stuck_below_min_count_exhausts_max_rounds_and_warns( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        page.locator.return_value.count.return_value = 5

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            with mock.patch.object( http_browser.logger, "warning" ) as warn:
                http_browser.fetch(
                    "https://x",
                    headless          = True,
                    scroll_selector   = "div.EventCard",
                    scroll_pause_ms   = 1,
                    scroll_max_rounds = 4,
                    scroll_min_count  = 6,
                )

        # No early exit on stability while below minCount: must consume the
        # full maxRounds budget.
        self.assertEqual( page.locator.return_value.count.call_count, 4 )
        self.assertTrue( warn.called )
        self.assertIn( "below min", warn.call_args.args[ 0 ] )

    def test_scroll_alternates_window_fallback_when_below_min( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        page.locator.return_value.count.return_value = 5

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless          = True,
                scroll_selector   = "div.EventCard",
                scroll_pause_ms   = 1,
                scroll_max_rounds = 4,
                scroll_min_count  = 6,
            )

        # Odd-indexed rounds (1, 3) fall back to window.scrollBy so lazy
        # loaders that ignore element-level scroll get a chance to fire.
        scroll_by_calls = [
            c for c in page.evaluate.call_args_list
            if "scrollBy" in c.args[ 0 ]
        ]
        self.assertGreaterEqual( len( scroll_by_calls ), 2 )

    def test_scroll_disabled_when_selector_none( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch( "https://x", headless=True )
        page.locator.assert_not_called()

    def test_browser_closed_on_navigation_error( self ):
        sync_pw, _chrom, browser, context, page = _makeSyncPlaywrightMock()
        page.goto.side_effect = RuntimeError( "boom" )

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            with self.assertRaises( RuntimeError ):
                http_browser.fetch( "https://x", headless=True )

        context.close.assert_called_once()
        browser.close.assert_called_once()

    def test_block_resource_types_registers_route( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            http_browser.fetch(
                "https://x",
                headless             = True,
                block_resource_types = [ "image", "font" ],
            )

        page.route.assert_called_once()
        self.assertEqual( page.route.call_args.args[ 0 ], "**/*" )

    def test_goto_retries_once_on_page_crashed( self ):
        sync_pw, _chrom, _br, context, page = _makeSyncPlaywrightMock()
        retry_page = mock.MagicMock()
        retry_page.content.return_value = "<retry/>"
        retry_locator = mock.MagicMock()
        retry_locator.count.return_value = 0
        retry_page.locator.return_value = retry_locator
        context.new_page.side_effect = [ page, retry_page ]
        page.goto.side_effect = [
            RuntimeError( "Page.goto: Page crashed" ),
            None,
        ]

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            out = http_browser.fetch( "https://x", headless=True )

        self.assertEqual( out, "<retry/>" )
        self.assertEqual( page.goto.call_count, 1 )
        retry_page.goto.assert_called_once()
        page.close.assert_called_once()

    def test_goto_does_not_retry_on_non_crash_errors( self ):
        sync_pw, _chrom, _br, _ctx, page = _makeSyncPlaywrightMock()
        page.goto.side_effect = RuntimeError( "timeout exceeded" )

        with mock.patch.object( http_browser, "_import_patchright", return_value=sync_pw ):
            with self.assertRaises( RuntimeError ):
                http_browser.fetch( "https://x", headless=True )

        self.assertEqual( page.goto.call_count, 1 )
        page.close.assert_not_called()


if __name__ == "__main__":
    unittest.main()
