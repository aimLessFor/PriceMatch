import asyncio
from decimal import Decimal

from app.schemas.search import BrowserPages
from app.scrapers.base import ParsedProduct
from app.scrapers.browser_catalog import BrowserCatalog
from app.scrapers.catalog import CatalogResult, CollectionOptions
from app.scrapers.ozon import OzonScraper
from app.scrapers.search_input import SearchInputResult, counterpart_query, looks_like_url
from app.scrapers.wildberries import WildberriesScraper
from app.services.offer_matching_service import MatchingSettings, match_offers, validate_price_range


class ParserService:
    def __init__(self, collection_options: CollectionOptions | None = None,
                 matching_settings: MatchingSettings | None = None,
                 browser_pages: BrowserPages | None = None):
        self.collection_options = collection_options
        self.matching_settings = matching_settings
        self.scrapers = {
            "ozon": OzonScraper(collection_options),
            "wildberries": WildberriesScraper(collection_options),
        }
        if browser_pages is not None:
            self.scrapers = {market: BrowserCatalog(scraper, browser_pages)
                             for market, scraper in self.scrapers.items()}

    @staticmethod
    async def _collect(scraper, operation, timeout: int) -> CatalogResult:
        try:
            return await asyncio.wait_for(operation, timeout=timeout)
        except TimeoutError:
            return CatalogResult(scraper.marketplace.lower(), error="Превышено время ожидания площадки.")
        except Exception:
            return CatalogResult(scraper.marketplace.lower(), error="Ошибка сбора данных площадки.")

    async def search(self, query: str, limit: int = 20):
        results = await asyncio.gather(
            *(self._collect(scraper, scraper.search(query, limit), 40)
              for scraper in self.scrapers.values())
        )
        return {result.marketplace: result for result in results}

    async def search_input(
        self, text_or_url: str, limit: int = 20, *,
        min_price: Decimal | None = None, max_price: Decimal | None = None,
    ) -> SearchInputResult:
        value = text_or_url.strip()
        if not value or limit < 1:
            raise ValueError("Введите запрос или ссылку на товар.")
        validate_price_range(min_price, max_price)
        if not looks_like_url(value):
            results = await self.search(value, limit)
            matching = match_offers(
                [item for result in results.values() for item in result.items], value,
                min_price=min_price, max_price=max_price,
                settings=self.matching_settings,
            )
            return SearchInputResult("text", value, results, groups=matching.groups, excluded=matching.excluded)

        scraper = next((scraper for scraper in self.scrapers.values()
                        if scraper.is_allowed_url(value) and scraper.card_id(value)), None)
        if scraper is None:
            raise ValueError("Нужна полная HTTPS-ссылка на карточку Ozon или Wildberries.")
        market = scraper.marketplace.lower()
        original = await self._collect(scraper, scraper.get_product(value), 40)
        result = SearchInputResult("url", value, {market: original})
        if original.error or not original.items:
            result.message = original.error or "Исходная карточка не найдена."
            return result

        result.source = original.items[0]
        result.query = counterpart_query(result.source)
        other = next(s for s in self.scrapers.values() if s is not scraper)
        candidates = await self._collect(other, other.search(result.query, limit), 40)
        result.results[candidates.marketplace] = candidates
        matching = match_offers(
            [result.source, *candidates.items], intent_offer=result.source,
            min_price=min_price, max_price=max_price,
            settings=self.matching_settings,
        )
        result.groups = matching.groups
        result.excluded = matching.excluded
        group = next(group for group in (*result.groups, *result.excluded) if result.source in group.offers)
        if group.status in ("exact", "fuzzy"):
            result.pair = min(
                (item for item in group.offers if item.marketplace != market),
                key=lambda item: (item.price, item.external_id), default=None,
            )
        if candidates.error:
            result.message = candidates.error
        elif result.pair is None:
            result.message = "На другой площадке не найдена подтверждённая пара. " + group.reason
        return result

    def parse_html(
        self,
        marketplace: str,
        html: str,
        page_url: str | None = None,
    ) -> list[ParsedProduct]:
        scraper = self.scrapers.get(marketplace.lower())

        if scraper is None:
            raise ValueError(
                f"Неизвестный маркетплейс: {marketplace}"
            )

        return scraper.parse_html(html, page_url)

    async def fetch_product(
        self,
        marketplace: str,
        url: str,
    ) -> list[ParsedProduct]:
        scraper = self.scrapers.get(marketplace.lower())

        if scraper is None:
            raise ValueError(
                f"Неизвестный маркетплейс: {marketplace}"
            )

        if (self.collection_options or CollectionOptions.from_env()).mode == "live":
            return await scraper.fetch_live_product(url)
        result = await scraper.get_product(url)
        if result.error:
            raise ValueError(result.error)
        return [item.to_parsed_product() for item in result.items]
