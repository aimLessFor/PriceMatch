from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
import json

import httpx
from bs4 import BeautifulSoup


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


class BaseScraper(ABC):
    """Базовый класс для парсеров маркетплейсов."""

    timeout = 20.0

    @property
    @abstractmethod
    def marketplace(self) -> str:
        pass

    async def fetch_html(self, url: str) -> str:
        from urllib.parse import urlparse, urljoin

        allowed_domains = (
            "ozon.ru",
            "wildberries.ru",
        )

        def is_allowed_url(candidate: str) -> bool:
            parsed = urlparse(candidate)

            if parsed.scheme != "https" or not parsed.hostname:
                return False

            if parsed.username or parsed.password:
                return False

            hostname = parsed.hostname.lower()

            return any(
                hostname == domain or hostname.endswith("." + domain)
                for domain in allowed_domains
            )

        if not is_allowed_url(url):
            raise ValueError("Недопустимый адрес маркетплейса.")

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

                    if not is_allowed_url(next_url):
                        raise ValueError(
                            "Маркетплейс перенаправил на недопустимый адрес."
                        )

                    current_url = next_url
                    continue

                response.raise_for_status()
                return response.text

            raise ValueError(
                "Превышено допустимое количество перенаправлений."
            )

    def parse_html(self, html: str, page_url: str | None = None) -> list[ParsedProduct]:
        """Извлекает данные о товарах из HTML."""

        soup = BeautifulSoup(html, "html.parser")
        products = []

        # Сначала пробуем найти структурированные данные Schema.org.
        for script in soup.find_all("script", type="application/ld+json"):
            raw_json = script.string or script.get_text()

            try:
                data = json.loads(raw_json)
            except (json.JSONDecodeError, TypeError):
                continue

            for item in self._find_product_objects(data):
                product = self._convert_product(item, page_url)

                if product:
                    products.append(product)

        # Если JSON-LD отсутствует, используем метатеги страницы.
        if not products:
            product = self._parse_metadata(soup, page_url)

            if product:
                products.append(product)

        return products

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
            offers = offers[0] if offers else {}

        price = self._to_decimal(offers.get("price"))
        currency = offers.get("priceCurrency", "RUB")

        brand = data.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")

        category = data.get("category")

        return ParsedProduct(
            name=str(name).strip(),
            marketplace=self.marketplace,
            price=price,
            currency=currency,
            brand=brand,
            category=category if isinstance(category, str) else None,
            product_url=page_url,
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

        price_tag = (
            soup.find("meta", property="product:price:amount")
            or soup.find("meta", attrs={"itemprop": "price"})
        )

        price = self._to_decimal(
            price_tag.get("content") if price_tag else None
        )

        currency_tag = soup.find(
            "meta", property="product:price:currency"
        )
        currency = (
            currency_tag.get("content")
            if currency_tag
            else "RUB"
        )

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

        try:
            normalized = str(value).replace(",", ".").strip()
            return Decimal(normalized)
        except (InvalidOperation, ValueError):
            return None