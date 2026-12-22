from app.scrapers.base import BaseScraper


class OzonScraper(BaseScraper):

    @property
    def marketplace(self) -> str:
        return "Ozon"