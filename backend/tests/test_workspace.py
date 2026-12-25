"""Проверки прав, списка сравнения и выбора режима сбора без сети."""
import unittest
from decimal import Decimal
from types import SimpleNamespace
import pytest
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.security import create_access_token, hash_password
from app.wsgi import application
from app.models import User, AdminLog
from app.scrapers.catalog import parse_search_html
from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper
from app.services import search_job_service as jobs


class TestCardPrices(unittest.TestCase):
    def test_wb_catalog(self):
        html = """<article class="product-card"><a href="/catalog/212/detail.aspx"></a>
        <span class="product-card__name">Nova Z9</span>
        <ins class="price__lower-price">2 999 ₽</ins><del>4 990 ₽</del></article>"""
        result = list(parse_search_html(WildberriesScraper(), html, "https://www.wildberries.ru/"))
        self.assertEqual(result[0].price, Decimal("2999"))

    def test_ozon_visible_title_outside_link(self):
        html = """<div class="tile-root"><a href="/product/nova-123/"></a>
        <span class="tsBody400Medium">Nova Z9</span>
        <span class="tsHeadline600Large">899 ₽</span></div>"""
        result = list(parse_search_html(OzonScraper(), html, "https://www.ozon.ru/"))
        self.assertEqual(result[0].price, Decimal("899"))

    def test_range_is_not_a_single_price(self):
        scraper = OzonScraper()
        data = {"name":"Mouse", "offers":{"lowPrice":100, "highPrice":200}}
        self.assertIsNone(scraper._convert_product(data, None).price)
        data["offers"]["highPrice"] = 100
        self.assertEqual(scraper._convert_product(data, None).price, Decimal("100"))


