"""Разбор структурированных данных из обычной вкладки браузера без сетевых запросов."""
from datetime import datetime, timezone
import re
from urllib.parse import parse_qs, unquote, urlparse

from app.schemas.search import BrowserPage, BrowserPages
from app.scrapers.catalog import CatalogReader, CatalogResult, parse_search_html

BROWSER_PARSER_VERSION = "1.2.4"


class BrowserCatalog:
    def __init__(self, scraper, pages: BrowserPages):
        self.scraper = scraper
        self.reader = CatalogReader(scraper)
        self.pages = pages
        self.marketplace = scraper.marketplace
        self.is_allowed_url = scraper.is_allowed_url
        self.card_id = scraper.card_id

    def _parse(self, page: BrowserPage | None, expected_url: str, *, search: bool, limit: int):
        market = self.marketplace.lower()
        if page is None:
            return CatalogResult(market, error="Браузер не передал данные площадки.")
        if page.error:
            return CatalogResult(market, error=page.error)
        if not self.is_allowed_url(page.url):
            return CatalogResult(market, error="Недопустимый адрес страницы браузера.")
        if search:
            if not self._matches_search_url(page.url, expected_url):
                return CatalogResult(market, error="Браузер вернул страницу другого поиска.")
        elif not self.card_id(expected_url) or self.card_id(page.url) != self.card_id(expected_url):
            return CatalogResult(market, error="Браузер вернул другую карточку товара.")
        try:
            products = (list(parse_search_html(self.scraper, page.html, page.url)) if search
                        else self.scraper.parse_html(page.html, page.url))
            if search:
                for card in page.cards:
                    if card.error or not self.is_allowed_url(card.url) or not self.card_id(card.url):
                        continue
                    try:
                        parsed = self.scraper.parse_html(card.html, card.url)
                    except (ValueError, TypeError, RecursionError):
                        continue
                    if len(parsed) == 1:
                        products.extend(parsed)
            if not search and len(products) != 1:
                raise ValueError("Не найдена единственная карточка товара.")
            items = {}
            observed_at = datetime.now(timezone.utc)
            for product in products:
                try:
                    item = self.reader._normalized(product, observed_at)
                except (ValueError, TypeError):
                    continue
                items.setdefault(item.external_id, item)
                if len(items) >= limit:
                    break
            if not items:
                raise ValueError("В браузере нет распознаваемых товарных данных с ценами. Нужен обезличенный образец страницы.")
            return CatalogResult(market, list(items.values()))
        except (ValueError, TypeError, RecursionError) as exc:
            return CatalogResult(market, error=str(exc))

    async def search(self, query: str, limit: int = 20):
        return self._parse(getattr(self.pages, self.marketplace.lower()), self.reader._search_url(query),
                           search=True, limit=limit)

    async def get_product(self, url: str):
        return self._parse(self.pages.product, url, search=False, limit=1)

    def _matches_search_url(self, url: str, expected_url: str) -> bool:
        key = "text" if self.marketplace == "Ozon" else "search"
        requested = parse_qs(urlparse(expected_url).query).get(key)
        parsed = urlparse(url)
        query = parse_qs(parsed.query, keep_blank_values=True).get(key)
        if self.scraper.is_search_url(url):
            return query == requested
        if self.marketplace != "Ozon" or not requested or len(requested) != 1:
            return False
        # A predicted Ozon category may include a brand segment and preserve the search text.
        if re.fullmatch(r"/category/[a-z0-9-]+-\d+/[a-z0-9-]+-\d+/?", parsed.path):
            return query == requested
        category = re.fullmatch(r"/category/([^/]+)/?", parsed.path)
        if not category:
            return False
        if query is not None:
            return query == requested
        slug = re.sub(r"[\W_]+", "-", requested[0].lower().strip()).strip("-")
        actual = unquote(category[1]).lower()
        return bool(slug and (actual == slug or re.fullmatch(re.escape(slug) + r"-\d+", actual)))
