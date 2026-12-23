"""Поиск и загрузка карточек из явно выбранного источника."""
import asyncio
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlencode, urljoin

import httpx
from bs4 import BeautifulSoup
from app.scrapers.browser import RenderingError, render_search

if TYPE_CHECKING:
    from app.scrapers.base import BaseScraper, ParsedProduct


@dataclass
class CatalogOffer:
    marketplace: str
    external_id: str
    title: str
    brand: str | None
    model: str | None
    category: str | None
    gtin: str | None
    attributes: dict
    price: Decimal
    currency: str
    url: str
    observed_at: datetime
    source: str
    run_id: str | None = None

    def to_parsed_product(self) -> "ParsedProduct":
        from app.scrapers.base import ParsedProduct
        return ParsedProduct(
            name=self.title, marketplace=self.marketplace, price=self.price,
            currency=self.currency, brand=self.brand, model=self.model,
            category=self.category, gtin=self.gtin, variant_attributes=self.attributes,
            product_url=self.url, external_id=self.external_id,
            observed_at=self.observed_at, source=self.source, run_id=self.run_id,
        )


@dataclass
class CatalogResult:
    marketplace: str
    items: list[CatalogOffer] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class CollectionOptions:
    mode: str
    cases_dir: str
    case_run: str
    snapshot_dir: str | None

    @classmethod
    def from_env(cls):
        return cls(
            os.getenv("PRICEMATCH_SCRAPER_MODE", "live").strip().lower(),
            os.getenv("PRICEMATCH_CASES_DIR", str(Path.home() / "PriceMatchCases")),
            os.getenv("PRICEMATCH_CASE_RUN", "run1"),
            os.getenv("PRICEMATCH_SNAPSHOT_DIR"),
        )

    def demo_path(self, marketplace: str) -> Path:
        if not self.case_run or Path(self.case_run).name != self.case_run or self.case_run in (".", ".."):
            raise ValueError("Некорректное имя учебного запуска.")
        return Path(self.cases_dir) / self.case_run / (marketplace + ".json")

    def demo_run_ids(self) -> dict[str, str | None]:
        if self.mode != "demo":
            return {}
        result = {}
        for marketplace in ("ozon", "wildberries"):
            try:
                data = json.loads(self.demo_path(marketplace).read_text(encoding="utf-8-sig"))
                run_id = data["run_id"]
                result[marketplace] = run_id if isinstance(run_id, str) else None
            except (OSError, ValueError, KeyError, TypeError):
                result[marketplace] = None
        return result


def _words(text: str) -> set[str]:
    text = text.casefold().replace("ё", "е")
    text = re.sub(
        r"(?<!\d)(\d+)\s*(gb|гб|tb|тб)\b",
        lambda match: match[1] + (" gb" if match[2] in ("gb", "гб") else " tb"),
        text,
    )
    return set(re.findall(r"[^\W_]+", text))


def _matches(query: str, offer: CatalogOffer) -> bool:
    return _words(query) <= _words(" ".join(
        str(value) for value in (offer.title, offer.brand, offer.model, offer.category, offer.gtin,
                                 *offer.attributes.values())
        if value
    ))


def _item_lists(value):
    if isinstance(value, dict):
        types = value.get("@type", [])
        if types == "ItemList" or isinstance(types, list) and "ItemList" in types:
            elements = value.get("itemListElement", [])
            if isinstance(elements, list):
                yield from elements
        for child in value.values():
            yield from _item_lists(child)
    elif isinstance(value, list):
        for child in value:
            yield from _item_lists(child)


def parse_search_html(scraper: "BaseScraper", html: str, page_url: str):
    """Разбираем видимую цену из подтверждённых карточек и JSON-LD ItemList."""
    soup = BeautifulSoup(html, "html.parser")
    yield from _parse_visible_cards(scraper, soup, page_url)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text(), parse_float=Decimal)
        except (ValueError, TypeError):
            continue
        for item in _item_lists(data):
            if not isinstance(item, dict):
                continue
            product = item.get("item") if item.get("@type") == "ListItem" else item
            if not isinstance(product, dict):
                continue
            types = product.get("@type", [])
            if types != "Product" and not (isinstance(types, list) and "Product" in types):
                continue
            url = product.get("url") or item.get("url")
            if not isinstance(url, str):
                continue
            url = urljoin(page_url, url)
            article = scraper.card_id(url)
            if not article or not scraper.is_allowed_url(url):
                continue
            try:
                # Тот же разбор Product, который используется в отдельной карточке.
                parsed = scraper._convert_product(product, url)
                if parsed and parsed.price is not None:
                    yield parsed
            except ValueError:
                continue


