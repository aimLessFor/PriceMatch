from uuid import UUID

from ninja import Router, Status
from sqlalchemy import select

from app.models import Product
from app.schemas.comparison import ProductComparisonResponse
from app.schemas.matching import (
    OfferLinkResponse,
    ProductMatchingRequest,
    ProductMatchingResponse,
)
from app.schemas.product import ProductCreate, ProductResponse
from app.services.comparison_service import get_product_comparison
from app.services.matching_service import find_similar_products
from app.services.offer_service import (
    OfferNotFoundError,
    ProductNotFoundError,
    link_offer_to_product,
)
from app.web import ApiError, admin_auth

router = Router(tags=["products"])


@router.post("/", response={201: ProductResponse})
def create_product(request, product_data: ProductCreate):
    db = request.db
    product = Product(**product_data.model_dump())

    db.add(product)
    db.commit()
    db.refresh(product)

    return Status(201, product)


@router.get("/", response=list[ProductResponse])
def get_products(request):
    db = request.db
    products = db.scalars(
        select(Product)
        .where(Product.is_demo.is_(False), Product.archived.is_(False))
        .order_by(Product.name)
    ).all()

    return products


@router.post("/matching", response=ProductMatchingResponse)
def match_products_endpoint(request, matching_data: ProductMatchingRequest):
    db = request.db
    matches = find_similar_products(
        db=db,
        name=matching_data.name,
        brand=matching_data.brand,
        model=matching_data.model,
        category=matching_data.category,
        limit=matching_data.limit,
    )

    return {
        "matches": matches,
        "total": len(matches),
    }


@router.get("/{product_id}", response=ProductResponse)
def get_product(request, product_id: UUID):
    db = request.db
    product = db.get(Product, product_id)

    if product is None or product.archived:
        raise ApiError(
            status_code=404,
            detail="Product not found",
        )

    return product


@router.get("/{product_id}/comparison", response=ProductComparisonResponse)
def get_product_comparison_endpoint(request, product_id: UUID):
    db = request.db
    comparison = get_product_comparison(db, product_id)

    if comparison is None:
        raise ApiError(
            status_code=404,
            detail="Product not found",
        )

    return comparison


@router.post(
    "/{product_id}/offers/{offer_id}/link", auth=admin_auth, response=OfferLinkResponse
)
def link_offer_endpoint(request, product_id: UUID, offer_id: UUID):
    db = request.db
    try:
        offer, previous_product_id = link_offer_to_product(
            db=db,
            offer_id=offer_id,
            product_id=product_id,
        )

    except ProductNotFoundError:
        raise ApiError(
            status_code=404,
            detail="Product not found",
        )

    except OfferNotFoundError:
        raise ApiError(
            status_code=404,
            detail="Offer not found",
        )
    except ValueError as exc:
        raise ApiError(status_code=422, detail=str(exc)) from exc

    return {
        "message": "Offer successfully linked to product",
        "offer_id": offer.id,
        "previous_product_id": previous_product_id,
        "product_id": offer.product_id,
        "marketplace": offer.marketplace,
    }
