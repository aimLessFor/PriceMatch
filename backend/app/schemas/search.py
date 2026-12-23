from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    browser_ready: bool = False
    refresh: bool = False
    text_or_url: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=20, ge=1, le=20)
    min_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    max_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    region: str = Field(default="default", min_length=1, max_length=100)
    price_variant: str = Field(default="displayed", min_length=1, max_length=50)


class SearchJobResponse(BaseModel):
    job_id: str
    status: Literal["queued", "running", "partial", "done", "failed"]
    cached: bool = False
    request: dict
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    deadline_at: datetime
    errors: dict[str, str | None]
    result: dict | None


class BrowserCard(BaseModel):
    url: str = Field(max_length=4000)
    html: str = Field(default="", max_length=500000)
    error: str | None = Field(default=None, max_length=500)


class BrowserPage(BrowserCard):
    cards: list[BrowserCard] = Field(default_factory=list, max_length=3)


class BrowserPages(BaseModel):
    product: BrowserPage | None = None
    ozon: BrowserPage | None = None
    wildberries: BrowserPage | None = None
