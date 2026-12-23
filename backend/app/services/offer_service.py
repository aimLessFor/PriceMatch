from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Offer, Product

class ProductNotFoundError(Exception):
    pass


class OfferNotFoundError(Exception):
    pass


def link_offer_to_product(
    db: Session,
    offer_id: UUID,
    product_id: UUID,
) -> tuple[Offer, UUID]:
    """
    Привязывает предложение к выбранному товару.
    Возвращает предложение и его предыдущий product_id.
    """

    product = db.get(Product, product_id)

    if product is None or product.archived:
        raise ProductNotFoundError

    offer = db.get(Offer, offer_id)

    if offer is None or offer.product.archived:
        raise OfferNotFoundError
    if product.is_demo != offer.is_demo:
        raise ValueError("Нельзя связывать учебные и реальные предложения.")

    previous_product_id = offer.product_id

    if previous_product_id == product_id:
        return offer, previous_product_id

    try:
        offer.product_id = product_id
        db.commit()
        db.refresh(offer)

        return offer, previous_product_id

    except Exception:
        db.rollback()
        raise
