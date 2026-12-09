
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Product
from app.schemas.product import ProductCreate, ProductResponse
from app.services.comparison_service import get_product_comparison
from app.schemas.comparison import ProductComparisonResponse
from app.schemas.matching import (
    ProductMatchingRequest,
    ProductMatchingResponse,
)

from app.services.matching_service import find_similar_products

router = APIRouter(
    prefix="/products",
    tags=["Products"],
)


@router.post(
    "/",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
):
    product = Product(**product_data.model_dump())

    db.add(product)
    db.commit()
    db.refresh(product)

    return product


@router.get(
    "/",
    response_model=list[ProductResponse],
)
def get_products(
    db: Session = Depends(get_db),
):
    products = db.scalars(
        select(Product).order_by(Product.name)
    ).all()

    return products


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
)
def get_product(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    return product

@router.get(
    "/{product_id}/comparison",
    response_model=ProductComparisonResponse,
)
def get_product_comparison_endpoint(
    product_id: UUID,
    db: Session = Depends(get_db),
):
    comparison = get_product_comparison(db, product_id)

    if comparison is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    return comparison


@router.post(
    "/matching",
    response_model=ProductMatchingResponse,
)
def match_products_endpoint(
    matching_data: ProductMatchingRequest,
    db: Session = Depends(get_db),
):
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