@pytest.fixture
def site(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "pm.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    def session():
        with factory() as db:
            yield db
    monkeypatch.setattr("app.core.database.get_db", session)
    monkeypatch.setattr(jobs, "SessionLocal", factory)
    monkeypatch.delenv("PRICEMATCH_SCRAPER_MODE", raising=False)
    with factory() as db:
        hashed = hash_password("local123")
        for i in [1, 2, 3]:
            db.add(User(id=i, username=f"user{i}", email=f"u{i}@example.com",
                        is_admin=i == 1, hashed_password=hashed))
        db.commit()
    with httpx.Client(transport=httpx.WSGITransport(app=application), base_url="http://testserver/api/v1/") as c:
        def headers(uid):
            return {"Authorization": "Bearer " + create_access_token({"sub":str(uid), "ver":0})}
        yield SimpleNamespace(c=c, a=headers(1), u=headers(2), other=headers(3), db=factory)
    engine.dispose()


def test_roles_and_revocation(site):
    c = site.c
    assert c.get("admin").status_code == 401
    assert c.get("admin", headers=site.u).status_code == 403
    assert c.get("admin", headers=site.a).status_code == 200
    data = {"active":False, "reason":"Спам"}
    assert c.patch("admin/users/1", json=data, headers=site.a).status_code == 409
    assert c.patch("admin/users/2", json=data, headers=site.u).status_code == 403
    assert c.patch("admin/users/2", json=data, headers=site.a).status_code == 204
    assert c.get("products/", headers=site.u).status_code == 401
    login = {"username":"user2", "password":"local123"}
    assert c.post("auth/login", json=login).status_code == 403
    assert c.patch("admin/users/2", json={"active":True}, headers=site.a).status_code == 204
    assert c.get("saved", headers=site.u).status_code == 401
    assert c.post("auth/login", json=login).status_code == 200
    with site.db() as db:
        assert db.query(AdminLog).count() == 2


def test_private_manual_comparison(site):
    c = site.c
    data = {"title":"Nova", "marketplace":"ozon", "price":"1.00"}
    for bad in ["0","-1","1.111","NaN"]:
        assert c.post("saved", json={**data,"price":bad}, headers=site.u).status_code == 422
    row = c.post("saved", json=data, headers=site.u).json()["id"]
    assert c.get("saved", headers=site.other).json() == []
    assert c.get("catalog", headers=site.u).json() == []
    assert c.delete(f"saved/{row}", headers=site.other).status_code == 404
    assert c.patch(f"saved/{row}", json={"target_price":3}, headers=site.other).status_code == 404
    assert c.delete(f"saved/{row}", headers=site.u).status_code == 204


def test_browser_catalog_archive_and_restore(site):
    c = site.c
    req = {"browser_ready":True, "text_or_url":"Nova"}
    job = c.post("search", headers=site.u, json=req).json()
    assert job["request"]["mode"] == "browser"
    path = "search/" + job["job_id"]
    html = """<div class="tile-root"><a href="/product/nova-124/"></a>
        <span class="tsBody400Medium">Nova Z9</span>
        <span class="tsHeadline600Large">899 ₽</span></div>"""
    pages = {"ozon":{"url":"https://www.ozon.ru/search/?text=Nova","html":html}}
    assert c.post(path+"/browser", headers=site.u, json=pages).status_code == 202
    status = c.get(path, headers=site.u).json()
    assert status["status"] == "partial"
    assert c.post("search", headers=site.u, json=req).json()["job_id"] != job["job_id"]
    pid = status["result"]["groups"][0]["product_id"]
    row = c.get("catalog?q=nova", headers=site.u).json()[0]
    offer = {"offer_id":row["offer_id"]}
    sid = c.post("saved", json=offer, headers=site.u).json()["id"]
    assert c.post("saved", json=offer, headers=site.u).status_code == 409
    assert c.patch(f"saved/{sid}", json={"target_price":900}, headers=site.u).status_code == 204
    assert c.get("saved", headers=site.u).json()[0]["reached"]
    url = "admin/products/"+pid
    assert c.patch(url, headers=site.u, json={"archived":True}).status_code == 403
    assert c.patch(url, headers=site.a, json={"archived":True}).status_code == 204
    assert c.get("catalog", headers=site.u).json() == []
    assert c.get("saved", headers=site.u).json() == []
    assert c.get(path, headers=site.u).json()["result"]["groups"] == []
    assert c.get("products/"+pid, headers=site.u).status_code == 404
    assert c.patch(url, headers=site.a, json={"archived":False}).status_code == 204
    assert c.get("saved", headers=site.u).json()[0]["id"] == sid


def test_title_match_requires_same_variant_and_model_code():
    from dataclasses import replace
    from tests.test_offer_matching import offer
    from app.services.offer_matching_service import compare_offers, MatchingSettings
    left = offer(title="Logitech G502 Black", brand=None, category=None, model=None)
    right = replace(left, marketplace="wildberries", title="G502 black", brand="Logitech")
    settings = MatchingSettings()
    assert compare_offers(left, right, settings).match_method == "title"
    for title in ("G502 White", "G502 X Black", "G502", "G503 Black"):
        assert compare_offers(left, replace(right, title=title), settings).status not in ("fuzzy", "exact")
    generic = replace(left, title="Классическая мышь")
    assert compare_offers(generic, replace(generic, marketplace="wildberries"), settings).status == "uncertain"


def test_registration_cannot_grant_admin(site):
    result = site.c.post("auth/register", json={"username":"testAdmin", "email":"test-admin@example.com",
                                                "password":"test1234", "is_admin":True})
    assert result.status_code == 201 and not result.json()["is_admin"]


def test_password_rotation(site):
    c = site.c
    change = {"current_password": "local123", "new_password": "другая фраза 24"}
    endpoint = "auth/change-password"
    assert c.post(endpoint, json=change).status_code == 401
    result = c.post(endpoint, headers=site.a, json=change)
    assert result.status_code == 200
    fresh = {"Authorization": "Bearer " + result.json()["access_token"]}
    assert c.get("auth/me", headers=site.a).status_code == 401
    assert c.get("admin", headers=fresh).status_code == 200
    profile = c.get("auth/me", headers=fresh).json()
    assert profile["created_at"] and "hashed_password" not in profile
    assert c.get("auth/me", headers=site.u).status_code == 200
    creds = {"username": "user1", "password": "local123"}
    assert c.post("auth/login", json=creds).status_code == 401
    creds["password"] = change["new_password"]
    assert c.post("auth/login", json=creds).status_code == 200


def test_rejected_password_change_preserves_session(site):
    for current, new in [("bad", "another1"), ("local123", "short"), ("local123", "local123"),
                         ("local123", "ю" * 37), ("local123", " " * 8)]:
        result = site.c.post("auth/change-password", headers=site.u,
                             json={"current_password": current, "new_password": new})
        assert result.status_code == 400
        assert new not in result.text
    assert site.c.get("auth/me", headers=site.u).status_code == 200

def test_product_matching_route(site):
    data={"name":"Test Keyboard K101"}
    c=site.c
    result=c.post("products/",headers=site.u,json=data)
    assert result.status_code==201
    match=c.post("products/matching",headers=site.u,json=data)
    assert match.status_code==200
    assert match.json()["matches"][0]["product"]["id"]==result.json()["id"]
