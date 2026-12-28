import unittest
from unittest import mock

from pyswark.core.io import api, http_browser, http_fetch, url


class TestSplitOpenKwargs( unittest.TestCase ):

    def test_separates_transport_from_read_kwargs( self ):
        open_kw, read_kw = http_fetch.splitOpenKwargs({ 
            "headers"       : { "User-Agent": "x" },
            "client_kwargs" : { "trust_env": True },
            "index_col"     : 0,
            "compression"   : "gzip",
        })
        self.assertEqual( open_kw, { 
            "headers"      : { "User-Agent": "x" },
            "client_kwargs": { "trust_env": True },
        })
        self.assertEqual( read_kw, { 
            "index_col"  : 0,
            "compression": "gzip",
        })

    def test_empty( self ):
        self.assertEqual( http_fetch.splitOpenKwargs({}), ({}, {}))


class TestFetch( unittest.TestCase ):

    def test_defaults_impersonate_chrome( self ):
        with mock.patch.object( http_fetch._curl_requests, "get" ) as get:
            get.return_value = mock.Mock( text="<html>ok</html>", raise_for_status=mock.Mock())
            out = http_fetch.fetch( "https://example.com" )

        self.assertEqual( out, "<html>ok</html>" )
        kwargs = get.call_args.kwargs
        self.assertEqual( get.call_args.args, ( "https://example.com", ))
        self.assertEqual( kwargs[ "impersonate" ], "chrome" )
        self.assertIsNone( kwargs[ "proxy" ] )
        self.assertEqual( kwargs[ "timeout" ], http_fetch.DEFAULT_TIMEOUT )
        self.assertIsNone( kwargs[ "headers" ] )

    def test_forwards_proxy_and_headers( self ):
        with mock.patch.object( http_fetch._curl_requests, "get" ) as get:
            get.return_value = mock.Mock( text="ok", raise_for_status=mock.Mock())
            http_fetch.fetch(
                "https://example.com",
                proxy="http://user:pw@proxy:8080",
                headers={ "Referer": "https://example.com/" },
                impersonate="chrome131",
                timeout=( 5, 25 ),
            )

        kwargs = get.call_args.kwargs
        self.assertEqual( kwargs[ "proxy" ], "http://user:pw@proxy:8080" )
        self.assertEqual( kwargs[ "headers" ], { "Referer": "https://example.com/" })
        self.assertEqual( kwargs[ "impersonate" ], "chrome131" )
        self.assertEqual( kwargs[ "timeout" ], ( 5, 25 ))

    def test_raises_on_non_2xx( self ):
        response = mock.Mock( text="forbidden" )
        response.raise_for_status.side_effect = RuntimeError( "403 Client Error" )
        with mock.patch.object( http_fetch._curl_requests, "get", return_value=response ):
            with self.assertRaises( RuntimeError ) as ctx:
                http_fetch.fetch( "https://example.com" )

        self.assertIn( "403", str( ctx.exception ))

    def test_raise_for_status_false_returns_body( self ):
        response = mock.Mock( text="forbidden" )
        response.raise_for_status.side_effect = AssertionError( "should not be called" )
        with mock.patch.object( http_fetch._curl_requests, "get", return_value=response ):
            out = http_fetch.fetch( "https://example.com", raise_for_status=False )
        self.assertEqual( out, "forbidden" )


