from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, String, false
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.database import Base


class SearchRun(Base):
    __tablename__ = "search_runs"

    id: Mapped[str] = mapped_column(String(100), primary_key=True, default=lambda: str(uuid4()))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    @validates("observed_at")
    def normalize_observed_at(self, key: str, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Время сбора должно содержать часовой пояс.")
        return value.astimezone(timezone.utc)
