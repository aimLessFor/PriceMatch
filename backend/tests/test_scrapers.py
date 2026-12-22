
import json
from decimal import Decimal

import pytest

from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper
from app.scrapers.parser_service import ParserService


@pytest.mark.parametrize(
    ("scraper", "expected_marketplace"),
    [
        (OzonScraper(), "Ozon"),
        (WildberriesScraper(), "Wildberries"),
    ],
)
def test_parse_json_ld_product(scraper, expected_marketplace):
    """Проверяем извлечение товара из JSON-LD."""

    product_data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Apple AirPods Pro 2",
        "brand": {"@type": "Brand", "name": "Apple"},
        "category": "Наушники",
        "offers": {
            "@type": "Offer",
            "price": "19990",
            "priceCurrency": "RUB",
        },
    }

    html = f"""
    <html>
        <head>
            <script type="application/ld+json">
                {json.dumps(product_data, ensure_ascii=False)}
            </script>
        </head>
        <body></body>
    </html>
    """

    products = scraper.parse_html(
        html,
        "https://example.com/product/123"
    )

    assert len(products) == 1

    product = products[0]

    assert product.name == "Apple AirPods Pro 2"
    assert product.marketplace == expected_marketplace
    assert product.brand == "Apple"
    assert product.category == "Наушники"
    assert product.price == Decimal("19990")
    assert product.currency == "RUB"
    assert product.product_url == "https://example.com/product/123"


def test_parse_nested_json_ld():
    """Проверяем поиск товара внутри JSON-LD @graph."""

    product_data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "name": "Example Store",
            },
            {
                "@type": "Product",
                "name": "Samsung Galaxy S25",
                "offers": {
                    "price": "79990",
                    "priceCurrency": "RUB",
                },
            },
        ],
    }

    html = f"""
    <script type="application/ld+json">
        {json.dumps(product_data)}
    </script>
    """

    products = OzonScraper().parse_html(html)

    assert len(products) == 1
    assert products[0].name == "Samsung Galaxy S25"
    assert products[0].price == Decimal("79990")


def test_parse_metadata_fallback():
    """Проверяем извлечение данных из метатегов."""

    html = """
    <html>
        <head>
            <meta property="og:title"
                  content="Xiaomi Redmi Note 14">
            <meta property="product:price:amount"
                  content="15990">
            <meta property="product:price:currency"
                  content="RUB">
        </head>
        <body></body>
    </html>
    """

    products = WildberriesScraper().parse_html(
        html,
        "https://example.com/product/456"
    )

    assert len(products) == 1

    product = products[0]

    assert product.name == "Xiaomi Redmi Note 14"
    assert product.price == Decimal("15990")
    assert product.currency == "RUB"
    assert product.marketplace == "Wildberries"


def test_parse_invalid_json_ld():
    """Проверяем обработку некорректного JSON-LD."""

    html = """
    <html>
        <script type="application/ld+json">
            {invalid json}
        </script>
    </html>
    """

    products = OzonScraper().parse_html(html)

    assert products == []


def test_parse_empty_html():
    """Проверяем HTML без информации о товаре."""

    products = OzonScraper().parse_html(
        "<html><head></head><body></body></html>"
    )

    assert products == []


def test_parse_product_without_price():
    """Проверяем товар, у которого отсутствует цена."""

    product_data = {
        "@type": "Product",
        "name": "Test Product",
    }

    html = f"""
    <script type="application/ld+json">
        {json.dumps(product_data)}
    </script>
    """

    products = OzonScraper().parse_html(html)

    assert len(products) == 1
    assert products[0].name == "Test Product"
    assert products[0].price is None


def test_parser_service_supports_marketplaces():
    """Проверяем выбор парсера по названию площадки."""

    service = ParserService()

    ozon_products = service.parse_html(
        "ozon",
        '<title>Test Ozon Product</title>'
    )

    wb_products = service.parse_html(
        "wildberries",
        '<title>Test WB Product</title>'
    )

    assert ozon_products[0].marketplace == "Ozon"
    assert wb_products[0].marketplace == "Wildberries"


def test_parser_service_rejects_unknown_marketplace():
    """Проверяем обработку неизвестного маркетплейса."""

    service = ParserService()

    with pytest.raises(ValueError):
        service.parse_html("unknown", "<html></html>")
