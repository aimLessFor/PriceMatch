
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    brand: str | None = Field(default=None, max_length=150)
    model: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=150)


class ProductResponse(BaseModel):
    id: UUID
    name: str
    brand: str | None
    model: str | None
    category: str | None

    model_config = ConfigDict(from_attributes=True)
