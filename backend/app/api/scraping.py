
from urllib.parse import urlparse
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.scrapers.base import ParsedProduct
from app.scrapers.browser import RenderingError
from app.scrapers.parser_service import ParserService
from app.scrapers.search_input import SearchInputResult
from app.services.scraping_service import (
    extract_external_id,
    save_parsed_product,
)


router = APIRouter(prefix="/scraping", tags=["Scraping"])

parser_service = ParserService()

ALLOWED_DOMAINS = {
    "ozon": ("ozon.ru",),
    "wildberries": ("wildberries.ru",),
}


class ScrapingRequest(BaseModel):
    marketplace: str = Field(
        description="Площадка: ozon или wildberries"
    )
    url: str = Field(description="Ссылка на страницу товара")


class SnapshotRequest(ScrapingRequest):
    html: str = Field(description="Сохранённый HTML карточки товара")
    save: bool = False


class SearchInputRequest(BaseModel):
    text_or_url: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=20, ge=1, le=20)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)


@router.post("/search", response_model=SearchInputResult)
async def search_input(
    payload: SearchInputRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return await parser_service.search_input(
            payload.text_or_url, payload.limit, min_price=payload.min_price, max_price=payload.max_price,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def validate_product_url(marketplace: str, url: str) -> None:
    try:
        parsed_url = urlparse(url)
        port = parsed_url.port
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Необходимо указать корректную HTTPS-ссылку.",
        )

    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Необходимо указать корректную HTTPS-ссылку.",
        )

    if parsed_url.username is not None or parsed_url.password is not None or port not in (443, None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ссылка содержит недопустимые данные.",
        )

    hostname = parsed_url.hostname.lower()

    allowed_domains = ALLOWED_DOMAINS.get(marketplace, ())

    if not any(
        hostname == domain or hostname.endswith("." + domain)
        for domain in allowed_domains
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ссылка не соответствует выбранному маркетплейсу.",
        )


@router.post("/parse")
async def parse_product(
    payload: ScrapingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    marketplace = payload.marketplace.strip().lower()

    if marketplace not in ALLOWED_DOMAINS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Поддерживаются только Ozon и Wildberries.",
        )

    validate_product_url(marketplace, payload.url)

    try:
        products = await parser_service.fetch_product(
            marketplace,
            payload.url,
        )
    except httpx.HTTPStatusError as exc:
        marketplace_status = exc.response.status_code

        if marketplace_status in (401, 403, 429, 498):
            message = (
                "Маркетплейс отклонил автоматический HTTP-запрос. "
                "Откройте карточку и используйте расширение PriceMatch для браузера "
                "или локальный импорт backend/import_snapshot.py."
            )
        else:
            message = (
                "Маркетплейс вернул ошибку при загрузке страницы."
            )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "message": message,
                "marketplace_status": marketplace_status,
            },
        )
    except RenderingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось загрузить страницу маркетплейса.",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    return save_scraping_result(db, require_single_product(products))


@router.post("/import")
def import_snapshot(
    payload: SnapshotRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    marketplace = payload.marketplace.strip().lower()
    validate_product_url(marketplace, payload.url)
    scraper = parser_service.scrapers[marketplace]
    if not scraper.card_id(payload.url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нужна полная ссылка на карточку товара с артикулом.",
        )
    if not payload.html.strip():
        raise HTTPException(status_code=400, detail="HTML-файл пуст.")
    if len(payload.html.encode("utf-8")) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="HTML-файл превышает 10 МБ.")

    try:
        products = parser_service.parse_html(marketplace, payload.html, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    product = require_single_product(products)
    if payload.save:
        return save_scraping_result(db, product)

    return {
        "name": product.name,
        "marketplace": product.marketplace,
        "external_id": extract_external_id(product),
        "price": str(product.price),
        "currency": product.currency.strip().upper(),
    }


def require_single_product(products: list[ParsedProduct]) -> ParsedProduct:
    if not products:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Не удалось извлечь данные товара со страницы.",
        )

    if len(products) != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Найдено несколько товаров. Уточните ссылку.",
        )

    parsed_product = products[0]
    if parsed_product.price is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="На странице не удалось найти цену товара.",
        )

    if not extract_external_id(parsed_product):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Не удалось определить ID товара из ссылки.",
        )

    if str(parsed_product.currency).strip().upper() != "RUB":
        raise HTTPException(status_code=422, detail="Поддерживаются только цены в рублях.")

    return parsed_product


def save_scraping_result(db: Session, parsed_product: ParsedProduct) -> dict:
    try:
        offer = save_parsed_product(db, parsed_product)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    return {
        "message": "Товар успешно обработан.",
        "product": {
            "id": str(offer.product_id),
            "name": parsed_product.name,
            "brand": parsed_product.brand,
            "category": parsed_product.category,
        },
        "offer": {
            "id": str(offer.id),
            "marketplace": offer.marketplace,
            "external_id": offer.external_id,
            "price": str(offer.price),
            "currency": offer.currency,
            "product_url": offer.product_url,
            "is_available": offer.is_available,
        },
    }