def _parse_visible_cards(scraper: "BaseScraper", soup: BeautifulSoup, page_url: str):
    from app.scrapers.base import ParsedProduct

    if scraper.marketplace == "Ozon":
        card_selector = ".tile-root, [data-widget=searchResultsV2] [data-index]"
        link_selector = 'a[href*="/product/"]'
        title_selector = ".tsBody500Medium, .tsBody400Medium, [data-testid=productName]"
        price_selector = ".tsHeadline500Medium, .tsHeadline600Large, [data-testid=price]"
        brand_selector = None
    else:
        card_selector = '[class^="catalogCard--"], [class*=" catalogCard--"], .product-card, [data-nm-id]'
        link_selector = 'a[href*="/catalog/"][href*="/detail.aspx"]'
        title_selector = '[data-testid="productName"], .product-card__name'
        price_selector = 'ins[data-testid="product-card-current-price"], ins.price__lower-price, .product-card__price ins'
        brand_selector = '[data-testid="productBrand"], .product-card__brand'

    for card in soup.select(card_selector):
        links = [urljoin(page_url, link["href"]) for link in card.select(link_selector)]
        if not links or any(not scraper.is_allowed_url(url) or not scraper.card_id(url) for url in links):
            continue
        articles = {scraper.card_id(url) for url in links}
        if len(articles) != 1:
            continue
        titles = {node.get_text(" ", strip=True) for node in card.select(title_selector)} - {""}
        prices = set()
        for node in card.select(price_selector):
            if node.find_parent(["del", "s", "strike"]) or node.name in ("del", "s", "strike"):
                continue
            value = node.get_text(" ", strip=True)
            if re.search(r"(?:₽|руб\.?|RUB)$", value, re.I):
                prices.add(scraper._to_decimal(value))
        if len(titles) != 1 or len(prices) != 1 or None in prices:
            continue
        brands = ({node.get_text(" ", strip=True) for node in card.select(brand_selector)} - {""}
                  if brand_selector else set())
        yield ParsedProduct(
            name=next(iter(titles)), marketplace=scraper.marketplace, price=next(iter(prices)),
            currency="RUB", brand=next(iter(brands)) if len(brands) == 1 else None,
            product_url=links[0], external_id=next(iter(articles)),
        )


