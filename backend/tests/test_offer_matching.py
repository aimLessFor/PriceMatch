from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.scrapers.catalog import CatalogOffer
from app.services.offer_matching_service import (
    MatchingSettings, compare_offers, match_offers, normalize_gtin,
)


def offer(marketplace="ozon", external_id="1", **changes):
    source = CatalogOffer(
        marketplace=marketplace, external_id=external_id,
        title="Acme Z1 робот-пылесос", brand="Acme", model="Z1", category="vacuum",
        gtin=None, attributes={}, price=Decimal("10000"), currency="RUB",
        url=f"https://example.test/{external_id}", observed_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
        source="demo",
    )
    return replace(source, **changes)


@pytest.mark.parametrize("value, expected", [
    ("96385074", "00000096385074"),
    ("036000291452", "00036000291452"),
    ("4006381333931", "04006381333931"),
    ("04006381333931", "04006381333931"),
    ("4006381333932", None),
    ("12345", None),
    ("400638133393x", None),
    ("00000000", None),
    (4006381333931, None),
])
def test_gtin(value, expected):
    assert normalize_gtin(value) == expected


def test_exact_gtin_format_and_invalid_checksum_fallback():
    left = offer(gtin="4006381333931")
    right = offer("wildberries", "2", gtin="04006381333931")
    exact = compare_offers(left, right, MatchingSettings())
    assert (exact.status, exact.match_method, exact.score) == ("exact", "gtin", 100)
    invalid = compare_offers(replace(left, gtin="4006381333932"),
                             replace(right, gtin="4006381333932"), MatchingSettings())
    assert invalid.status == "fuzzy" and invalid.match_method == "rapidfuzz"
    assert "Некорректный GTIN" in invalid.reason


@pytest.mark.parametrize("changes", [
    {"category": "phone"},
    {"brand": "Other"},
    {"model": "Z10"},
    {"gtin": "036000291452"},
    {"attributes": {"color": "black"}},
    {"source": "live"},
])
def test_conflicting_identifiers_are_rejected(changes):
    left = offer(gtin="4006381333931", attributes={"color": "white"})
    right = replace(offer("wildberries", "2", gtin="04006381333931", attributes={"color": "white"}), **changes)
    assert compare_offers(left, right, MatchingSettings()).status == "unmatched"


@pytest.mark.parametrize("title, other_title", [
    ("Acme Z1 128 GB", "Acme Z1 256GB"),
    ("Acme Z1 белый", "Acme Z1 black"),
    ("Acme Z1 Plus", "Acme Z1 Pro"),
    ("Acme Z1 1 шт", "Acme Z1 2 шт"),
])
def test_significant_title_variants_are_rejected(title, other_title):
    left = offer(title=title)
    right = offer("wildberries", "2", title=other_title)
    assert compare_offers(left, right, MatchingSettings()).status == "unmatched"


def test_model_confirmation_and_threshold(monkeypatch):
    left = offer()
    right = offer("wildberries", "2", title="Робот пылесос Acme Z1")
    assert compare_offers(left, right, MatchingSettings()).status == "fuzzy"
    assert compare_offers(left, replace(right, model=None), MatchingSettings()).status == "uncertain"
    assert compare_offers(left, replace(right, attributes={"color": "black"}), MatchingSettings()).status == "uncertain"
    monkeypatch.setenv("PRICEMATCH_MATCH_FUZZY_THRESHOLD", "100")
    monkeypatch.setenv("PRICEMATCH_MATCH_MIN_GAP", "7")
    config = MatchingSettings()
    assert config.min_gap == 7
    assert compare_offers(left, right, config).status == "unmatched"


def test_different_variants_gap_and_reciprocal_choice():
    left = offer(title="Acme Z1 robot vacuum")
    first = offer("wildberries", "2", gtin="4006381333931", title=left.title)
    close = offer("wildberries", "3", gtin="036000291452", title="Acme Z1 robot vacuu")
    ambiguous = match_offers([left, first, close], "robot vacuum")
    assert all(group.status == "uncertain" for group in ambiguous.groups)
    assert any("близкие" in group.reason for group in ambiguous.groups)
    resolved = match_offers([left, first, close], "robot vacuum", settings=MatchingSettings(min_gap=1))
    pairs = [group for group in resolved.groups if group.status == "fuzzy"]
    assert len(pairs) == 1
    assert {item.external_id for item in pairs[0].offers} == {"1", "2"}
    assert sum(len(group.offers) for group in resolved.groups) == 3


def test_duplicate_listings_form_one_group_without_false_gap():
    left = offer(gtin="4006381333931")
    first = offer("wildberries", "2", gtin="04006381333931")
    duplicate = replace(first, external_id="3", price=Decimal("8000"), brand=None)
    result = match_offers([left, first, duplicate, first], "робот-пылесос")
    assert len(result.groups) == 1
    assert result.groups[0].status == "exact"
    assert {item.external_id for item in result.groups[0].offers} == {"1", "2", "3"}


def test_accessories_follow_query_intent_and_price_bounds():
    device = offer()
    pair = offer("wildberries", "2", price=Decimal("9000"))
    accessory = offer(external_id="3", category="accessory", model="Z1-F", title="Фильтр для Acme Z1",
                      price=Decimal("500"))
    accessory_pair = replace(accessory, marketplace="wildberries", external_id="4")
    result = match_offers([device, pair, accessory, accessory_pair], "робот-пылесос",
                          min_price=Decimal("9500"), max_price=Decimal("11000"))
    assert len(result.excluded) == 3
    assert len(result.groups) == 1 and result.groups[0].status == "unmatched"
    result = match_offers([device, pair, accessory, accessory_pair], "фильтр для робота-пылесоса")
    assert len(result.excluded) == 2
    assert len(result.groups) == 1 and result.groups[0].status == "fuzzy"
    with pytest.raises(ValueError):
        match_offers([device], min_price=Decimal("100"), max_price=Decimal("1"))
