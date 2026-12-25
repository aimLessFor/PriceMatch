from ninja import Query, Router, Status

from app.web import ApiError

"""Модерация общего каталога и учётных записей."""
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.models import AdminLog, Product, SearchJob, User
from app.services.search_job_service import _expire_jobs, _now

router = Router(tags=["admin"])


class Access(BaseModel):
    active: bool
    reason: str = Field(default="", max_length=300)


class Visibility(BaseModel):
    archived: bool


@router.get("")
def overview(request, q: str = Query(default="", max_length=150)):
    db = request.db
    _expire_jobs(db, _now())
    db.commit()
    query = q.strip()
    users = select(User).order_by(User.id.desc())
    products = (
        select(Product)
        .where(Product.is_demo.is_(False))
        .order_by(Product.archived, Product.name)
    )
    if query:
        users = users.where(
            or_(
                User.username.icontains(query, autoescape=True),
                User.email.icontains(query, autoescape=True),
            )
        )
        products = products.where(Product.name.icontains(query, autoescape=True))
    logs = db.execute(
        select(AdminLog, User.username)
        .join(User, User.id == AdminLog.actor_id)
        .order_by(AdminLog.id.desc())
        .limit(30)
    )
    return {
        "users": [
            dict(
                id=u.id,
                username=u.username,
                email=u.email,
                is_admin=u.is_admin,
                active=bool(u.is_active),
                reason=u.ban_reason,
            )
            for u in db.scalars(users.limit(100))
        ],
        "products": [
            dict(id=p.id, name=p.name, archived=p.archived)
            for p in db.scalars(products.limit(100))
        ],
        "events": [
            dict(
                id=r.id,
                actor=name,
                subject=r.subject,
                action=r.action,
                reason=r.reason,
                date=r.created_at,
            )
            for r, name in logs
        ],
        "jobs": {
            key: count
            for key, count in db.execute(
                select(SearchJob.status, func.count()).group_by(SearchJob.status)
            )
        },
    }


@router.patch("/users/{uid}", response={204: None})
def access(request, uid: int, payload: Access):
    db = request.db
    actor = request.auth
    user = db.scalar(select(User).where(User.id == uid).with_for_update())
    if user is None:
        raise ApiError(404, "Пользователь не найден.")
    if user.id == actor.id or user.is_admin:
        raise ApiError(409, "Нельзя заблокировать администратора.")
    if not payload.active and not payload.reason.strip():
        raise ApiError(422, "Укажите причину блокировки.")
    if user.is_active == payload.active:
        return
    user.is_active = payload.active
    user.ban_reason = None if payload.active else payload.reason.strip()
    user.token_version += 1
    db.add(
        AdminLog(
            actor_id=actor.id,
            action="unban" if payload.active else "ban",
            subject=f"#{uid} {user.username}",
            reason=user.ban_reason,
        )
    )
    db.commit()
    return Status(204, None)


@router.patch("/products/{pid}", response={204: None})
def visibility(request, pid: UUID, payload: Visibility):
    db = request.db
    actor = request.auth
    product = db.scalar(
        select(Product)
        .where(Product.id == pid, Product.is_demo.is_(False))
        .with_for_update()
    )
    if product is None:
        raise ApiError(404, "Товар не найден.")
    if product.archived == payload.archived:
        return
    product.archived = payload.archived
    db.add(
        AdminLog(
            actor_id=actor.id,
            action="archive" if payload.archived else "restore",
            subject=f"{product.name} ({pid})",
        )
    )
    db.commit()
    return Status(204, None)
