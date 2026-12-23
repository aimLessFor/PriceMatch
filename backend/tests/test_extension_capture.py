"""Запускаем код карточек расширения в Chromium с локальной разметкой без внешних запросов."""
from pathlib import Path
from shutil import which
from decimal import Decimal
import pytest
from playwright.sync_api import sync_playwright, Error
from app.scrapers.catalog import parse_search_html
from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Error:
            path = which("chromium") or which("chromium-browser")
            browser = pw.chromium.launch(executable_path=path) if path else pw.chromium.launch(channel="chrome")
        tab = browser.new_page()
        tab.route("**/*", lambda route: route.fulfill(content_type="text/html", body="<body></body>"))
        yield tab
        browser.close()


def capture(tab, url, html, kind="product"):
    tab.goto(url)
    tab.set_content(html)
    tab.add_script_tag(path=str(Path(__file__).resolve().parents[2] / "browser-extension" / "card.js"))
    return tab.evaluate("kind => captureStructuredHtml(kind)", kind)


@pytest.mark.parametrize("market, url, block", [
    (OzonScraper(), "https://www.ozon.ru/product/mouse-321/",
     '<div data-widget="webPrice"><del><span>6 990 ₽</span></del><span>4 990 ₽</span></div>'),
    (WildberriesScraper(), "https://www.wildberries.ru/catalog/321/detail.aspx",
     '<ins class="price-block__final-price">4 990 ₽</ins>'),
])
def test_visible_price(page, market, url, block):
    item = capture(page, url, '<h1>Acme R1</h1>' + block)
    assert item["hasPrice"]
    assert market.parse_html(item["html"], url)[0].price == Decimal("4990")


def test_two_visible_prices_are_ambiguous(page):
    item = capture(page, "https://www.ozon.ru/product/mouse-321/",
                   '<h1>Acme R1</h1><div data-widget="webPrice"><span>4 990 ₽</span><span>5 490 ₽</span></div>')
    assert not item["hasPrice"]


def test_catalog_to_backend(page):
    url = "https://www.wildberries.ru/catalog/0/search.aspx?search=Acme"
    html = """<article class="product-card"><a href="/catalog/321/detail.aspx?secret=test">Фото</a>
        <span class="product-card__name">Acme R1</span>
        <ins class="price__lower-price">2 999 ₽</ins><del>4 990 ₽</del></article>"""
    item = capture(page, url, html, "search")
    assert item["hasPrice"] and "secret" not in item["html"]
    parsed = list(parse_search_html(WildberriesScraper(), item["html"], url))
    assert len(parsed) == 1 and parsed[0].price == Decimal("2999")
