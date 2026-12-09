
from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class OfferCreate(BaseModel):
    product_id: UUID
    marketplace: str = Field(pattern=r"^(ozon|wildberries)$")
    external_id: str = Field(min_length=1, max_length=150)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = "RUB"
    product_url: HttpUrl


class OfferResponse(BaseModel):
    id: UUID
    product_id: UUID
    marketplace: str
    external_id: str
    price: Decimal
    currency: str
    product_url: str
    is_available: bool

    model_config = ConfigDict(from_attributes=True)
