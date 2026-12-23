from shutil import which
from threading import BoundedSemaphore
from time import monotonic

from playwright.sync_api import Browser, Error, Route, sync_playwright

from app.scrapers.base import BaseScraper, ParsedProduct


_browser_slots = BoundedSemaphore(2)


class RenderingError(Exception):
    """Браузер не смог открыть или обработать карточку."""


def render_product(
    scraper: BaseScraper, url: str, html: str, original_url: str
) -> list[ParsedProduct]:
    return _render(scraper, url, html, original_url, search=False)


def render_search(scraper: BaseScraper, url: str, html: str) -> list[ParsedProduct]:
    return _render(scraper, url, html, url, search=True)


def _render(
    scraper: BaseScraper, url: str, html: str, original_url: str, *, search: bool
) -> list[ParsedProduct]:
    if not _browser_slots.acquire(blocking=False):
        raise RenderingError("Браузер занят. Повторите запрос через несколько секунд.")
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(timeout=10000)
            except Error:
                binary = which("chromium") or which("chromium-browser")
                browser = (playwright.chromium.launch(executable_path=binary, timeout=10000)
                           if binary else playwright.chromium.launch(channel="chrome", timeout=10000))
            try:
                return _read_page(browser, scraper, url, html, original_url, search=search)
            finally:
                browser.close()
    except Error as exc:
        raise RenderingError("Не удалось обработать динамическую страницу в браузере.") from exc
    finally:
        _browser_slots.release()


def _read_page(
    browser: Browser, scraper: BaseScraper, url: str, html: str, original_url: str, *, search: bool
) -> list[ParsedProduct]:
    context = browser.new_context(locale="ru-RU", service_workers="block", accept_downloads=False)
    page = context.new_page()
    document_loaded = False
    redirected = False

    def handle_route(route: Route):
        nonlocal document_loaded, redirected
        request = route.request
        if request.is_navigation_request():
            if request.frame != page.main_frame:
                return route.abort()
            if document_loaded:
                redirected = True
                return route.abort()
            # Используем полученный HTTPX документ, повторный запрос не нужен.
            document_loaded = True
            return route.fulfill(content_type="text/html; charset=utf-8", body=html)

        if (
            request.method != "GET"
            or request.resource_type not in {"script", "xhr", "fetch"}
            or not scraper.is_allowed_url(request.url)
        ):
            return route.abort()
        try:
            response = route.fetch(max_redirects=0, timeout=5000)
            if not response.ok:
                return route.abort()
            return route.fulfill(response=response)
        except Error:
            return route.abort()

    context.route("**/*", handle_route)
    context.route_web_socket("**/*", lambda socket: socket.close())
    page.goto(url, wait_until="domcontentloaded", timeout=12000)
    deadline = monotonic() + 6
    expected_id = scraper.card_id(original_url)
    while True:
        # Снимаем адрес и разметку одним вызовом, пока страница не сменила товар.
        current_url, markup = page.evaluate("""() => [
            location.href,
            Array.from(document.querySelectorAll('title, meta, script[type="application/ld+json"], .tile-root, [class*="catalogCard--"], .product-card'),
                node => node.outerHTML).join('\\n')
        ]""")
        if (
            redirected
            or not scraper.is_allowed_url(current_url)
            or (not scraper.is_search_url(current_url) if search else scraper.card_id(current_url) != expected_id)
        ):
            raise ValueError("Страница изменила адрес во время загрузки.")
        if search:
            from app.scrapers.catalog import parse_search_html
            products = list(parse_search_html(scraper, markup, current_url))
        else:
            products = scraper.parse_html(markup, original_url)
        if any(product.price is not None for product in products) or monotonic() >= deadline:
            return products
        page.wait_for_timeout(300)
