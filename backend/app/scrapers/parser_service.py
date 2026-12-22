from app.scrapers.base import ParsedProduct
from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper


class ParserService:
    def __init__(self):
        self.scrapers = {
            "ozon": OzonScraper(),
            "wildberries": WildberriesScraper(),
        }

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

        html = await scraper.fetch_html(url)

        return scraper.parse_html(html, url)