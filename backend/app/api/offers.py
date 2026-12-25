from uuid import UUID

from ninja import Router, Status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Offer, PriceHistory, PriceSnapshot, Product
from app.schemas.offer import OfferCreate, OfferResponse
from app.schemas.price_history import (
    OfferPriceUpdate,
    PriceHistoryResponse,
    PriceSnapshotResponse,
)
from app.services.price_history_service import (
    get_offer_price_history,
    update_offer_price,
)
from app.web import ApiError, admin_auth

router = Router(tags=["offers"])


@router.post("/", auth=admin_auth, response={201: OfferResponse})
def create_offer(request, offer_data: OfferCreate):
    db = request.db
    product = db.get(Product, offer_data.product_id)

    if product is None or product.archived:
        raise ApiError(
            status_code=404,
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

        raise ApiError(
            status_code=409,
            detail="This marketplace offer already exists",
        )

    return Status(201, offer)


@router.get("/product/{product_id}", response=list[OfferResponse])
def get_product_offers(request, product_id: UUID):
    db = request.db
    product = db.get(Product, product_id)

    if product is None or product.archived:
        raise ApiError(
            status_code=404,
            detail="Product not found",
        )

    offers = db.scalars(select(Offer).where(Offer.product_id == product_id)).all()

    return offers


@router.get("/{offer_id}/history", response=list[PriceHistoryResponse])
def get_offer_history_endpoint(request, offer_id: UUID):
    db = request.db
    offer = db.get(Offer, offer_id)

    if offer is None or offer.product.archived:
        raise ApiError(
            status_code=404,
            detail="Offer not found",
        )

    return get_offer_price_history(db, offer_id)


@router.get("/{offer_id}/snapshots", response=list[PriceSnapshotResponse])
def get_offer_snapshots(request, offer_id: UUID):
    db = request.db
    offer = db.get(Offer, offer_id)
    if offer is None or offer.product.archived:
        raise ApiError(status_code=404, detail="Offer not found")
    return db.scalars(
        select(PriceSnapshot)
        .where(PriceSnapshot.offer_id == offer_id)
        .order_by(PriceSnapshot.observed_at, PriceSnapshot.id)
    ).all()


@router.patch("/{offer_id}/price", auth=admin_auth, response=OfferResponse)
def update_offer_price_endpoint(request, offer_id: UUID, price_data: OfferPriceUpdate):
    db = request.db
    current = db.get(Offer, offer_id)
    if current is None or current.product.archived:
        raise ApiError(404, "Предложение не найдено.")
    offer = update_offer_price(
        db=db,
        offer_id=offer_id,
        new_price=price_data.price,
    )

    if offer is None or offer.product.archived:
        raise ApiError(
            status_code=404,
            detail="Offer not found",
        )

    return offer
