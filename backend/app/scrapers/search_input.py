"""Единый ввод для поиска по словам или исходной карточке."""
import re
from dataclasses import dataclass, field

from app.scrapers.catalog import CatalogOffer, CatalogResult, _words
from app.services.offer_matching_service import MatchGroup, capacity_tokens


@dataclass
class SearchInputResult:
    kind: str
    query: str
    results: dict[str, CatalogResult] = field(default_factory=dict)
    source: CatalogOffer | None = None
    pair: CatalogOffer | None = None
    message: str | None = None
    groups: list[MatchGroup] = field(default_factory=list)
    excluded: list[MatchGroup] = field(default_factory=list)


def looks_like_url(value: str) -> bool:
    # Ссылки без HTTPS тоже распознаём, чтобы вернуть ошибку пользователю.
    return bool(re.match(
        r"^(?:[a-z][a-z0-9+.-]*:|//|www\.|[^\s/]+\.[a-z]{2,}(?:/|$))",
        value, re.I,
    ))


def counterpart_query(offer: CatalogOffer) -> str:
    parts = [offer.model or offer.title]
    if offer.brand and not _words(offer.brand) <= _words(parts[0]):
        parts.insert(0, offer.brand)
    parts.extend(
        str(value) for value in offer.attributes.values()
        if isinstance(value, (str, int)) and not isinstance(value, bool) and value
    )
    existing = _words(" ".join(parts))
    parts.extend(t for t in sorted(capacity_tokens(offer.title)) if not _words(t) <= existing)
    return " ".join(parts)


