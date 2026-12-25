from asgiref.sync import async_to_sync
from ninja import Router, Status
from sqlalchemy.orm import Session

from app.schemas.search import (
    BrowserPage,
    BrowserPages,
    SearchJobResponse,
    SearchRequest,
)
from app.scrapers.catalog import CollectionOptions
from app.scrapers.parser_service import ParserService
from app.scrapers.search_input import counterpart_query
from app.services.search_job_service import (
    enqueue_search,
    get_search_job,
    job_response,
    run_search_job,
)
from app.web import ApiError, submit

router = Router(tags=["search"])


@router.post("", response={200: SearchJobResponse, 202: SearchJobResponse})
def create_search(request, payload: SearchRequest):
    db = request.db
    current_user = request.auth
    try:
        job, cached, created = enqueue_search(db, current_user.id, payload)
    except ValueError as exc:
        raise ApiError(status_code=400, detail=str(exc)) from exc
    result = job_response(job, cached, db=db)
    if created and job.request["mode"] != "browser":
        submit(run_search_job, job.id)
    elif cached:
        return Status(200, result)
    return Status(202, result)


def browser_job(db: Session, owner_id: int, job_id: str):
    job = get_search_job(db, owner_id, job_id)
    if job is None:
        raise ApiError(status_code=404, detail="Поисковое задание не найдено.")
    if job.request["mode"] != "browser":
        raise ApiError(status_code=409, detail="Задание не использует браузерный сбор.")
    return job


@router.post("/{job_id}/browser-preview")
def preview_browser_product(request, job_id: str, page: BrowserPage):
    db = request.db
    current_user = request.auth
    job = browser_job(db, current_user.id, job_id)
    if job.status != "queued":
        raise ApiError(
            status_code=409, detail="Задание уже обрабатывается или завершено."
        )
    parser = ParserService(
        CollectionOptions(**job.collection_options["options"]),
        browser_pages=BrowserPages(product=page),
    )
    url = job.request["text_or_url"]
    scraper = next(
        (
            s
            for s in parser.scrapers.values()
            if s.is_allowed_url(url) and s.card_id(url)
        ),
        None,
    )
    if scraper is None:
        raise ApiError(status_code=400, detail="Задание не содержит ссылку на товар.")
    result = async_to_sync(scraper.get_product)(url)
    if result.error or not result.items:
        return {"error": result.error or "Карточка недоступна.", "query": None}
    return {"error": None, "query": counterpart_query(result.items[0])}


@router.post("/{job_id}/browser", response={202: SearchJobResponse})
def submit_browser_pages(request, job_id: str, pages: BrowserPages):
    db = request.db
    current_user = request.auth
    job = browser_job(db, current_user.id, job_id)
    if job.status == "queued":
        submit(run_search_job, job.id, pages)
    return Status(202, job_response(job, db=db))


@router.get("/{job_id}", response=SearchJobResponse)
def read_search(request, job_id: str):
    db = request.db
    current_user = request.auth
    job = get_search_job(db, current_user.id, job_id)
    if job is None:
        raise ApiError(status_code=404, detail="Поисковое задание не найдено.")
    return job_response(job, db=db)
