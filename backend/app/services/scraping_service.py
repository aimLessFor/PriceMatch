
import re
from decimal import Decimal
from uuid import UUID
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Offer, Product, PriceHistory
from app.scrapers.base import ParsedProduct


def extract_external_id(parsed: ParsedProduct) -> str | None:
    """
    Извлекает идентификатор товара из URL,
    если парсер не получил его непосредственно со страницы.
    """

    if parsed.external_id:
        return parsed.external_id

    if not parsed.product_url:
        return None

    path = urlparse(parsed.product_url).path

    marketplace = parsed.marketplace.lower()

    if marketplace in ("wildberries", "wb"):
        match = re.search(r"/catalog/(\d+)", path)

        if match:
            return match.group(1)

    elif marketplace == "ozon":
        # Например: /product/name-123456789/
        match = re.search(r"-(\d{5,})(?:/|$)", path)

        if match:
            return match.group(1)

        # Альтернативный формат URL с числовым ID.
        match = re.search(r"/product/(\d+)", path)

        if match:
            return match.group(1)

    return None


def save_parsed_product(
    db: Session,
    parsed: ParsedProduct,
    product_id: UUID | None = None,
) -> Offer:
    """
    Сохраняет результат парсинга в PostgreSQL.

    Если предложение уже существует, обновляет его цену
    и сохраняет изменение в истории.

    Если предложения нет, создаёт Product и Offer.
    При передаче product_id использует существующий Product.
    """

    if not parsed.name or not parsed.name.strip():
        raise ValueError("Название товара не указано.")

    if parsed.price is None or parsed.price <= 0:
        raise ValueError("Цена товара отсутствует или некорректна.")

    if not parsed.product_url:
        raise ValueError("Ссылка на товар не указана.")

    external_id = extract_external_id(parsed)

    if not external_id:
        raise ValueError(
            "Не удалось определить ID товара из ссылки. "
            "Сохранение предложения невозможно."
        )

    marketplace = parsed.marketplace.strip()

    if marketplace.lower() == "ozon":
        marketplace = "Ozon"
    elif marketplace.lower() in ("wildberries", "wb"):
        marketplace = "Wildberries"
    else:
        raise ValueError(
            f"Неподдерживаемый маркетплейс: {marketplace}"
        )

    price = Decimal(str(parsed.price))

    try:
        # Проверяем, существует ли такое предложение.
        existing_offer = db.scalar(
            select(Offer).where(
                Offer.marketplace == marketplace,
                Offer.external_id == external_id,
            )
        )

        if existing_offer:
            # Цена не изменилась — историю не дублируем.
            if existing_offer.price == price:
                return existing_offer

            # Для старых предложений без истории
            # сначала сохраняем предыдущую цену.
            history_exists = db.scalar(
                select(PriceHistory.id)
                .where(PriceHistory.offer_id == existing_offer.id)
                .limit(1)
            )

            if history_exists is None:
                db.add(
                    PriceHistory(
                        offer_id=existing_offer.id,
                        price=existing_offer.price,
                    )
                )

            existing_offer.price = price

            db.add(
                PriceHistory(
                    offer_id=existing_offer.id,
                    price=price,
                )
            )

            db.commit()
            db.refresh(existing_offer)

            return existing_offer

        # Если передан ID существующего товара,
        # связываем предложение именно с ним.
        if product_id is not None:
            product = db.get(Product, product_id)

            if product is None:
                raise ValueError("Товар с указанным ID не найден.")

        else:
            # В первой версии не объединяем похожие товары
            # автоматически: создаём отдельную запись.
            product = Product(
                name=parsed.name.strip(),
                brand=parsed.brand,
                category=parsed.category,
            )

            db.add(product)
            db.flush()

        offer = Offer(
            product_id=product.id,
            marketplace=marketplace,
            external_id=external_id,
            price=price,
            currency=parsed.currency or "RUB",
            product_url=parsed.product_url,
            is_available=True,
        )

        db.add(offer)
        db.flush()

        # Сохраняем первоначальную цену.
        db.add(
            PriceHistory(
                offer_id=offer.id,
                price=price,
            )
        )

        db.commit()
        db.refresh(offer)

        return offer

    except Exception:
        db.rollback()
        raise
