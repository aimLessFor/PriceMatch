from ninja import Query, Router, Status

from app.web import ApiError

"""Личные сравнения. Ручные цены никогда не записываются в общий каталог."""
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.models import Offer, PriceSnapshot, Product, SavedItem

router = Router(tags=["saved"])
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2, lt=10**10)]


class Manual(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    marketplace: Literal["ozon", "wildberries"]
    price: Money


class FromCatalog(BaseModel):
    offer_id: UUID


class Target(BaseModel):
    target_price: Money | None


def latest_snapshot():
    return (
        select(func.max(PriceSnapshot.observed_at))
        .where(PriceSnapshot.offer_id == Offer.id)
        .correlate(Offer)
        .scalar_subquery()
    )


def visible_offers():
    return (
        select(Offer, latest_snapshot())
        .join(Product)
        .options(joinedload(Offer.product))
        .where(
            Product.archived.is_(False),
            Offer.is_demo.is_(False),
            Product.is_demo.is_(False),
            Offer.is_available.is_(True),
            Offer.currency == "RUB",
            Offer.price > 0,
            func.lower(Offer.marketplace).in_(["ozon", "wildberries"]),
        )
    )


@router.get("/catalog")
def catalog(request, q: str = Query(default="", max_length=200)):
    db = request.db
    stmt = visible_offers()
    for word in q.split()[:10]:
        stmt = stmt.where(
            or_(
                Offer.title.icontains(word, autoescape=True),
                Product.name.icontains(word, autoescape=True),
                Offer.external_id == word,
            )
        )
    rows = db.execute(
        stmt.order_by(latest_snapshot().desc().nulls_last(), Offer.id).limit(60)
    )
    return [
        dict(
            offer_id=o.id,
            title=o.title or o.product.name,
            price=str(o.price),
            marketplace=o.marketplace.lower(),
            url=o.product_url,
            observed_at=date,
        )
        for o, date in rows
    ]


@router.get("/saved")
def saved(request):
    db = request.db
    user = request.auth
    rows = db.execute(
        select(SavedItem, Offer, latest_snapshot())
        .outerjoin(Offer, SavedItem.offer_id == Offer.id)
        .outerjoin(Product, Product.id == Offer.product_id)
        .where(
            SavedItem.owner_id == user.id,
            or_(SavedItem.offer_id.is_(None), Product.archived.is_(False)),
        )
        .order_by(SavedItem.id.desc())
    )
    result = []
    for item, offer, date in rows:
        price = offer.price if offer else item.initial_price
        available = not offer or offer.is_available
        result.append(
            dict(
                id=item.id,
                offer_id=item.offer_id,
                title=item.title,
                marketplace=item.marketplace,
                url=offer.product_url if offer else None,
                price=str(price) if available else None,
                initial_price=str(item.initial_price),
                observed_at=date if offer else item.created_at,
                target_price=str(item.target_price) if item.target_price else None,
                reached=bool(
                    available and item.target_price and price <= item.target_price
                ),
            )
        )
    return result


@router.post("/saved", response={201: dict})
def add(request, data: FromCatalog | Manual):
    db = request.db
    user = request.auth
    if isinstance(data, FromCatalog):
        offer = db.scalar(visible_offers().where(Offer.id == data.offer_id))
        if not offer:
            raise ApiError(404, "Предложение недоступно.")
        row = SavedItem(
            owner_id=user.id,
            title=offer.title or offer.product.name,
            offer_id=offer.id,
            marketplace=offer.marketplace.lower(),
            initial_price=offer.price,
        )
    else:
        row = SavedItem(
            owner_id=user.id,
            title=data.title,
            marketplace=data.marketplace,
            initial_price=data.price,
        )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Это предложение уже в списке.") from exc
    return Status(201, {"id": row.id})


def own_item(sid, user, db):
    item = db.scalar(
        select(SavedItem).where(SavedItem.id == sid, SavedItem.owner_id == user.id)
    )
    if item is None:
        raise ApiError(404, "Запись не найдена.")
    return item


@router.patch("/saved/{sid}", response={204: None})
def target(request, data: Target, sid: int):
    item = own_item(sid, request.auth, request.db)
    db = request.db
    item.target_price = data.target_price
    db.commit()
    return Status(204, None)


@router.delete("/saved/{sid}", response={204: None})
def remove(request, sid: int):
    item = own_item(sid, request.auth, request.db)
    db = request.db
    db.delete(item)
    db.commit()
    return Status(204, None)
