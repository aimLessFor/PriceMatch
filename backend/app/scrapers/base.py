from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, TYPE_CHECKING
import json
import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

if TYPE_CHECKING:
    from app.scrapers.catalog import CollectionOptions


@dataclass
class ParsedProduct:
    """Унифицированные данные о товаре, полученные из HTML."""

    name: str
    marketplace: str
    price: Decimal | None = None
    currency: str = "RUB"
    brand: str | None = None
    category: str | None = None
    product_url: str | None = None
    external_id: str | None = None
    model: str | None = None
    gtin: str | None = None
    variant_attributes: dict | None = None
    observed_at: datetime | None = None
    source: str = "live"
    run_id: str | None = None


class BaseScraper(ABC):
    """Базовый класс для парсеров маркетплейсов."""

    timeout = 20.0

    def __init__(self, collection_options: "CollectionOptions | None" = None):
        self.collection_options = collection_options

    @property
    @abstractmethod
    def marketplace(self) -> str:
        pass

    async def search(self, query: str, limit: int = 20):
        from app.scrapers.catalog import CatalogReader
        return await CatalogReader(self).search(query, limit)

    async def get_product(self, url: str):
        from app.scrapers.catalog import CatalogReader
        return await CatalogReader(self).get_product(url)

    async def fetch_live_product(self, url: str) -> list[ParsedProduct]:
        import asyncio
        from app.scrapers.browser import render_product

        if not self.card_id(url):
            raise ValueError("Нужна полная ссылка на карточку товара с артикулом.")
        final_url, html = await self.fetch_document(url)
        products = self.parse_html(html, url)
        if any(product.price is not None for product in products) or "<script" not in html.lower():
            return products
        return await asyncio.to_thread(render_product, self, final_url, html, url)

    def is_allowed_url(self, url: str) -> bool:
        try:
            parsed = urlparse(url)
            port = parsed.port
        except ValueError:
            return False
        domain = self.marketplace.lower() + ".ru"
        host = parsed.hostname or ""
        return (
            parsed.scheme == "https"
            and parsed.username is None and parsed.password is None
            and port in (443, None)
            and "\\" not in url
            and not any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in url)
            and (host == domain or host.endswith("." + domain))
        )

    def is_search_url(self, url: str) -> bool:
        path = urlparse(url).path
        if self.marketplace == "Ozon":
            return path in ("/search", "/search/")
        return path == "/catalog/0/search.aspx"

    async def fetch_html(self, url: str) -> str:
        _, html = await self.fetch_document(url)
        return html

    async def fetch_document(self, url: str) -> tuple[str, str]:
        if not self.is_allowed_url(url):
            raise ValueError("Недопустимый адрес маркетплейса.")
        original_id = self.card_id(url)
        if original_id is None and not self.is_search_url(url):
            raise ValueError("Недопустимый путь страницы маркетплейса.")

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            )
        }

        async with httpx.AsyncClient(
                headers=headers,
                timeout=self.timeout,
                follow_redirects=False,
        ) as client:

            current_url = url

            for _ in range(5):
                response = await client.get(current_url)

                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")

                    if not location:
                        raise ValueError(
                            "Маркетплейс вернул перенаправление без адреса."
                        )

                    next_url = urljoin(current_url, location)

                    if not self.is_allowed_url(next_url):
                        raise ValueError(
                            "Маркетплейс перенаправил на недопустимый адрес."
                        )

                    if original_id and self.card_id(next_url) != original_id:
                        raise ValueError("Перенаправление ведёт на другую карточку.")
                    if original_id is None and not self.is_search_url(next_url):
                        raise ValueError("Перенаправление ведёт за пределы поиска.")
                    current_url = next_url
                    continue

                response.raise_for_status()
                return current_url, response.text

            raise ValueError(
                "Превышено допустимое количество перенаправлений."
            )

    def card_id(self, url: str) -> str | None:
        path = urlparse(url).path
        pattern = (r"^/product/(?:[^/]+-)?([0-9]+)/?$" if self.marketplace == "Ozon"
                   else r"^/catalog/([0-9]+)(?:/detail[.]aspx)?/?$")
        match = re.fullmatch(pattern, path, re.I)
        return match.group(1) if match else None

    def parse_html(self, html: str, page_url: str | None = None) -> list[ParsedProduct]:
        soup = BeautifulSoup(html, "html.parser")
        items = []
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                items.extend(self._find_product_objects(json.loads(script.string or script.get_text())))
            except (ValueError, TypeError, RecursionError):
                continue

        target = self.card_id(page_url) if page_url else None
        if items and target:
            exact = []
            for item in items:
                url = item.get("url")
                if isinstance(url, str) and self.card_id(url):
                    if self.card_id(url) == target:
                        exact.append(item)
                elif str(item.get("sku")) == target:
                    exact.append(item)
            if exact:
                items = exact
            elif len(items) > 1 or items[0].get("url") or items[0].get("sku"):
                raise ValueError("Не удалось подтвердить артикул основной карточки.")
        if page_url and len(items) > 1:
            raise ValueError("Найдено несколько товаров. Уточните ссылку.")
        if not items:
            meta = self._parse_metadata(soup, page_url)
            return [meta] if meta else []
        results = []
        for item in items:
            product = self._convert_product(item, page_url)
            if not product:
                continue
            if product.price is None and len(items) == 1:
                meta = self._parse_metadata(soup, page_url)
                if meta and meta.name.casefold() == product.name.casefold():
                    product.price = meta.price
                    product.currency = meta.currency
            results.append(product)
        return results

    def _find_product_objects(self, data: Any) -> list[dict]:
        """Рекурсивно ищет объекты Product в JSON-LD."""

        found = []

        if isinstance(data, list):
            for item in data:
                found.extend(self._find_product_objects(item))

        elif isinstance(data, dict):
            item_type = data.get("@type")

            if item_type == "Product" or (
                isinstance(item_type, list) and "Product" in item_type
            ):
                found.append(data)

            for value in data.values():
                if isinstance(value, (dict, list)):
                    found.extend(self._find_product_objects(value))

        return found

    def _convert_product(
        self,
        data: dict,
        page_url: str | None,
    ) -> ParsedProduct | None:
        name = data.get("name")

        if not name:
            return None

        offers = data.get("offers", {})
        if isinstance(offers, list):
            if len(offers) > 1:
                raise ValueError("На странице несколько вариантов предложения.")
            offers = offers[0] if offers else {}
        if not isinstance(offers, dict):
            offers = {}
        if str(offers.get("availability", "")).split("/")[-1].lower() in {
            "outofstock", "soldout", "discontinued"
        }:
            raise ValueError("Товар недоступен. Цена не обновлена.")

        price = self._to_decimal(offers.get("price"))
        # У диапазона цен нельзя достоверно определить конкретную цену.
        if price is None and offers.get("price") is None:
            low = self._to_decimal(offers.get("lowPrice"))
            if low is not None and low == self._to_decimal(offers.get("highPrice")):
                price = low
        currency = offers.get("priceCurrency", "RUB")

        brand = data.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")

        category = data.get("category")
        model = data.get("model")
        gtin = next(
            (data[key] for key in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14")
             if isinstance(data.get(key), str)),
            None,
        )
        variants = {
            key: data[key] for key in ("color", "size", "material")
            if isinstance(data.get(key), str)
        }

        return ParsedProduct(
            name=str(name).strip(),
            marketplace=self.marketplace,
            price=price,
            currency=currency,
            brand=brand if isinstance(brand, str) else None,
            category=category if isinstance(category, str) else None,
            product_url=page_url,
            model=model if isinstance(model, str) else None,
            gtin=gtin,
            variant_attributes=variants or None,
        )

    def _parse_metadata(
        self,
        soup: BeautifulSoup,
        page_url: str | None,
    ) -> ParsedProduct | None:
        title_tag = soup.find("meta", property="og:title")
        if not title_tag:
            title_tag = soup.find("meta", attrs={"name": "title"})

        name = title_tag.get("content") if title_tag else None

        if not name and soup.title:
            name = soup.title.get_text(strip=True)

        if not name:
            return None

        price_tags = soup.select('meta[property="product:price:amount"], meta[itemprop="price"]')
        prices = {self._to_decimal(tag.get("content")) for tag in price_tags}
        if len(prices) > 1:
            raise ValueError("В метатегах указаны разные цены товара.")
        price = next(iter(prices), None)

        currency_tags = soup.select('meta[property="product:price:currency"], meta[itemprop="priceCurrency"]')
        currencies = {str(tag.get("content", "")).strip().upper() for tag in currency_tags}
        if len(currencies) > 1:
            raise ValueError("В метатегах указаны разные валюты товара.")
        currency = next(iter(currencies), "RUB")

        return ParsedProduct(
            name=name.strip(),
            marketplace=self.marketplace,
            price=price,
            currency=currency,
            product_url=page_url,
        )

    @staticmethod
    def _to_decimal(value: Any) -> Decimal | None:
        if value is None:
            return None

        raw = str(value).strip()
        match = re.fullmatch(
            r"([0-9]{1,10}|[0-9]{1,3}(?:[ \u00a0\u2009\u202f][0-9]{3}){1,3})"
            r"([.,][0-9]{1,2})?(?:\s*(?:₽|руб[.]?|RUB))?", raw, re.I
        )
        if not match:
            return None
        amount = Decimal("".join(match[1].split()) + (match[2] or "").replace(",", "."))
        return amount if 0 < amount < 10**10 else None
