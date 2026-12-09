
from pydantic import BaseModel, Field

from app.schemas.product import ProductResponse


class ProductMatchingRequest(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    brand: str | None = Field(default=None, max_length=150)
    model: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=150)

    limit: int = Field(default=5, ge=1, le=20)


class ProductMatchItem(BaseModel):
    product: ProductResponse
    score: float


class ProductMatchingResponse(BaseModel):
    matches: list[ProductMatchItem]
    total: int
