
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import get_current_user, require_admin
from app.core.database import get_db
from app.models import Product, Offer, PriceHistory, PriceSnapshot
from app.schemas.offer import OfferCreate, OfferResponse

from app.schemas.price_history import (
    PriceHistoryResponse,
    PriceSnapshotResponse,
    OfferPriceUpdate,
)

from app.services.price_history_service import (
    get_offer_price_history,
    update_offer_price,
)

router = APIRouter(
    dependencies=[Depends(get_current_user)],
    prefix="/offers",
    tags=["Offers"],
)


@router.post(
    "/",
    response_model=OfferResponse, dependencies=[Depends(require_admin)],
    status_code=status.HTTP_201_CREATED,
)
def create_offer(
    offer_data: OfferCreate,
    db: Session = Depends(get_db),
):
    product = db.get(Product, offer_data.product_id)

    if product is None or product.archived:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    offer = Offer(
        **{
            **offer_data.model_dump(),
            "product_url": str(offer_data.product_url),
            "is_demo": product.is_demo,
        }
    )

    db.add(offer)

    db.add(
        PriceHistory(
            offer=offer,
            price=offer.price,
        )
    )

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

    if product is None or product.archived:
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

@router.get(
    "/{offer_id}/history",
    response_model=list[PriceHistoryResponse],
)
def get_offer_history_endpoint(
    offer_id: UUID,
    db: Session = Depends(get_db),
):
    offer = db.get(Offer, offer_id)

    if offer is None or offer.product.archived:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found",
        )

    return get_offer_price_history(db, offer_id)


@router.get("/{offer_id}/snapshots", response_model=list[PriceSnapshotResponse])
def get_offer_snapshots(offer_id: UUID, db: Session = Depends(get_db)):
    offer = db.get(Offer, offer_id)
    if offer is None or offer.product.archived:
        raise HTTPException(status_code=404, detail="Offer not found")
    return db.scalars(
        select(PriceSnapshot).where(PriceSnapshot.offer_id == offer_id)
        .order_by(PriceSnapshot.observed_at, PriceSnapshot.id)
    ).all()


@router.patch(
    "/{offer_id}/price",
    response_model=OfferResponse, dependencies=[Depends(require_admin)],
)
def update_offer_price_endpoint(
    offer_id: UUID,
    price_data: OfferPriceUpdate,
    db: Session = Depends(get_db),
):
    current = db.get(Offer, offer_id)
    if current is None or current.product.archived:
        raise HTTPException(404, "Предложение не найдено.")
    offer = update_offer_price(
        db=db,
        offer_id=offer_id,
        new_price=price_data.price,
    )

    if offer is None or offer.product.archived:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found",
        )

    return offer
