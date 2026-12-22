from app.scrapers.base import BaseScraper


class WildberriesScraper(BaseScraper):

    @property
    def marketplace(self) -> str:
        return "Wildberries"