import json
from decimal import Decimal
import pytest
from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper

URL = "https://www.ozon.ru/product/mouse-123456/"
WB = "https://www.wildberries.ru/catalog/999999/detail.aspx"

def html(*items):
    return '<script type="application/ld+json">' + json.dumps(items) + '</script>'

def item(price, sku="123456"):
    return {"@type":"Product", "name":"Mouse", "sku":sku, "offers":{"price":price}}

@pytest.mark.parametrize("price", ["4 990 ₽", "4\u00a0990,00 руб.", "4\u202f990 RUB", 4990])
def test_money(price):
    assert OzonScraper().parse_html(html(item(price)), URL)[0].price == Decimal(4990)

@pytest.mark.parametrize("price", ["NaN", "Infinity", "0", "-2", "1 2", "500–600", "1.555", "10000000000"])
def test_invalid_money(price):
    assert OzonScraper().parse_html(html(item(price)), URL)[0].price is None

def test_missing_offer():
    data = item(1)
    data["offers"] = None
    tags = '<meta property="og:title" content="Mouse"><meta itemprop="price" content="123">'
    assert OzonScraper().parse_html(html(data)+tags, URL)[0].price == 123

def test_recommendation():
    assert OzonScraper().parse_html(html(item(1,"8888"), item(700)), URL)[0].price == 700

def test_mismatch():
    with pytest.raises(ValueError):
        WildberriesScraper().parse_html(html(item(1)), WB)

def test_ambiguous():
    with pytest.raises(ValueError):
        OzonScraper().parse_html(html(item(1),item(2)), URL)

def test_unavailable():
    data = item(100)
    data["offers"]["availability"] = "https://schema.org/OutOfStock"
    with pytest.raises(ValueError):
        OzonScraper().parse_html(html(data), URL)

def test_import_and_link(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import Base, get_db
    from app.models import Offer, PriceHistory
    from app.services.scraping_service import save_parsed_product
    engine = create_engine("sqlite:///" + str(tmp_path / "test.db"))
    Base.metadata.create_all(engine)
    def session():
        with Session(engine) as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides, get_db, session)
    with Session(engine) as db:
        def save(price):
            return save_parsed_product(db, OzonScraper().parse_html(html(item(price)), URL)[0])
        first = save(4990)
        pid = first.product_id
        first.marketplace = "Ozon"
        db.commit()
        assert save(4990).id == first.id
        assert save(3990).id == first.id
        assert db.query(Offer).count() == 1
        assert db.query(PriceHistory).count() == 2
        second = save_parsed_product(db, WildberriesScraper().parse_html(html(item(4490,"999999")), WB)[0])
        oid = second.id
    from app.api.auth import get_current_user
    from types import SimpleNamespace
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: SimpleNamespace(is_admin=True))
    with TestClient(app) as client:
        for _ in range(2):
            assert client.post(f"/api/v1/products/{pid}/offers/{oid}/link").status_code == 200
        data = client.get(f"/api/v1/products/{pid}/comparison").json()
        assert len(data["offers"]) == 2
        assert Decimal(data["savings_percent"]) == Decimal("11.14")
    engine.dispose()
