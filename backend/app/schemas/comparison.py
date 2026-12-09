
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.product import ProductResponse
from app.schemas.offer import OfferResponse


class ProductComparisonResponse(BaseModel):
    product: ProductResponse
    offers: list[OfferResponse]

    cheapest_offer: OfferResponse | None
    highest_price: Decimal | None
    price_difference: Decimal | None
    savings_percent: Decimal | None

    model_config = ConfigDict(from_attributes=True)
