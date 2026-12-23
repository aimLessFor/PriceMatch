"""Личный список предложений и журнал действий администратора."""
from sqlalchemy import (Column, DateTime, ForeignKey, Integer, Numeric, String,
                        UniqueConstraint, Uuid, func)

from app.core.database import Base


class SavedItem(Base):
    __tablename__ = "saved_items"
    __table_args__ = (UniqueConstraint("owner_id", "offer_id", name="uq_saved_owner_offer"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    offer_id = Column(Uuid, ForeignKey("offers.id", ondelete="CASCADE"))
    title = Column(String(500), nullable=False)
    marketplace = Column(String(30), nullable=False)
    initial_price = Column(Numeric(12, 2), nullable=False)
    target_price = Column(Numeric(12, 2))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AdminLog(Base):
    __tablename__ = "admin_logs"

    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(32), nullable=False)
    subject = Column(String(600), nullable=False)
    reason = Column(String(300))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
