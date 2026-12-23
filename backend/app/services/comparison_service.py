
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, Offer


def get_product_comparison(
    db: Session,
    product_id: UUID,
) -> dict | None:
    """
    Получает товар и рассчитывает сравнение его предложений.

    Возвращает None, если товар не найден.
    """

    product = db.get(Product, product_id)

    if product is None or product.archived:
        return None

    offers = db.scalars(
        select(Offer)
        .where(
            Offer.product_id == product_id,
            Offer.is_available.is_(True),
        )
        .order_by(Offer.price)
    ).all()

    if not offers:
        return {
            "product": product,
            "offers": [],
            "cheapest_offer": None,
            "highest_price": None,
            "price_difference": None,
            "savings_percent": None,
        }

    cheapest_offer = offers[0]

    highest_price = offers[-1].price

    price_difference = highest_price - cheapest_offer.price

    if highest_price > 0:
        savings_percent = (
            price_difference / highest_price * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    else:
        savings_percent = Decimal("0.00")

    return {
        "product": product,
        "offers": offers,
        "cheapest_offer": cheapest_offer,
        "highest_price": highest_price,
        "price_difference": price_difference,
        "savings_percent": savings_percent,
    }
