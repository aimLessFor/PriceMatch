
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import Offer, Product, PriceHistory, SearchRun, PriceSnapshot
from app.scrapers.base import ParsedProduct
from app.scrapers.parser_service import ParserService


def extract_external_id(parsed: ParsedProduct) -> str | None:
    """
    Извлекает идентификатор товара из URL,
    если парсер не получил его непосредственно со страницы.
    """

    if parsed.external_id:
        return parsed.external_id

    if not parsed.product_url:
        return None

    marketplace = parsed.marketplace.strip().lower()
    if marketplace == "wb":
        marketplace = "wildberries"
    scraper = ParserService().scrapers.get(marketplace)
    return scraper.card_id(parsed.product_url) if scraper else None


def save_parsed_product(
    db: Session,
    parsed: ParsedProduct,
    product_id: UUID | None = None,
    *,
    run_id: str | None = None,
    observed_at: datetime | None = None,
    is_demo: bool | None = None,
    commit: bool = True,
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

    try:
        price = Decimal(str(parsed.price))
    except InvalidOperation:
        raise ValueError("Цена товара отсутствует или некорректна.")
    if not price.is_finite() or not 0 < price < 10**10 or price != price.quantize(Decimal("0.01")):
        raise ValueError("Цена товара отсутствует или некорректна.")

    if not parsed.product_url:
        raise ValueError("Ссылка на товар не указана.")

    external_id = extract_external_id(parsed)

    if not external_id:
        raise ValueError(
            "Не удалось определить ID товара из ссылки. "
            "Сохранение предложения невозможно."
        )

    marketplace = parsed.marketplace.strip().lower()
    if marketplace == "wb":
        marketplace = "wildberries"
    if marketplace not in ("ozon", "wildberries"):
        raise ValueError("Неизвестный маркетплейс.")
    if str(parsed.currency).strip().upper() != "RUB":
        raise ValueError("Поддерживаются только цены в рублях.")
    parsed.currency = "RUB"

    run_id = run_id if run_id is not None else parsed.run_id
    observed_at = observed_at if observed_at is not None else parsed.observed_at
    if parsed.source in ("demo", "snapshot") and is_demo is False:
        raise ValueError("Учебные снимки нельзя сохранить как реальные данные.")
    if is_demo is None:
        is_demo = parsed.source in ("demo", "snapshot")
    if parsed.gtin is not None and (not isinstance(parsed.gtin, str) or len(parsed.gtin) > 14):
        raise ValueError("GTIN должен быть строкой.")
    if parsed.variant_attributes is not None and not isinstance(parsed.variant_attributes, dict):
        raise ValueError("Признаки варианта должны быть объектом.")
    if observed_at is not None and observed_at.utcoffset() is None:
        raise ValueError("Время сбора должно содержать часовой пояс.")
    if run_id is not None and (not run_id.strip() or len(run_id) > 100):
        raise ValueError("Некорректный ID запуска.")

    try:
        run = db.scalar(select(SearchRun).where(SearchRun.id == run_id).with_for_update()) if run_id else None
        if run is None:
            run = SearchRun(id=run_id or str(uuid4()), is_demo=is_demo,
                            observed_at=observed_at or datetime.now(timezone.utc))
            db.add(run)
            db.flush()
        elif run.is_demo != is_demo:
            raise ValueError("Запуск относится к другому источнику данных.")
        elif observed_at is not None:
            stored_time = run.observed_at
            if stored_time.tzinfo is None:
                stored_time = stored_time.replace(tzinfo=timezone.utc)
            if stored_time != observed_at:
                raise ValueError("Время существующего запуска отличается.")

        target = None
        if product_id is not None:
            target = db.get(Product, product_id)
            if target is None or target.archived or target.is_demo != is_demo:
                raise ValueError("Товар не найден в выбранном источнике данных.")

        offer = db.scalar(select(Offer).where(
            func.lower(Offer.marketplace) == marketplace,
            Offer.external_id == external_id,
            Offer.is_demo == is_demo,
        ).with_for_update())
        if offer is not None:
            if offer.product.archived:
                raise ValueError("Товар удалён администратором.")
            if offer.currency != "RUB":
                raise ValueError("У существующего предложения другая валюта.")
            existing_snapshot = db.scalar(select(PriceSnapshot.id).where(
                PriceSnapshot.run_id == run.id, PriceSnapshot.offer_id == offer.id,
            ))
            if existing_snapshot is not None:
                if commit:
                    db.commit()
                return offer
            if offer.price != price:
                history_exists = db.scalar(
                    select(PriceHistory.id).where(PriceHistory.offer_id == offer.id).limit(1)
                )
                if history_exists is None:
                    db.add(PriceHistory(offer_id=offer.id, price=offer.price))
                offer.price = price
                db.add(PriceHistory(offer_id=offer.id, price=price))
        else:
            product = target
            if product is None:
                product = Product(
                    name=parsed.name.strip(), brand=parsed.brand, model=parsed.model,
                    category=parsed.category, is_demo=is_demo,
                )
                db.add(product)
                db.flush()
            offer = Offer(
                product_id=product.id, marketplace=marketplace, external_id=external_id,
                price=price, currency="RUB", product_url=parsed.product_url,
                is_available=True, is_demo=is_demo,
            )
            db.add(offer)
            db.flush()
            db.add(PriceHistory(offer_id=offer.id, price=price))

        offer.title = parsed.name
        offer.marketplace = marketplace
        for field in ("brand", "model", "category", "gtin", "variant_attributes"):
            value = getattr(parsed, field)
            if value is not None:
                setattr(offer, field, value)
        snapshot_time = run.observed_at
        if snapshot_time.tzinfo is None:
            snapshot_time = snapshot_time.replace(tzinfo=timezone.utc)
        db.add(PriceSnapshot(run_id=run.id, offer_id=offer.id, price=price,
                             currency="RUB", observed_at=snapshot_time))
        if commit:
            db.commit()
        else:
            db.flush()
        db.refresh(offer)
        return offer
    except Exception:
        if commit:
            db.rollback()
        raise
