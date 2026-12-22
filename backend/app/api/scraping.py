
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.scrapers.parser_service import ParserService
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


def validate_product_url(marketplace: str, url: str) -> None:
    parsed_url = urlparse(url)

    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Необходимо указать корректную HTTPS-ссылку.",
        )

    if parsed_url.username or parsed_url.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ссылка содержит недопустимые данные.",
        )

    hostname = parsed_url.hostname.lower()

    allowed_domains = ALLOWED_DOMAINS[marketplace]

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

        if marketplace_status in (403, 498):
            message = (
                "Маркетплейс отклонил автоматический HTTP-запрос. "
                "Получение страницы этим способом недоступно."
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

    if not products:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Не удалось извлечь данные товара со страницы.",
        )

    parsed_product = next(
        (product for product in products if product.price is not None),
        None,
    )

    if parsed_product is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="На странице не удалось найти цену товара.",
        )

    if not extract_external_id(parsed_product):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Не удалось определить ID товара из ссылки.",
        )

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
