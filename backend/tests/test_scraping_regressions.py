import asyncio
from decimal import Decimal

import httpx
import pytest
from app.web import ApiError as HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.scraping import ScrapingRequest, parse_product_service as parse_product, validate_product_url
from app.core.database import Base
from app.models import Offer, PriceHistory, Product
from app.scrapers.base import ParsedProduct
from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper
from app.services.scraping_service import save_parsed_product


WB_URL = "https://www.wildberries.ru/catalog/999999/detail.aspx"
OZON_URL = "https://www.ozon.ru/product/mouse-123456/"
META_HTML = '<meta property="og:title" content="Demo Mouse M100">'


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def mock_http(monkeypatch):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    original_client = httpx.AsyncClient

    def install(handler):
        def client(**kwargs):
            return original_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", client)

    return install


@pytest.mark.parametrize("status_code", [401, 403, 429, 498])
def test_rejected_request_suggests_local_import(db, mock_http, status_code):
    mock_http(lambda request: httpx.Response(status_code))
    with pytest.raises(HTTPException) as error:
        asyncio.run(parse_product(ScrapingRequest(marketplace="wildberries", url=WB_URL), db, None))

    assert error.value.status_code == 502
    assert error.value.detail["marketplace_status"] == status_code
    assert "import_snapshot.py" in error.value.detail["message"]
    assert db.query(Offer).count() == 0


def test_conflicting_metadata_prices_are_ambiguous():
    html = META_HTML + (
        '<meta property="product:price:amount" content="4990">'
        '<meta itemprop="price" content="3990">'
    )
    with pytest.raises(ValueError):
        OzonScraper().parse_html(html, OZON_URL)


def test_metadata_currency_is_respected(db):
    html = META_HTML + '<meta itemprop="price" content="4990"><meta itemprop="priceCurrency" content="USD">'
    product = OzonScraper().parse_html(html, OZON_URL)[0]
    with pytest.raises(ValueError):
        save_parsed_product(db, product)
    assert db.query(Product).count() == 0


def test_short_ozon_article_is_imported(db):
    url = "https://www.ozon.ru/product/mouse-1234/"
    product = OzonScraper().parse_html(META_HTML + '<meta itemprop="price" content="4990">', url)[0]
    assert save_parsed_product(db, product).external_id == "1234"


@pytest.mark.parametrize("price", [None, Decimal("NaN"), Decimal("Infinity"), Decimal("0")])
def test_invalid_price_never_writes_to_database(db, price):
    product = ParsedProduct(name="Mouse", marketplace="Ozon", price=price, product_url=OZON_URL)
    with pytest.raises(ValueError):
        save_parsed_product(db, product)
    assert db.query(Product).count() == 0
    assert db.query(Offer).count() == 0
    assert db.query(PriceHistory).count() == 0


def test_unknown_price_api_does_not_save(db, mock_http):
    mock_http(lambda request: httpx.Response(200, text=META_HTML))
    with pytest.raises(HTTPException) as error:
        asyncio.run(parse_product(ScrapingRequest(marketplace="wildberries", url=WB_URL), db, None))
    assert error.value.status_code == 422
    assert db.query(Product).count() == 0
    assert db.query(Offer).count() == 0
    assert db.query(PriceHistory).count() == 0


@pytest.mark.parametrize("marketplace, url, sku", [
    ("wildberries", WB_URL + "?targetUrl=SN", "999999"),
    ("ozon", OZON_URL, "123456"),
])
def test_url_scraping_waits_for_javascript(db, mock_http, marketplace, url, sku):
    # Цена появляется только после выполнения скрипта в браузере.
    page = META_HTML + """
        <script>
          setTimeout(() => {
            const price = document.createElement('meta');
            price.setAttribute('property', 'product:price:amount');
            price.content = '4 490 ₽';
            document.head.append(price);
          }, 300);
        </script>
    """
    mock_http(lambda request: httpx.Response(200, text=page))
    payload = ScrapingRequest(marketplace=marketplace, url=url)
    result = asyncio.run(parse_product(payload, db, None))
    assert result["offer"]["external_id"] == sku
    assert Decimal(result["offer"]["price"]) == 4490
    assert db.query(Offer).count() == 1
    assert db.query(PriceHistory).count() == 1


def test_dynamic_page_changes_article_before_price(db, mock_http):
    page = META_HTML + """
        <script>
          history.replaceState(null, '', '/catalog/888888/detail.aspx');
          document.head.insertAdjacentHTML('beforeend', '<meta itemprop="price" content="100">');
        </script>
    """
    mock_http(lambda request: httpx.Response(200, text=page))
    payload = ScrapingRequest(marketplace="wildberries", url=WB_URL)
    with pytest.raises(HTTPException) as error:
        asyncio.run(parse_product(payload, db, None))
    assert error.value.status_code == 422
    assert db.query(Product).count() == 0
    assert db.query(Offer).count() == 0
    assert db.query(PriceHistory).count() == 0


def test_repeated_metadata_import_preserves_offer_and_history(db):
    scraper = OzonScraper()

    def parse(price):
        price_tag = f'<meta property="product:price:amount" content="{price}">' if price else ""
        return scraper.parse_html(META_HTML + price_tag, OZON_URL)[0]

    original = save_parsed_product(db, parse("4 990 ₽"))
    assert save_parsed_product(db, parse("4990")).id == original.id
    updated = save_parsed_product(db, parse("3990"))
    assert updated.id == original.id
    with pytest.raises(ValueError):
        save_parsed_product(db, parse(None))

    assert db.query(Product).count() == 1
    assert db.query(Offer).count() == 1
    assert db.query(Offer).one().price == Decimal("3990")
    assert {row.price for row in db.query(PriceHistory)} == {Decimal("4990"), Decimal("3990")}
    assert db.query(PriceHistory).count() == 2


@pytest.mark.parametrize("target", ["https://example.com/catalog/999999/detail.aspx", "http://www.wildberries.ru/catalog/999999/detail.aspx", "https://www.wildberries.ru:8443/catalog/999999/detail.aspx"])
def test_unsafe_redirect_is_never_requested(mock_http, target):
    visited = []

    def handler(request):
        visited.append(str(request.url))
        return httpx.Response(302, headers={"Location": target})

    mock_http(handler)
    with pytest.raises(ValueError):
        asyncio.run(WildberriesScraper().fetch_html(WB_URL))
    assert visited == [WB_URL]


def test_redirect_to_different_card_is_rejected(mock_http):
    other_card = "https://www.wildberries.ru/catalog/888888/detail.aspx"

    def handler(request):
        if str(request.url) == WB_URL:
            return httpx.Response(302, headers={"Location": other_card})
        return httpx.Response(200, text=META_HTML)

    mock_http(handler)
    with pytest.raises(ValueError, match="другую карточку"):
        asyncio.run(WildberriesScraper().fetch_html(WB_URL))


@pytest.mark.parametrize("url", ["https://www.wildberries.ru:8443/catalog/999999/detail.aspx", "https://www.wildberries.ru:bad/catalog/999999/detail.aspx", "https://@www.wildberries.ru/catalog/999999/detail.aspx"])
def test_invalid_url_rejected_before_fetch(url):
    with pytest.raises(HTTPException) as error:
        validate_product_url("wildberries", url)
    assert error.value.status_code == 400
