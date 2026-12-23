
import re

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product


FIELD_WEIGHTS = {
    "name": 0.60,
    "brand": 0.15,
    "model": 0.20,
    "category": 0.05,
}


def normalize_text(value: str | None) -> str: 
    """
    Нормализует текст перед сравнением:
    - приводит к нижнему регистру;
    - заменяет ё на е;
    - удаляет лишние символы;
    - убирает лишние пробелы.
    """

    if not value:
        return ""

    value = value.lower().replace("ё", "е")
    value = re.sub(r"[^a-zа-я0-9]+", " ", value)

    return " ".join(value.split())


def calculate_similarity(
    source: dict,
    candidate: Product,
) -> float:
    """
    Рассчитывает сходство между входящим товаром
    и товаром из базы данных.

    Результат: число от 0 до 100.
    """

    candidate_data = {
        "name": candidate.name,
        "brand": candidate.brand,
        "model": candidate.model,
        "category": candidate.category,
    }

    total_score = 0.0
    total_weight = 0.0

    for field, weight in FIELD_WEIGHTS.items():
        source_value = normalize_text(source.get(field))
        candidate_value = normalize_text(candidate_data[field])

        # Сравниваем только характеристики,
        # которые заполнены с обеих сторон.
        if not source_value or not candidate_value:
            continue

        field_score = fuzz.WRatio(
            source_value,
            candidate_value,
        )

        total_score += field_score * weight
        total_weight += weight

    if total_weight == 0:
        return 0.0

    return round(total_score / total_weight, 2)


def find_similar_products(
    db: Session,
    name: str,
    brand: str | None = None,
    model: str | None = None,
    category: str | None = None,
    limit: int = 5,
    is_demo: bool = False,
) -> list[dict]:
    """
    Находит наиболее похожие товары в базе данных.

    Не связывает и не объединяет товары автоматически.
    Только возвращает кандидатов с оценкой сходства.
    """

    source = {
        "name": name,
        "brand": brand,
        "model": model,
        "category": category,
    }

    products = db.scalars(
        select(Product).where(Product.is_demo == is_demo, Product.archived.is_(False))
    ).all()

    matches = []

    for product in products:
        score = calculate_similarity(
            source=source,
            candidate=product,
        )

        if score < 40:
            continue

        matches.append({
            "product": product,
            "score": score,
        })

    matches.sort(
        key=lambda item: item["score"],
        reverse=True,
    )

    return matches[:limit]
