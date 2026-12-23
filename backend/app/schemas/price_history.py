
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PriceHistoryResponse(BaseModel):
    id: UUID
    offer_id: UUID
    price: Decimal
    recorded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PriceSnapshotResponse(BaseModel):
    id: UUID
    run_id: str
    offer_id: UUID
    price: Decimal
    currency: str
    observed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OfferPriceUpdate(BaseModel):
    price: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
    )
