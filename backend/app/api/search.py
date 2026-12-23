from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.search import BrowserPage, BrowserPages, SearchJobResponse, SearchRequest
from app.scrapers.catalog import CollectionOptions
from app.scrapers.parser_service import ParserService
from app.scrapers.search_input import counterpart_query
from app.services.search_job_service import (
    enqueue_search, get_search_job, job_response, run_search_job,
)


router = APIRouter(prefix="/search", tags=["Search"])


@router.post("", response_model=SearchJobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_search(
    payload: SearchRequest, background_tasks: BackgroundTasks, response: Response,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    try:
        job, cached, created = enqueue_search(db, current_user.id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = job_response(job, cached, db=db)
    if created and job.request["mode"] != "browser":
        background_tasks.add_task(run_search_job, job.id)
    elif cached:
        response.status_code = status.HTTP_200_OK
    return result


def browser_job(db: Session, owner_id: int, job_id: str):
    job = get_search_job(db, owner_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Поисковое задание не найдено.")
    if job.request["mode"] != "browser":
        raise HTTPException(status_code=409, detail="Задание не использует браузерный сбор.")
    return job


@router.post("/{job_id}/browser-preview")
async def preview_browser_product(job_id: str, page: BrowserPage, db: Session = Depends(get_db),
                                  current_user: User = Depends(get_current_user)):
    job = browser_job(db, current_user.id, job_id)
    if job.status != "queued":
        raise HTTPException(status_code=409, detail="Задание уже обрабатывается или завершено.")
    parser = ParserService(CollectionOptions(**job.collection_options["options"]),
                           browser_pages=BrowserPages(product=page))
    url = job.request["text_or_url"]
    scraper = next((s for s in parser.scrapers.values() if s.is_allowed_url(url) and s.card_id(url)), None)
    if scraper is None:
        raise HTTPException(status_code=400, detail="Задание не содержит ссылку на товар.")
    result = await scraper.get_product(url)
    if result.error or not result.items:
        return {"error": result.error or "Карточка недоступна.", "query": None}
    return {"error": None, "query": counterpart_query(result.items[0])}


@router.post("/{job_id}/browser", response_model=SearchJobResponse, status_code=202)
def submit_browser_pages(job_id: str, pages: BrowserPages, background_tasks: BackgroundTasks,
                         db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    job = browser_job(db, current_user.id, job_id)
    if job.status == "queued":
        background_tasks.add_task(run_search_job, job.id, pages)
    return job_response(job, db=db)


@router.get("/{job_id}", response_model=SearchJobResponse)
def read_search(job_id: str, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    job = get_search_job(db, current_user.id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Поисковое задание не найдено.")
    return job_response(job, db=db)
