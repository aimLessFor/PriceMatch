import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.core.database import Base, get_db
from app.main import app
from app.models import Offer, PriceHistory, Product


URL = "https://www.wildberries.ru/catalog/999999/detail.aspx"
HTML = '<meta property="og:title" content="Demo Mouse M100"><meta property="product:price:amount" content="4490"><meta property="product:price:currency" content="RUB">'


@pytest.fixture
def client_and_engine(monkeypatch):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)

    def get_test_db():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_snapshot_preview_and_save(client_and_engine, monkeypatch):
    client, engine = client_and_engine
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: object())
    payload = {"marketplace": "wildberries", "url": URL, "html": HTML}
    preview = client.post("/api/v1/scraping/import", json=payload)
    assert preview.status_code == 200
    assert preview.json()["external_id"] == "999999"
    assert preview.json()["price"] == "4490"
    with Session(engine) as db:
        assert db.query(Product).count() == 0
        assert db.query(Offer).count() == 0
        assert db.query(PriceHistory).count() == 0

    for _ in range(2):
        saved = client.post("/api/v1/scraping/import", json={**payload, "save": True})
        assert saved.status_code == 200
        assert saved.json()["offer"]["external_id"] == "999999"
    with Session(engine) as db:
        assert db.query(Product).count() == 1
        assert db.query(Offer).count() == 1
        assert db.query(PriceHistory).count() == 1


@pytest.mark.parametrize("url, html", [
    ("https://example.com/catalog/999999/detail.aspx", HTML),
    ("https://www.wildberries.ru/", HTML),
    (URL, '<meta property="og:title" content="Demo Mouse M100">'),
    (URL, HTML.replace('RUB', 'USD')),
    (URL, HTML + '<meta itemprop="price" content="3990">'),
])
def test_snapshot_rejects_invalid_data(client_and_engine, monkeypatch, url, html):
    client, engine = client_and_engine
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: object())
    response = client.post("/api/v1/scraping/import", json={"marketplace": "wildberries", "url": url, "html": html, "save": True})
    assert response.status_code in (400, 422)
    with Session(engine) as db:
        assert db.query(Product).count() == 0
        assert db.query(Offer).count() == 0
        assert db.query(PriceHistory).count() == 0


def test_snapshot_requires_login(client_and_engine):
    client, _ = client_and_engine
    response = client.post("/api/v1/scraping/import", json={"marketplace": "wildberries", "url": URL, "html": HTML})
    assert response.status_code == 401
