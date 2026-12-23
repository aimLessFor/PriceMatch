"""Сопоставление нормализованных предложений без изменения каталога."""
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from rapidfuzz import fuzz

from app.scrapers.catalog import CatalogOffer


class MatchingSettings(BaseSettings):
    fuzzy_threshold: float = Field(default=85, ge=0, le=100)
    min_gap: float = Field(default=5, ge=0, le=100)
    model_config = SettingsConfigDict(env_prefix="PRICEMATCH_MATCH_")


MatchStatus = Literal["exact", "fuzzy", "uncertain", "unmatched"]
MatchMethod = Literal["gtin", "rapidfuzz", "title", "none"]


@dataclass
class MatchDecision:
    status: MatchStatus
    match_method: MatchMethod
    score: float
    reason: str


@dataclass
class MatchGroup(MatchDecision):
    offers: list[CatalogOffer] = field(default_factory=list)


@dataclass
class MatchingResult:
    groups: list[MatchGroup] = field(default_factory=list)
    excluded: list[MatchGroup] = field(default_factory=list)


def normalize_gtin(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if len(value) not in (8, 12, 13, 14) or not re.fullmatch(r"[0-9]+", value) or not value.strip("0"):
        return None
    total = sum(int(digit) * (3 if index % 2 == 0 else 1)
                for index, digit in enumerate(reversed(value[:-1])))
    if (10 - total % 10) % 10 != int(value[-1]):
        return None
    return value.zfill(14)


def capacity_tokens(title: str) -> set[str]:
    return {
        f"{amount} {'GB' if unit.casefold() in ('gb', 'гб') else 'TB'}"
        for amount, unit in re.findall(r"(?<!\d)(\d+)\s*(GB|ГБ|TB|ТБ)\b", title, re.I)
    }


def normalized(value: object) -> str:
    text = str(value).casefold().replace("ё", "е")
    text = re.sub(r"(?<!\d)(\d+)\s*(gb|гб|tb|тб)\b",
                  lambda m: m[1] + (" gb" if m[2] in ("gb", "гб") else " tb"), text)
    return " ".join(re.findall(r"[^\W_]+", text))


_CATEGORY_ALIASES = {
    "пылесосы": "vacuum", "роботы пылесосы": "vacuum", "робот пылесос": "vacuum",
    "robot vacuum": "vacuum", "смартфоны": "phone", "смартфон": "phone",
    "телефоны": "phone", "mobile phone": "phone",
    "аксессуары": "accessory", "accessories": "accessory", "запчасти": "accessory",
}
_ACCESSORY = re.compile(
    r"\b(?:аксессуар\w*|запчаст\w*|чехол\w*|чехл\w*|щетк\w*|фильтр\w*|насадк\w*|"
    r"мешок\w*|кабел\w*|accessor\w*|case|cover|brush|filter|replacement|spare)\b"
)
_COLORS = {
    "black": r"black|черн(?:ый|ая|ое|ые|ого|ой)?",
    "white": r"white|бел(?:ый|ая|ое|ые|ого|ой)?",
    "red": r"red|красн(?:ый|ая|ое|ые)?",
    "blue": r"blue|син(?:ий|яя|ее|ие)?|голуб(?:ой|ая|ое)?",
    "green": r"green|зелен(?:ый|ая|ое|ые)?",
    "gray": r"gr[ae]y|сер(?:ый|ая|ое|ые)?",
    "pink": r"pink|розов(?:ый|ая|ое|ые)?",
}
_ATTRIBUTE_ALIASES = {
    "цвет": "color", "colour": "color", "память": "storage", "storage capacity": "storage",
    "объем памяти": "storage", "встроенная память": "storage", "оперативная память": "ram",
    "размер": "size", "количество в упаковке": "pack", "pack size": "pack",
    "версия": "version",
}


def _category(offer: CatalogOffer) -> str:
    value = normalized(offer.category) if offer.category else ""
    return _CATEGORY_ALIASES.get(value, value)


def _accessory_intent(text: str) -> bool:
    text = normalized(text)
    match = _ACCESSORY.search(text)
    return bool(match and (
        len(text[:match.start()].split()) <= 1
        or re.search(r"\b(?:для|for)\b", text[match.end():])
        or text.startswith(("для ", "for "))
    ))


def _is_accessory(offer: CatalogOffer) -> bool:
    return bool(_ACCESSORY.search(_category(offer))) or _accessory_intent(offer.title)


def _colors(text: str) -> set[str]:
    return {color for color, pattern in _COLORS.items() if re.search(rf"\b(?:{pattern})\b", text)}


def _variants(offer: CatalogOffer) -> dict[str, tuple[str, ...]]:
    variants: dict[str, set[str]] = {}
    for key, raw in offer.attributes.items():
        if raw is None or raw == "":
            continue
        key = normalized(key)
        key = _ATTRIBUTE_ALIASES.get(key, key)
        value = normalized(raw)
        if not value:
            continue
        values = _colors(value) if key == "color" else set()
        variants.setdefault(key, set()).update(values or {value})
    capacities = {normalized(value) for value in capacity_tokens(offer.title)}
    if len(capacities) == 1:
        variants.setdefault("storage", set()).update(capacities)
    elif capacities:
        variants["title memory sizes"] = capacities
    title = normalized(offer.title)
    colors = _colors(title)
    if colors:
        variants.setdefault("color", set()).update(colors)
    packs = re.findall(r"\b(\d+)\s*(?:шт|pcs|pieces)\b", title)
    if packs:
        variants.setdefault("pack", set()).update(packs)
    sizes = re.findall(r"\b(?:размер|size)\s+([0-9]+|xxs|xs|s|m|l|xl|xxl|xxxl)\b", title)
    if sizes:
        variants.setdefault("size", set()).update(sizes)
    editions = re.findall(r"\b(?:pro|plus|max|ultra|mini|lite|gen\s*\d+)\b", title)
    if editions:
        variants.setdefault("edition", set()).update(editions)
    return {key: tuple(sorted(values)) for key, values in variants.items()}


def _model(offer: CatalogOffer) -> str:
    model = normalized(offer.model) if offer.model else ""
    brand = normalized(offer.brand) if offer.brand else ""
    if brand and model.startswith(brand + " "):
        return model[len(brand) + 1:]
    return model


def _reject(reason: str) -> MatchDecision:
    return MatchDecision("unmatched", "none", 0, reason)


def compare_offers(left: CatalogOffer, right: CatalogOffer, settings: MatchingSettings) -> MatchDecision:
    """Проверка двух карточек с объяснимой оценкой."""
    if left.source != right.source:
        return _reject("Источники данных различаются.")
    if _is_accessory(left) != _is_accessory(right):
        return _reject("Аксессуар и основной товар.")
    for label, a, b in (
        ("категория", _category(left), _category(right)),
        ("бренд", normalized(left.brand) if left.brand else "", normalized(right.brand) if right.brand else ""),
        ("модель", _model(left), _model(right)),
    ):
        if a and b and a != b:
            return _reject(f"Противоречие: {label}.")

    gtin_left, gtin_right = normalize_gtin(left.gtin), normalize_gtin(right.gtin)
    if gtin_left and gtin_right and gtin_left != gtin_right:
        return _reject("Разные действительные GTIN.")
    a, b = _variants(left), _variants(right)
    if any(a[key] != b[key] for key in a.keys() & b.keys()):
        return _reject("Противоречие в признаках варианта.")
    if any(len(values) > 1 for key, values in (*a.items(), *b.items())
           if key in ("color", "storage", "pack", "size")):
        return MatchDecision("uncertain", "none", 0, "В самой карточке указаны разные варианты.")
    if gtin_left and gtin_left == gtin_right:
        return MatchDecision("exact", "gtin", 100, "Совпадает действительный GTIN, противоречий нет.")

    # В выдаче часто есть только название, а модель не размечена отдельно.
    # Не используем сходство подстрок как доказательство совпадения.
    if not left.model and not right.model and a == b and not (left.gtin or right.gtin):
        def full_name(item):
            title = normalized(item.title)
            brand = normalized(item.brand) if item.brand else ""
            if brand and not set(brand.split()).issubset(title.split()):
                return brand + " " + title
            return title

        title = full_name(left)
        if title == full_name(right) and len(title.split()) >= 2 and not _is_accessory(left):
            # Буквенно-цифровой код модели, например WH1000XM5 или G502.
            if re.search(r"\b[a-zа-я]{1,8}\d{2,}[a-zа-я0-9]*\b", title):
                return MatchDecision("fuzzy", "title", 100, "Одинаковые названия и код модели. Проверьте комплект.")

    score = round(fuzz.WRatio(normalized(left.title), normalized(right.title)), 2)
    if score < settings.fuzzy_threshold:
        return MatchDecision("unmatched", "rapidfuzz", score, "Сходство названий ниже порога.")
    if not _model(left) or not _model(right):
        return MatchDecision("uncertain", "rapidfuzz", score, "Недостаточно данных о точной модели.")
    if not left.brand or not right.brand or not _category(left) or not _category(right):
        return MatchDecision("uncertain", "rapidfuzz", score, "Недостаточно данных о бренде или категории.")
    if a != b:
        return MatchDecision("uncertain", "rapidfuzz", score, "Признаки варианта подтверждены только с одной стороны.")
    invalid_gtin = (left.gtin and not gtin_left) or (right.gtin and not gtin_right)
    reason = "Совпадают категория, бренд, модель и вариант, названия выше порога."
    if invalid_gtin:
        reason += " Некорректный GTIN исключён из сравнения."
    return MatchDecision("fuzzy", "rapidfuzz", score, reason)


def _group(offers: list[CatalogOffer], decision: MatchDecision) -> MatchGroup:
    return MatchGroup(decision.status, decision.match_method, decision.score, decision.reason, offers)


def _bucket_decision(left: list[CatalogOffer], right: list[CatalogOffer],
                     settings: MatchingSettings) -> MatchDecision:
    decisions = [compare_offers(a, b, settings) for a in left for b in right]
    return min(decisions, key=lambda decision: (
        {"unmatched": 0, "uncertain": 1, "fuzzy": 2, "exact": 3}[decision.status],
        decision.score,
    ))


def validate_price_range(min_price: Decimal | None, max_price: Decimal | None) -> None:
    for bound in (min_price, max_price):
        if bound is not None and (not bound.is_finite() or bound < 0):
            raise ValueError("Граница цены должна быть конечной и неотрицательной.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValueError("Минимальная цена превышает максимальную.")


def match_offers(
    offers: list[CatalogOffer], query: str = "", *,
    min_price: Decimal | None = None, max_price: Decimal | None = None,
    intent_offer: CatalogOffer | None = None, settings: MatchingSettings | None = None,
) -> MatchingResult:
    settings = settings or MatchingSettings()
    validate_price_range(min_price, max_price)

    result = MatchingResult()
    accessory_query = _is_accessory(intent_offer) if intent_offer else _accessory_intent(query)
    unique = {}
    for offer in sorted(offers, key=lambda item: item.observed_at, reverse=True):
        unique.setdefault((offer.source, offer.marketplace, offer.external_id), offer)
    buckets: list[list[CatalogOffer]] = []
    for offer in sorted(unique.values(), key=lambda item: (
        item.source, item.marketplace, normalize_gtin(item.gtin) is None, item.external_id,
    )):
        if _is_accessory(offer) != accessory_query:
            result.excluded.append(_group([offer], _reject("Категория не соответствует намерению запроса.")))
            continue
        if (min_price is not None and offer.price < min_price
                or max_price is not None and offer.price > max_price):
            result.excluded.append(_group([offer], _reject("Цена за пределами выбранного диапазона.")))
            continue
        # Сначала сворачиваем подтверждённые дубликаты внутри площадки.
        same = [bucket for bucket in buckets
                if bucket[0].marketplace == offer.marketplace
                and _bucket_decision(bucket, [offer], settings).status in ("exact", "fuzzy")]
        if len(same) == 1:
            same[0].append(offer)
        else:
            buckets.append([offer])

    rankings: list[list[tuple[int, MatchDecision]]] = [[] for _ in buckets]
    for index, left in enumerate(buckets):
        for other in range(index + 1, len(buckets)):
            right = buckets[other]
            if left[0].marketplace == right[0].marketplace:
                continue
            decision = _bucket_decision(left, right, settings)
            if decision.match_method != "none" or decision.status == "uncertain":
                rankings[index].append((other, decision))
                rankings[other].append((index, decision))

    choices: dict[int, tuple[int, MatchDecision]] = {}
    outcomes: dict[int, MatchDecision] = {}
    for index, ranking in enumerate(rankings):
        ranking.sort(key=lambda item: (item[1].status == "exact", item[1].score), reverse=True)
        if not ranking:
            outcomes[index] = _reject("Нет совместимых предложений другой площадки.")
            continue
        other, best = ranking[0]
        if best.status in ("uncertain", "unmatched"):
            outcomes[index] = best
            continue
        # Одинаковые варианты уже свёрнуты; проверяем ближайший другой вариант.
        if len(ranking) > 1:
            runner_up = ranking[1][1]
            if (best.status != "exact" or runner_up.status == "exact") and (
                    best.score == runner_up.score or best.score - runner_up.score < settings.min_gap):
                outcomes[index] = MatchDecision("uncertain", best.match_method, best.score,
                                               "Два разных варианта имеют слишком близкие оценки.")
                continue
        choices[index] = other, best

    used = set()
    for index, bucket in enumerate(buckets):
        if index in used:
            continue
        if index in choices:
            other, decision = choices[index]
            if other not in used and choices.get(other, (None, None))[0] == index:
                result.groups.append(_group(bucket + buckets[other], decision))
                used.update((index, other))
                continue
            outcomes[index] = MatchDecision("uncertain", decision.match_method, decision.score,
                                           "Другой вариант также претендует на это предложение.")
        result.groups.append(_group(bucket, outcomes[index]))
        used.add(index)
    return result
