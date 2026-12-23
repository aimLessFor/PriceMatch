
import uuid
from decimal import Decimal

from sqlalchemy import (
    String,
    Numeric,
    Boolean,
    ForeignKey,
    Index,
    JSON,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

class Offer(Base):
    __tablename__ = "offers"


    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )

    marketplace: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    external_id: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    title: Mapped[str | None] = mapped_column(String(500))
    brand: Mapped[str | None] = mapped_column(String(150))
    model: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(150))
    gtin: Mapped[str | None] = mapped_column(String(14))
    variant_attributes: Mapped[dict | None] = mapped_column(JSON)

    __table_args__ = (
        Index(
            "uq_offer_scope_marketplace_external_id",
            func.lower(marketplace), external_id, is_demo,
            unique=True,
        ),
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="RUB",
        nullable=False,
    )

    product_url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    is_available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    product: Mapped["Product"] = relationship(
        back_populates="offers",
    )

    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="offer",
        cascade="all, delete-orphan",
    )
