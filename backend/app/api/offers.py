
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Product, Offer
from app.schemas.offer import OfferCreate, OfferResponse


router = APIRouter(
    prefix="/offers",
    tags=["Offers"],
)


@router.post(
    "/",
    response_model=OfferResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_offer(
    offer_data: OfferCreate,
    db: Session = Depends(get_db),
):
    product = db.get(Product, offer_data.product_id)

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    offer = Offer(
        **{
            **offer_data.model_dump(),
            "product_url": str(offer_data.product_url),
        }
    )

    db.add(offer)

    try:
        db.commit()
        db.refresh(offer)
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This marketplace offer already exists",
        )

    return offer


@router.get(
    "/product/{product_id}",
    response_model=list[OfferResponse],
)
def get_product_offers(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    offers = db.scalars(
        select(Offer).where(
            Offer.product_id == product_id
        )
    ).all()

    return offers