class TestUrlBackendRouting( unittest.TestCase ):

    def test_default_uses_curl_cffi( self ):
        with mock.patch.object( http_fetch, "fetch", return_value="<html/>" ) as fetch:
            out = api.read( "https://example.com" )

        self.assertEqual( out, "<html/>" )
        self.assertEqual( fetch.call_args.args, ( "https://example.com", ))

    def test_forwards_proxy_kwarg_through_api_read( self ):
        with mock.patch.object( http_fetch, "fetch", return_value="ok" ) as fetch:
            api.read( "https://example.com", proxy="http://p:1", headers={ "X": "y" })

        self.assertEqual( fetch.call_args.kwargs[ "proxy" ], "http://p:1" )
        self.assertEqual( fetch.call_args.kwargs[ "headers" ], { "X": "y" })

    def test_fsspec_backend_takes_legacy_path( self ):
        fake_fp = mock.MagicMock()
        fake_fp.__enter__.return_value.read.return_value = "<legacy/>"

        handler = url.Url( "https://example.com" )
        with mock.patch.object( handler, "open", return_value=fake_fp ) as open_:
            out = handler._readWithContext( http_backend="fsspec", headers={ "A": "b" })

        self.assertEqual( out, "<legacy/>" )
        self.assertEqual( open_.call_args.args, ( handler.MODE_R, ))
        self.assertEqual( open_.call_args.kwargs, { "headers": { "A": "b" } })

    def test_unknown_backend_raises( self ):
        handler = url.Url( "https://example.com" )
        with self.assertRaises( ValueError ):
            handler._readWithContext( http_backend="selenium" )

    def test_browser_backend_routes_to_http_browser( self ):
        with mock.patch.object( http_browser, "fetch", return_value="<rendered/>" ) as fetch:
            out = api.read(
                "https://example.com",
                http_backend  = "browser",
                wait_selector = "#root",
                proxy         = "http://p:1",
            )

        self.assertEqual( out, "<rendered/>" )
        self.assertEqual( fetch.call_args.args, ( "https://example.com", ))
        self.assertEqual( fetch.call_args.kwargs[ "wait_selector" ], "#root" )
        self.assertEqual( fetch.call_args.kwargs[ "proxy" ], "http://p:1" )
        self.assertNotIn( "http_backend", fetch.call_args.kwargs )


class TestHttpBrowserFetch( unittest.TestCase ):

    def _mock_playwright_stack( self ):
        page = mock.MagicMock()
        page.content.return_value = "<html>ok</html>"
        context = mock.MagicMock()
        context.new_page.return_value = page
        browser = mock.MagicMock()
        browser.new_context.return_value = context
        playwright = mock.MagicMock()
        playwright.chromium.launch.return_value = browser
        playwright.__enter__ = mock.Mock( return_value=playwright )
        playwright.__exit__ = mock.Mock( return_value=False )
        return playwright, browser, context, page

    @mock.patch.object( http_browser, "_import_patchright" )
    def test_click_selectors_attempted_after_goto( self, import_mock ):
        playwright, _, _, page = self._mock_playwright_stack()
        import_mock.return_value = mock.Mock( return_value=playwright )

        http_browser.fetch(
            "https://example.com",
            click_selectors=[ "#accept", "#dismiss" ],
        )

        self.assertEqual( page.click.call_count, 2 )
        page.click.assert_any_call( "#accept", timeout=3000 )
        page.click.assert_any_call( "#dismiss", timeout=3000 )

    @mock.patch.object( http_browser, "_import_patchright" )
    def test_retries_once_on_wait_selector_timeout( self, import_mock ):
        playwright, browser, _, page = self._mock_playwright_stack()
        import_mock.return_value = mock.Mock( return_value=playwright )
        page.wait_for_selector.side_effect = [
            TimeoutError( "wait_for_selector timed out" ),
            None,
        ]

        out = http_browser.fetch(
            "https://example.com",
            wait_selector="#root",
        )

        self.assertEqual( out, "<html>ok</html>" )
        self.assertEqual( browser.new_context.call_count, 2 )
        self.assertEqual( page.wait_for_selector.call_count, 2 )

    @mock.patch.object( http_browser, "_import_patchright" )
    def test_does_not_retry_on_non_retryable_error( self, import_mock ):
        playwright, browser, _, page = self._mock_playwright_stack()
        import_mock.return_value = mock.Mock( return_value=playwright )
        page.wait_for_selector.side_effect = ValueError( "bad selector" )

        with self.assertRaises( ValueError ):
            http_browser.fetch(
                "https://example.com",
                wait_selector="#root",
            )

        self.assertEqual( browser.new_context.call_count, 1 )
