
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Offer, PriceHistory


def get_offer_price_history(
    db: Session,
    offer_id: UUID,
) -> list[PriceHistory]:
    """Возвращает историю изменения цены предложения."""

    history = db.scalars(
        select(PriceHistory)
        .where(PriceHistory.offer_id == offer_id)
        .order_by(PriceHistory.recorded_at.asc())
    ).all()

    return list(history)



def update_offer_price(
    db: Session,
    offer_id: UUID,
    new_price: Decimal,
) -> Offer | None:
    """
    Обновляет цену предложения.
    Если цена изменилась, сохраняет новую запись в истории.

    Для старых предложений без истории сначала фиксирует
    их текущую цену.
    """

    offer = db.get(Offer, offer_id)

    if offer is None:
        return None

    if offer.price == new_price:
        return offer

    existing_history = db.scalar(
        select(PriceHistory.id)
        .where(PriceHistory.offer_id == offer_id)
        .limit(1)
    )

    if existing_history is None:
        db.add(
            PriceHistory(
                offer_id=offer.id,
                price=offer.price,
            )
        )

    offer.price = new_price

    db.add(
        PriceHistory(
            offer_id=offer.id,
            price=new_price,
        )
    )

    db.commit()
    db.refresh(offer)

    return offer