class CatalogReader:
    def __init__(self, scraper: "BaseScraper"):
        self.scraper = scraper
        self.marketplace = scraper.marketplace.lower()
        self.options = scraper.collection_options or CollectionOptions.from_env()
        self.mode = self.options.mode

    def _normalized(self, parsed: "ParsedProduct", observed_at: datetime, run_id: str | None = None) -> CatalogOffer:
        url = parsed.product_url or ""
        article = self.scraper.card_id(url)
        if not article or not self.scraper.is_allowed_url(url) or (
            parsed.external_id and parsed.external_id != article
        ):
            raise ValueError("Артикул и ссылка не соответствуют карточке.")
        price = self.scraper._to_decimal(parsed.price)
        if price is None or str(parsed.currency).strip().upper() != "RUB":
            raise ValueError("Отсутствует корректная цена в рублях.")
        if not parsed.name or not parsed.name.strip():
            raise ValueError("Отсутствует название товара.")
        if parsed.gtin is not None and (not isinstance(parsed.gtin, str) or len(parsed.gtin) > 14):
            raise ValueError("GTIN должен быть строкой.")
        if parsed.variant_attributes is not None and not isinstance(parsed.variant_attributes, dict):
            raise ValueError("Признаки варианта должны быть объектом.")
        return CatalogOffer(
            self.marketplace, article, parsed.name, parsed.brand, parsed.model, parsed.category,
            parsed.gtin, parsed.variant_attributes or {}, price, "RUB", url,
            observed_at.astimezone(timezone.utc), self.mode, run_id,
        )

    def _demo(self):
        from app.scrapers.base import ParsedProduct
        file = self.options.demo_path(self.marketplace)
        data = json.loads(file.read_text(encoding="utf-8-sig"), parse_float=Decimal)
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ValueError("Некорректный формат учебного снимка.")
        if not isinstance(data.get("run_id"), str) or not data["run_id"].strip():
            raise ValueError("В учебном снимке отсутствует ID запуска.")
        observed_at = datetime.fromisoformat(data["observed_at"])
        if observed_at.utcoffset() is None:
            raise ValueError("В учебном снимке отсутствует часовой пояс.")
        for item in data["items"]:
            if not isinstance(item, dict) or item.get("marketplace") != self.marketplace:
                continue
            try:
                parsed = ParsedProduct(
                    name=item["title"], marketplace=self.marketplace, price=item["price"],
                    currency=item["currency"], brand=item.get("brand"), model=item.get("model"),
                    category=item.get("category"), gtin=item.get("gtin"),
                    variant_attributes=item.get("attributes"), product_url=item["url"],
                    external_id=item["external_id"],
                )
                yield self._normalized(parsed, observed_at, data["run_id"])
            except (ValueError, KeyError, TypeError):
                continue

    def _snapshot(self, name: str):
        directory = self.options.snapshot_dir
        if not directory:
            raise ValueError("Укажи папку HTML-снимков PRICEMATCH_SNAPSHOT_DIR.")
        file = Path(directory) / f"{self.marketplace}-{name}.html"
        return file.read_text(encoding="utf-8-sig"), datetime.fromtimestamp(file.stat().st_mtime, timezone.utc)

    def _search_url(self, query: str) -> str:
        if self.marketplace == "ozon":
            return "https://www.ozon.ru/search/?" + urlencode({"text": query})
        return "https://www.wildberries.ru/catalog/0/search.aspx?" + urlencode({"search": query})

    async def search(self, query: str, limit: int = 20) -> CatalogResult:
        try:
            if not _words(query) or limit < 1:
                raise ValueError("Введите запрос и положительный лимит.")
            if self.mode == "demo":
                items = self._demo()
            else:
                url = self._search_url(query)
                if self.mode == "snapshot":
                    html, observed_at = self._snapshot("search")
                elif self.mode == "live":
                    url, html = await asyncio.wait_for(self.scraper.fetch_document(url), timeout=20)
                    observed_at = datetime.now(timezone.utc)
                else:
                    raise ValueError("Неизвестный режим сбора.")
                items = []
                products = list(parse_search_html(self.scraper, html, url))
                if self.mode == "live" and not products and "<script" in html.lower():
                    products = await asyncio.wait_for(
                        asyncio.to_thread(render_search, self.scraper, url, html), timeout=18,
                    )
                    observed_at = datetime.now(timezone.utc)
                for parsed in products:
                    try:
                        items.append(self._normalized(parsed, observed_at))
                    except (ValueError, TypeError):
                        continue
                if not items:
                    raise ValueError("В HTML не найден ItemList с доступными карточками и ценами.")
            result = {}
            for item in items:
                if self.mode == "live" or _matches(query, item):
                    result.setdefault(item.external_id, item)
                if len(result) >= min(limit, 20):
                    break
            return CatalogResult(self.marketplace, list(result.values()))
        except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError, TimeoutError, RenderingError) as exc:
            return self._failure(exc)

    async def get_product(self, url: str) -> CatalogResult:
        try:
            article = self.scraper.card_id(url)
            if not article or not self.scraper.is_allowed_url(url):
                raise ValueError("Нужна корректная ссылка на карточку выбранной площадки.")
            if self.mode == "demo":
                item = next((item for item in self._demo() if item.external_id == article), None)
                if item is None:
                    raise ValueError("Товар отсутствует в учебном снимке.")
                return CatalogResult(self.marketplace, [item])
            if self.mode == "snapshot":
                html, observed_at = self._snapshot(article)
                products = self.scraper.parse_html(html, url)
            elif self.mode == "live":
                products = await asyncio.wait_for(self.scraper.fetch_live_product(url), timeout=35)
                observed_at = datetime.now(timezone.utc)
            else:
                raise ValueError("Неизвестный режим сбора.")
            if len(products) != 1:
                raise ValueError("Не найдена единственная карточка товара.")
            return CatalogResult(self.marketplace, [self._normalized(products[0], observed_at)])
        except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError, TimeoutError, RenderingError) as exc:
            return self._failure(exc)

    def _failure(self, exc: Exception) -> CatalogResult:
        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            if code in (401, 403, 429, 498):
                message = (f"Маркетплейс отклонил автоматический запрос (HTTP {code}). "
                           "Для проверки разбора можно использовать локальный HTML-снимок.")
            else:
                message = f"Маркетплейс вернул HTTP {code}."
        elif isinstance(exc, (httpx.RequestError, TimeoutError)):
            message = "Ошибка соединения или превышено время ожидания."
        elif isinstance(exc, OSError):
            message = "Не удалось прочитать локальный снимок."
        else:
            message = str(exc)
        return CatalogResult(self.marketplace, error=message)
