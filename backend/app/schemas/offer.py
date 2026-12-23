from typing import Literal

from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class OfferCreate(BaseModel):
    product_id: UUID
    marketplace: str = Field(pattern=r"^(ozon|wildberries)$")
    external_id: str = Field(min_length=1, max_length=150)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Literal["RUB"] = "RUB"
    product_url: HttpUrl
    title: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=150)
    model: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=150)
    gtin: str | None = Field(default=None, max_length=14)
    variant_attributes: dict | None = None


class OfferResponse(BaseModel):
    id: UUID
    product_id: UUID
    marketplace: str
    external_id: str
    price: Decimal
    currency: str
    product_url: str
    is_available: bool
    is_demo: bool = False
    title: str | None = None
    brand: str | None = None
    model: str | None = None
    category: str | None = None
    gtin: str | None = None
    variant_attributes: dict | None = None

    model_config = ConfigDict(from_attributes=True)
