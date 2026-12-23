from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import Offer, PriceHistory, PriceSnapshot, Product, SearchRun
from app.scrapers.base import ParsedProduct
from app.services.scraping_service import save_parsed_product


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def product(price=Decimal("10000"), marketplace="Ozon"):
    return ParsedProduct(
        name="Nova R1", marketplace=marketplace, price=price,
        product_url="https://www.ozon.ru/product/demo-900000000001/",
        brand="Nova", model="R1", category="vacuum", gtin="00012345678901",
        variant_attributes={"color": "white"},
    )


def test_same_run_is_idempotent_and_different_runs_keep_same_price(db):
    observed_at = datetime(2026, 12, 18, 15, tzinfo=timezone(timedelta(hours=3)))
    first = save_parsed_product(db, product(), run_id="demo-1", is_demo=True, observed_at=observed_at)
    assert save_parsed_product(db, product(), run_id="demo-1", is_demo=True).id == first.id
    assert db.query(PriceSnapshot).count() == 1
    assert save_parsed_product(db, product(), run_id="demo-2", is_demo=True).id == first.id
    assert db.query(PriceSnapshot).count() == 2
    assert db.query(PriceHistory).count() == 1
    assert db.query(SearchRun).count() == 2
    assert db.query(Offer).count() == 1
    assert first.title == "Nova R1"
    assert first.gtin == "00012345678901"
    assert first.variant_attributes == {"color": "white"}
    assert db.get(SearchRun, "demo-1").observed_at.hour == 12


def test_replaying_old_run_does_not_restore_old_price(db):
    first = save_parsed_product(db, product(), run_id="demo-1", is_demo=True)
    save_parsed_product(db, product(Decimal("8500")), run_id="demo-3", is_demo=True)
    assert save_parsed_product(db, product(), run_id="demo-1", is_demo=True).price == Decimal("8500")
    assert db.query(PriceSnapshot).count() == 2
    assert db.query(PriceHistory).count() == 2
    assert first.id == db.query(Offer).one().id


def test_scope_and_case_insensitive_uniqueness(db):
    live = save_parsed_product(db, product(), run_id="live-1")
    demo = save_parsed_product(db, product(marketplace=" OZON "), run_id="demo-1", is_demo=True)
    assert demo.id != live.id and demo.product_id != live.product_id
    assert save_parsed_product(db, product(marketplace="ozon"), run_id="demo-2", is_demo=True).id == demo.id
    with pytest.raises(ValueError):
        save_parsed_product(db, product(), live.product_id, run_id="demo-3", is_demo=True)
    db.add(Offer(product_id=live.product_id, marketplace="OZON", external_id=live.external_id,
                 price=Decimal(1), currency="RUB", product_url=live.product_url))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.query(Product).count() == 2


@pytest.mark.parametrize("price", [None, Decimal("0"), Decimal("NaN"), Decimal("Infinity")])
def test_failed_collection_never_writes_snapshot(db, price):
    with pytest.raises(ValueError):
        save_parsed_product(db, product(price), run_id="failed", is_demo=True)
    assert db.query(Offer).count() == db.query(PriceSnapshot).count() == db.query(SearchRun).count() == 0
