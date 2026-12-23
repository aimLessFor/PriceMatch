"""Модерация общего каталога и учётных записей."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, or_, func
from sqlalchemy.orm import Session

from app.api.auth import require_admin
from app.core.database import get_db
from app.models import User, Product, AdminLog, SearchJob
from app.services.search_job_service import _expire_jobs, _now

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


class Access(BaseModel):
    active: bool
    reason: str = Field(default="", max_length=300)


class Visibility(BaseModel):
    archived: bool


@router.get("")
def overview(q: str = Query("", max_length=150), db: Session = Depends(get_db)):
    _expire_jobs(db, _now())
    db.commit()
    query = q.strip()
    users = select(User).order_by(User.id.desc())
    products = select(Product).where(Product.is_demo.is_(False)).order_by(Product.archived, Product.name)
    if query:
        users = users.where(or_(User.username.icontains(query, autoescape=True),
                                User.email.icontains(query, autoescape=True)))
        products = products.where(Product.name.icontains(query, autoescape=True))
    logs = db.execute(select(AdminLog, User.username).join(User, User.id == AdminLog.actor_id)
                      .order_by(AdminLog.id.desc()).limit(30))
    return {
        "users": [dict(id=u.id, username=u.username, email=u.email, is_admin=u.is_admin,
                       active=bool(u.is_active), reason=u.ban_reason) for u in db.scalars(users.limit(100))],
        "products": [dict(id=p.id, name=p.name, archived=p.archived) for p in db.scalars(products.limit(100))],
        "events": [dict(id=r.id, actor=name, subject=r.subject, action=r.action,
                        reason=r.reason, date=r.created_at) for r, name in logs],
        "jobs": {key: count for key, count in db.execute(
            select(SearchJob.status, func.count()).group_by(SearchJob.status))},
    }


@router.patch("/users/{uid}", status_code=204)
def access(uid: int, payload: Access, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    user = db.scalar(select(User).where(User.id == uid).with_for_update())
    if user is None:
        raise HTTPException(404, "Пользователь не найден.")
    if user.id == actor.id or user.is_admin:
        raise HTTPException(409, "Нельзя заблокировать администратора.")
    if not payload.active and not payload.reason.strip():
        raise HTTPException(422, "Укажите причину блокировки.")
    if user.is_active == payload.active:
        return
    user.is_active = payload.active
    user.ban_reason = None if payload.active else payload.reason.strip()
    user.token_version += 1
    db.add(AdminLog(actor_id=actor.id, action="unban" if payload.active else "ban",
                    subject=f"#{uid} {user.username}", reason=user.ban_reason))
    db.commit()


@router.patch("/products/{pid}", status_code=204)
def visibility(pid: UUID, payload: Visibility, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    product = db.scalar(select(Product).where(Product.id == pid, Product.is_demo.is_(False)).with_for_update())
    if product is None:
        raise HTTPException(404, "Товар не найден.")
    if product.archived == payload.archived:
        return
    product.archived = payload.archived
    db.add(AdminLog(actor_id=actor.id, action="archive" if payload.archived else "restore",
                    subject=f"{product.name} ({pid})"))
    db.commit()
