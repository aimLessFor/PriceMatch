
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Offer, Product


def link_offer_to_product(
    db: Session,
    offer_id: UUID,
    product_id: UUID,
) -> dict:
    """
    Привязывает предложение маркетплейса к выбранному товару.
    Например, переносит предложение Wildberries в карточку товара,
    в которой уже находится предложение Ozon.
    """

    product = db.get(Product, product_id)
    if product is None:
        raise ValueError("Товар, к которому нужно привязать предложение, не найден")

    offer = db.get(Offer, offer_id)
    if offer is None:
        raise ValueError("Предложение маркетплейса не найдено")
    if product.is_demo != offer.is_demo:
        raise ValueError("Нельзя связывать учебные и реальные предложения.")

    previous_product_id = offer.product_id

    if previous_product_id == product_id:
        return {
            "message": "Предложение уже привязано к этому товару",
            "offer_id": str(offer.id),
            "previous_product_id": str(previous_product_id),
            "product_id": str(product_id),
            "marketplace": offer.marketplace,
        }

    offer.product_id = product_id

    try:
        db.commit()
        db.refresh(offer)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Предложение успешно привязано к товару",
        "offer_id": str(offer.id),
        "previous_product_id": str(previous_product_id),
        "product_id": str(product_id),
        "marketplace": offer.marketplace,
    }
