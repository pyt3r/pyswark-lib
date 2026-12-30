from unittest.mock import MagicMock, Mock


def make_playwright_stack(html: str = "<rendered/>"):
    """Mock chain matching ``patchright.sync_api.sync_playwright()``."""
    page = MagicMock()
    page.content.return_value = html
    locator = MagicMock()
    locator.count.return_value = 0
    page.locator.return_value = locator

    context = MagicMock()
    context.new_page.return_value = page

    browser = MagicMock()
    browser.new_context.return_value = context

    chromium = MagicMock()
    chromium.launch.return_value = browser

    playwright = MagicMock()
    playwright.chromium = chromium
    playwright.chromium.launch.return_value = browser

    manager = MagicMock()
    manager.__enter__.return_value = playwright
    manager.__exit__.return_value = False

    sync_playwright = Mock(return_value=manager)
    return sync_playwright, chromium, browser, context, page
