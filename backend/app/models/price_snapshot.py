import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.database import Base


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"
    __table_args__ = (
        UniqueConstraint("run_id", "offer_id", name="uq_price_snapshot_run_offer"),
        CheckConstraint("price > 0 AND price < 10000000000", name="ck_price_snapshot_price"),
        CheckConstraint("currency = 'RUB'", name="ck_price_snapshot_currency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[str] = mapped_column(ForeignKey("search_runs.id"), nullable=False)
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offers.id"), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="RUB", nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("observed_at")
    def normalize_observed_at(self, key: str, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Время снимка должно содержать часовой пояс.")
        return value.astimezone(timezone.utc)
