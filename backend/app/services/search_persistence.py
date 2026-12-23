"""Сохранение подтверждённых групп и вычисление итогов текущего сбора."""
from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Offer
from app.services.offer_matching_service import MatchGroup
from app.services.scraping_service import save_parsed_product


def savings(ozon: dict | None, wildberries: dict | None) -> tuple[str | None, str | None]:
    if ozon is None or wildberries is None:
        return None, None
    low, high = sorted((Decimal(ozon["price"]), Decimal(wildberries["price"])))
    difference = high - low
    return (
        str(difference.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        str((difference / high * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
    )


def persist_group(db: Session, group: MatchGroup, *, run_id: str,
                  observed_at: datetime) -> dict:
    # Повторный запуск находит существующие предложения по их собственным артикулам.
    scope = group.offers[0].source in ("demo", "snapshot")
    existing = {}
    for item in group.offers:
        offer = db.scalar(select(Offer).where(
            func.lower(Offer.marketplace) == item.marketplace,
            Offer.external_id == item.external_id, Offer.is_demo == scope,
        ).with_for_update())
        if offer is not None:
            existing[(item.marketplace, item.external_id)] = offer
    counts = Counter(offer.product_id for offer in existing.values())
    product_id = min(counts, key=lambda key: (-counts[key], str(key))) if counts else None
    offers = []
    for item in group.offers:
        parsed = item.to_parsed_product()
        offer = save_parsed_product(
            db, parsed, product_id=product_id,
            run_id=item.run_id if item.source == "demo" else run_id,
            observed_at=item.observed_at if item.source == "demo" else observed_at,
            commit=False,
        )
        if product_id is None:
            product_id = offer.product_id
        # Группа уже прошла проверку совместимости. Переносим только её предложения,
        # сохраняя идентификаторы Offer, историю и прежние карточки Product.
        if offer.product_id != product_id:
            offer.product_id = product_id
        offers.append({
            "id": str(offer.id), "marketplace": item.marketplace,
            "external_id": item.external_id, "title": item.title,
            "brand": item.brand, "model": item.model, "category": item.category,
            "attributes": item.attributes,
            "url": item.url, "price": str(item.price.quantize(Decimal("0.01"))),
            "currency": item.currency, "observed_at": item.observed_at.isoformat(),
            "source": item.source,
        })
    db.flush()
    best = {
        market: min((offer for offer in offers if offer["marketplace"] == market),
                    key=lambda offer: (Decimal(offer["price"]), offer["external_id"]), default=None)
        for market in ("ozon", "wildberries")
    }
    difference, percent = savings(best["ozon"], best["wildberries"])
    return {
        "product_id": str(product_id), "title": group.offers[0].title,
        "status": group.status, "match_method": group.match_method,
        "score": group.score, "reason": group.reason,
        "offers": offers, **best, "difference_rub": difference, "savings_percent": percent,
    }
