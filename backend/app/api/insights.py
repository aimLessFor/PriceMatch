from datetime import UTC, datetime
from uuid import UUID

from django.http import HttpResponse
from ninja import Router
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models import Offer, PriceHistory, PriceSnapshot, Product
from app.scrapers.catalog import CatalogOffer
from app.services.insights import calculate, example, pack, report, window
from app.services.offer_matching_service import MatchingSettings, compare_offers
from app.web import ApiError

router = Router(tags=["insights"])


def card(o, now):
    return CatalogOffer(
        marketplace=o.marketplace.lower(),
        external_id=o.external_id,
        title=o.title or o.product.name,
        brand=o.brand,
        model=o.model,
        category=o.category,
        gtin=o.gtin,
        attributes=o.variant_attributes or {},
        price=o.price,
        currency=o.currency,
        url=o.product_url,
        observed_at=now,
        source="demo" if o.is_demo else "live",
    )


def describe(db, o, now, days):
    start = window(now, days).astimezone(UTC)
    rows = db.execute(
        select(PriceSnapshot.observed_at, PriceSnapshot.price)
        .where(
            PriceSnapshot.offer_id == o.id,
            PriceSnapshot.observed_at.between(start, now),
            PriceSnapshot.currency == "RUB",
        )
        .order_by(PriceSnapshot.observed_at, PriceSnapshot.id)
    ).all()
    source = "snapshots"
    # PriceHistory records database writes, not regular checks. Only use it for legacy offers.
    if (
        not rows
        and not o.is_demo
        and not db.scalar(
            select(PriceSnapshot.id).where(PriceSnapshot.offer_id == o.id).limit(1)
        )
    ):
        rows = db.execute(
            select(PriceHistory.recorded_at, PriceHistory.price)
            .where(
                PriceHistory.offer_id == o.id,
                PriceHistory.recorded_at.between(start, now),
            )
            .order_by(PriceHistory.recorded_at, PriceHistory.id)
        ).all()
        source = "changes"
    return dict(
        market=o.marketplace.lower(),
        title=o.title or o.product.name,
        sku=o.external_id,
        url=None if o.is_demo else o.product_url,
        source=source,
        **calculate(rows, now, o.is_available, days),
    )


def load(db, ids, now, uncertain, days):
    offers = db.scalars(
        select(Offer)
        .join(Product)
        .options(joinedload(Offer.product))
        .where(
            Offer.id.in_(ids),
            Product.archived.is_(False),
            Offer.currency == "RUB",
            Offer.is_demo == Product.is_demo,
        )
    ).all()
    if len(offers) != len(ids):
        raise ApiError(404, "Предложение не найдено или снято с публикации.")
    markets = {o.marketplace.lower() for o in offers}
    if (
        len(markets) != len(ids)
        or not markets <= {"ozon", "wildberries"}
        or len({o.is_demo for o in offers}) != 1
    ):
        raise ApiError(
            422, "Выберите по одному предложению с разных площадок одного режима."
        )
    match, reason = False, "Показана история одной площадки."
    if len(offers) == 2:
        a, b = offers
        decision = compare_offers(card(a, now), card(b, now), MatchingSettings())
        match = (
            not uncertain
            and a.product_id == b.product_id
            and decision.status in ("exact", "fuzzy")
        )
        reason = (
            decision.reason
            if match or decision.status not in ("exact", "fuzzy")
            else ("Совпадение не подтверждено. Проверьте модель и комплектацию.")
        )
    return pack(
        [describe(db, o, now, days) for o in offers],
        now,
        match,
        reason,
        demo=offers[0].is_demo,
        days=days,
    )


@router.get("/insights")
def insights(
    request,
    offer: UUID | None = None,
    other: UUID | None = None,
    demo: bool = False,
    uncertain: bool = False,
    image: bool = False,
    days: int = 30,
):
    if days not in (30, 60):
        raise ApiError(422, "Допустимы периоды 30 и 60 дней.")
    db = request.db
    now = datetime.now(UTC)
    if demo and not offer and not other:
        data = example(now, days)
    elif not demo and offer and other != offer:
        data = load(db, [offer, other] if other else [offer], now, uncertain, days)
    else:
        raise ApiError(422, "Укажите товар или выберите учебный пример.")
    if image:
        db.close()
        return HttpResponse(
            report(data),
            content_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="PriceMatch-{days}.png"',
                "Cache-Control": "private, no-store",
            },
        )
    return data
