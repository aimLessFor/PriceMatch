import asyncio
import hashlib
import json
import logging
from dataclasses import asdict, replace
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models import SearchJob, Product, Offer
from uuid import UUID
from app.schemas.search import BrowserPages, SearchJobResponse, SearchRequest
from app.scrapers.browser_catalog import BROWSER_PARSER_VERSION
from app.scrapers.catalog import CollectionOptions
from app.scrapers.parser_service import ParserService
from app.scrapers.search_input import SearchInputResult, looks_like_url
from app.services.offer_matching_service import MatchGroup, MatchingSettings, validate_price_range
from app.services.search_persistence import persist_group


logger = logging.getLogger(__name__)
CACHE_TTL = timedelta(minutes=10)
JOB_TIMEOUT = timedelta(seconds=90)
ACTIVE_STATUSES = ("queued", "running")
MARKETPLACES = ("ozon", "wildberries")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _advisory_lock(db: Session, key: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        lock_id = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
        db.execute(text("SET LOCAL lock_timeout = '5000ms'"))
        db.execute(text("SET LOCAL statement_timeout = '10000ms'"))
        db.execute(select(func.pg_advisory_xact_lock(lock_id)))


def _expire_jobs(db: Session, now: datetime, *conditions) -> None:
    db.execute(update(SearchJob).where(
        SearchJob.status.in_(ACTIVE_STATUSES), SearchJob.deadline_at <= now, *conditions,
    ).execution_options(synchronize_session=False).values(status="failed", finished_at=now,
             errors={**{market: "Время выполнения задания истекло." for market in MARKETPLACES},
                     "job": "Время выполнения задания истекло."}))


def _request_data(payload: SearchRequest):
    validate_price_range(payload.min_price, payload.max_price)
    value = payload.text_or_url.strip()
    region, variant = payload.region.strip(), payload.price_variant.strip()
    if not value or not region or not variant:
        raise ValueError("Введите запрос, регион и вариант цены.")
    if looks_like_url(value):
        service = ParserService()
        scraper = next((scraper for scraper in service.scrapers.values()
                        if scraper.is_allowed_url(value) and scraper.card_id(value)), None)
        if scraper is None:
            raise ValueError("Нужна полная HTTPS-ссылка на карточку Ozon или Wildberries.")
        input_key = scraper.marketplace.lower() + ":" + scraper.card_id(value)
    else:
        input_key = " ".join(value.casefold().split())
    options = CollectionOptions.from_env()
    # Автовыбор только при отсутствии явно заданного режима.
    if payload.browser_ready and not os.getenv("PRICEMATCH_SCRAPER_MODE", "").strip():
        options = replace(options, mode="browser")
    match_settings = MatchingSettings()
    if options.mode not in ("live", "demo", "snapshot", "browser"):
        raise ValueError("Неизвестный режим сбора.")
    request = {
        "text_or_url": value, "limit": payload.limit,
        "min_price": format(payload.min_price.normalize(), "f") if payload.min_price is not None else None,
        "max_price": format(payload.max_price.normalize(), "f") if payload.max_price is not None else None,
        "region": region, "price_variant": variant, "mode": options.mode,
        "demo_run_ids": options.demo_run_ids(),
    }
    collection = {"options": asdict(options), "matching": match_settings.model_dump()}
    if options.mode == "browser":
        collection["browser_parser_version"] = BROWSER_PARSER_VERSION
    key_data = {
        **request, "text_or_url": input_key, "region": region.casefold(),
        "price_variant": variant.casefold(), "collection": collection,
    }
    key = hashlib.sha256(json.dumps(key_data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return request, collection, key


def enqueue_search(db: Session, owner_id: int, payload: SearchRequest) -> tuple[SearchJob, bool, bool]:
    request, collection, key = _request_data(payload)
    _advisory_lock(db, f"search-cache:{owner_id}:{key}")
    now = _now()
    conditions = (SearchJob.owner_id == owner_id, SearchJob.cache_key == key)
    _expire_jobs(db, now, *conditions)
    cached = db.scalar(select(SearchJob).where(
        *conditions, SearchJob.status == "done", SearchJob.finished_at >= now - CACHE_TTL,
    ).order_by(SearchJob.finished_at.desc()).limit(1))
    if cached is not None and not payload.refresh:
        db.commit()
        return cached, True, False
    active = db.scalar(select(SearchJob).where(
        *conditions, SearchJob.status.in_(ACTIVE_STATUSES),
    ).order_by(SearchJob.created_at.desc()).limit(1))
    if active is not None:
        db.commit()
        return active, False, False
    job = SearchJob(
        owner_id=owner_id, cache_key=key, request=request, collection_options=collection,
        status="queued", created_at=now, deadline_at=now + JOB_TIMEOUT,
        errors={market: None for market in MARKETPLACES},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, False, True


def get_search_job(db: Session, owner_id: int, job_id: str) -> SearchJob | None:
    _expire_jobs(db, _now(), SearchJob.id == job_id, SearchJob.owner_id == owner_id)
    db.commit()
    return db.scalar(select(SearchJob).where(SearchJob.id == job_id, SearchJob.owner_id == owner_id))


def job_response(job: SearchJob, cached: bool = False, *, db: Session | None = None) -> SearchJobResponse:
    result = job.result
    # Снимки заданий остаются неизменными, но удалённую карточку из кэша не показываем.
    if db is not None and result and job.request["mode"] in ("live", "browser"):
        keys = ("groups", "excluded")
        ids = {UUID(o["id"]) for key in keys for group in result[key] for o in group["offers"]}
        if ids:
            hidden = {str(value) for value in db.scalars(select(Offer.id).join(Product).where(
                Offer.id.in_(ids), Product.archived.is_(True)))}
            if hidden:
                result = dict(result)
                for key in keys:
                    result[key] = [g for g in result[key] if not any(o["id"] in hidden for o in g["offers"])]
                result["message"] = "Часть предложений скрыта администратором."

    return SearchJobResponse(
        job_id=job.id, status=job.status, cached=cached, request=job.request,
        created_at=_utc(job.created_at), started_at=_utc(job.started_at),
        finished_at=_utc(job.finished_at), deadline_at=_utc(job.deadline_at),
        errors=job.errors, result=result,
    )


def _start(job_id: str):
    with SessionLocal() as db:
        now = _now()
        _expire_jobs(db, now, SearchJob.id == job_id)
        started = db.execute(update(SearchJob).where(
            SearchJob.id == job_id, SearchJob.status == "queued",
        ).values(status="running", started_at=now))
        if started.rowcount != 1:
            db.commit()
            return None
        job = db.get(SearchJob, job_id)
        request, collection, deadline = job.request, job.collection_options, _utc(job.deadline_at)
        db.commit()
        return request, collection, deadline


def _fail(job_id: str, message: str) -> None:
    with SessionLocal() as db:
        db.execute(update(SearchJob).where(
            SearchJob.id == job_id, SearchJob.status.in_(ACTIVE_STATUSES),
        ).values(status="failed", finished_at=_now(),
                 errors={**{market: message for market in MARKETPLACES}, "job": message}))
        db.commit()


def _finish(job_id: str, collected: SearchInputResult) -> None:
    with SessionLocal() as db:
        job = db.scalar(select(SearchJob).where(SearchJob.id == job_id).with_for_update())
        if job is None or job.status != "running":
            return
        if _now() >= _utc(job.deadline_at):
            raise TimeoutError
        # Сериализуем запись одного каталога, чтобы две фоновые задачи
        # не создали дубликаты предложений или конкурирующие группы Product.
        _advisory_lock(db, "search-catalog:" + ("live" if job.request["mode"] in ("live", "browser") else "offline"))
        errors = {
            market: collected.results[market].error if market in collected.results
            else "Поиск не выполнен: исходная карточка недоступна."
            for market in MARKETPLACES
        }
        successful = {market for market in MARKETPLACES if errors[market] is None}
        groups, excluded = [], []
        saved_marketplaces = set()
        for source_groups, target in ((collected.groups, groups), (collected.excluded, excluded)):
            for group in source_groups:
                if _now() >= _utc(job.deadline_at):
                    raise TimeoutError
                try:
                    with db.begin_nested():
                        output = persist_group(db, group, run_id=job.id, observed_at=_utc(job.started_at))
                    target.append(output)
                    saved_marketplaces.update(item.marketplace for item in group.offers)
                except Exception:
                    logger.exception("Не удалось сохранить группу задания %s", job_id)
                    # Отдельные карточки всё ещё могут быть пригодны, даже если
                    # сохранение всей группы завершилось ошибкой.
                    errors["job"] = "Часть групп не удалось сохранить совместно."
                    for item in group.offers:
                        single = MatchGroup("uncertain", "none", 0,
                                            "Не удалось сохранить общую группу.", [item])
                        try:
                            with db.begin_nested():
                                output = persist_group(db, single, run_id=job.id, observed_at=_utc(job.started_at))
                            target.append(output)
                            saved_marketplaces.add(item.marketplace)
                        except Exception:
                            errors[item.marketplace] = "Не удалось сохранить часть предложений."
        if _now() >= _utc(job.deadline_at):
            raise TimeoutError
        available = successful & {market for market in MARKETPLACES if errors[market] is None}
        if all(error is None for error in errors.values()):
            job.status = "done"
        elif available or saved_marketplaces:
            job.status = "partial"
        else:
            job.status = "failed"
        job.errors = errors
        job.finished_at = _now()
        job.result = {
            "kind": collected.kind, "query": collected.query, "message": collected.message,
            "groups": groups, "excluded": excluded,
            "sources": {market: {
                "count": len(collected.results[market].items) if market in collected.results else 0,
                "error": errors[market],
            } for market in MARKETPLACES},
            "price_context": {
                "region": "default", "price_variant": "displayed",
                "note": "Сборщики извлекают отображаемые цены. Управление регионом и видом цены пока не подтверждено.",
            },
        }
        db.commit()


async def run_search_job(job_id: str, browser_pages: BrowserPages | None = None) -> None:
    """BackgroundTasks передаёт только ID; все сессии принадлежат самой задаче."""
    try:
        started = await asyncio.to_thread(_start, job_id)
        if started is None:
            return
        request, collection, deadline = started
        remaining = (deadline - _now()).total_seconds()
        if remaining <= 0:
            raise TimeoutError
        parser = ParserService(
            CollectionOptions(**collection["options"]), MatchingSettings(**collection["matching"]),
            browser_pages=browser_pages,
        )
        collected = await asyncio.wait_for(parser.search_input(
            request["text_or_url"], request["limit"],
            min_price=Decimal(request["min_price"]) if request["min_price"] is not None else None,
            max_price=Decimal(request["max_price"]) if request["max_price"] is not None else None,
        ), timeout=remaining)
        await asyncio.to_thread(_finish, job_id, collected)
    except TimeoutError:
        await asyncio.to_thread(_fail, job_id, "Время выполнения задания истекло.")
    except Exception:
        logger.exception("Ошибка фонового поиска %s", job_id)
        await asyncio.to_thread(_fail, job_id, "Не удалось обработать поисковое задание.")
