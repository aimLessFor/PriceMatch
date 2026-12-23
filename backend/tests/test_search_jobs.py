import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.core.database import Base, get_db
from app.main import app
from app.models import Offer, PriceHistory, PriceSnapshot, Product, SearchJob, User
from app.schemas.search import SearchRequest
from app.scrapers.parser_service import ParserService
from app.services import search_job_service as jobs
from app.services.search_persistence import savings


OZON_URL = "https://www.ozon.ru/product/demo-900000000001/"
WB_URL = "https://www.wildberries.ru/catalog/800000000001/detail.aspx"


def write_run(root, number, *, ozon=10000, wb=9000, include_wb=True):
    directory = root / f"run{number}"
    directory.mkdir()
    for market, price, article, url in (
        ("ozon", ozon, "900000000001", OZON_URL),
        ("wildberries", wb, "800000000001", WB_URL),
    ):
        if market == "wildberries" and not include_wb:
            continue
        data = {"run_id": f"demo-{number}", "observed_at": f"2026-12-{17 + number}T12:00:00Z",
                "items": [{"marketplace": market, "title": "Acme R1 робот-пылесос",
                           "external_id": article, "brand": "Acme", "model": "R1",
                           "category": "vacuum", "gtin": "4006381333931", "price": price,
                           "currency": "RUB", "url": url}]}
        (directory / f"{market}.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def job_client(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        db.add_all([User(id=1, username="test1", email="test1@example.test", hashed_password="test"),
                    User(id=2, username="test2", email="test2@example.test", hashed_password="test")])
        db.commit()
    opened = {"request": [], "worker": []}

    def request_session():
        with factory() as db:
            opened["request"].append(db)
            yield db

    def worker_session():
        db = factory()
        opened["worker"].append(db)
        return db

    user = SimpleNamespace(id=1)
    monkeypatch.setitem(app.dependency_overrides, get_db, request_session)
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: user)
    monkeypatch.setattr(jobs, "SessionLocal", worker_session)
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "demo")
    monkeypatch.setenv("PRICEMATCH_CASES_DIR", str(tmp_path))
    monkeypatch.setenv("PRICEMATCH_CASE_RUN", "run1")
    def forbidden(*args, **kwargs):
        pytest.fail("Учебный режим не должен обращаться к сети")
    monkeypatch.setattr(httpx, "AsyncClient", forbidden)
    with TestClient(app) as client:
        yield client, factory, tmp_path, user, opened
    engine.dispose()


def submit(client, **request):
    response = client.post("/api/v1/search", json={"text_or_url": "Acme R1", **request})
    assert response.status_code in (200, 202), response.text
    return response.json()


def get_job(client, job_id):
    response = client.get(f"/api/v1/search/{job_id}")
    assert response.status_code == 200
    return response.json()


def browser_page(market, query=None, price=10000):
    url = OZON_URL if market == "ozon" else WB_URL
    item = {"@type": "Product", "name": "Acme R1", "url": url, "brand": "Acme",
            "model": "R1", "gtin13": "4006381333931", "offers": {"price": price, "priceCurrency": "RUB"}}
    if query is not None:
        item = {"@type": "ItemList", "itemListElement": [item]}
        url = ("https://www.ozon.ru/search/?" + urlencode({"text": query}) if market == "ozon" else
               "https://www.wildberries.ru/catalog/0/search.aspx?" + urlencode({"search": query}))
    return {"url": url, "html": '<script type="application/ld+json">' + json.dumps(item) + '</script>'}


def test_browser_search_uses_submitted_html_and_cache(job_client, monkeypatch):
    client, factory, _, user, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "browser")
    job = submit(client)
    assert get_job(client, job["job_id"])["status"] == "queued"
    path = f'/api/v1/search/{job["job_id"]}/browser'
    pages = {"ozon": browser_page("ozon", "Acme R1"), "wildberries": browser_page("wildberries", "Acme R1", 9000)}
    user.id = 2
    assert client.post(path, json=pages).status_code == 404
    user.id = 1
    assert client.post(path, json=pages).status_code == 202
    result = get_job(client, job["job_id"])
    assert result["status"] == "done"
    group = result["result"]["groups"][0]
    assert group["difference_rub"] == "1000.00"
    assert group["ozon"]["source"] == "browser"
    assert submit(client)["cached"]
    assert client.post(path, json=pages).status_code == 202
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 2
        assert not db.query(Offer).first().is_demo


@pytest.mark.parametrize("market, other", [("ozon", "wildberries"), ("wildberries", "ozon")])
def test_browser_url_uses_server_counterpart_query(job_client, monkeypatch, market, other):
    client, _, _, _, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "browser")
    product = browser_page(market)
    job = submit(client, text_or_url=product["url"])
    path = f'/api/v1/search/{job["job_id"]}/browser'
    preview = client.post(path + "-preview", json=product)
    assert preview.json() == {"query": "Acme R1", "error": None}
    assert client.post(path, json={"product": product, other: browser_page(other, "Acme R1", 9000)}).status_code == 202
    result = get_job(client, job["job_id"])
    assert result["status"] == "done" and result["result"]["groups"][0]["match_method"] == "gtin"


def test_browser_search_rejects_wrong_query_and_missing_price(job_client, monkeypatch):
    client, factory, _, _, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "browser")
    job = submit(client)
    pages = {"ozon": browser_page("ozon", "unrelated"), "wildberries": browser_page("wildberries", "Acme R1", None)}
    assert client.post(f'/api/v1/search/{job["job_id"]}/browser', json=pages).status_code == 202
    assert get_job(client, job["job_id"])["status"] == "failed"
    with factory() as db:
        assert db.query(Offer).count() == 0
        assert db.query(PriceSnapshot).count() == 0


def test_browser_search_uses_prices_from_linked_cards(job_client, monkeypatch):
    client, factory, _, _, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "browser")
    job = submit(client)
    source = browser_page("wildberries", "Acme R1")
    source["html"] = "<html></html>"
    source["cards"] = [browser_page("wildberries", price=9000), browser_page("ozon"),
                       browser_page("wildberries", price=None)]
    pages = {"ozon": browser_page("ozon", "Acme R1"), "wildberries": source}
    assert client.post(f'/api/v1/search/{job["job_id"]}/browser', json=pages).status_code == 202
    result = get_job(client, job["job_id"])
    assert result["status"] == "done"
    assert result["result"]["sources"]["wildberries"]["count"] == 1
    assert result["result"]["groups"][0]["difference_rub"] == "1000.00"
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 2


@pytest.mark.parametrize("destination, accepted", [
    ("https://www.ozon.ru/category/acme-r1/", True),
    ("https://www.ozon.ru/category/acme-r1-12345/", True),
    ("https://www.ozon.ru/category/another/?text=Acme+R1", True),
    ("https://www.ozon.ru/category/other/", False),
    ("https://www.ozon.ru/category/acme-r1/?text=other", False),
    ("https://www.ozon.ru/", False),
    ("https://example.test/category/acme-r1/", False),
    ("https://www.ozon.ru/category/smartfony-15502/apple-26303000/?brand_was_predicted=true&category_was_predicted=true&deny_category_prediction=true&text=Acme+R1", True),
    ("https://www.ozon.ru/category/smartfony-15502/apple-26303000/?text=other", False),
    ("https://www.ozon.ru/category/smartfony-15502/apple-26303000/", False),
    ("https://www.ozon.ru/category/smartfony-15502/apple-26303000/extra/?text=Acme+R1", False),
])
def test_browser_category_redirect_preserves_search(job_client, monkeypatch, destination, accepted):
    client, _, _, _, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "browser")
    job = submit(client)
    ozon = browser_page("ozon", "Acme R1")
    ozon["url"] = destination
    pages = {"ozon": ozon, "wildberries": browser_page("wildberries", "Acme R1", 9000)}
    assert client.post(f'/api/v1/search/{job["job_id"]}/browser', json=pages).status_code == 202
    result = get_job(client, job["job_id"])
    assert result["status"] == ("done" if accepted else "partial")
    assert result["result"]["sources"]["ozon"]["count"] == int(accepted)


def test_job_cache_snapshots_and_stable_product(job_client, monkeypatch):
    client, factory, root, _, opened = job_client
    write_run(root, 1)
    write_run(root, 2)
    write_run(root, 3, ozon=8500)
    initial = submit(client)
    assert initial["status"] == "queued" and not initial["cached"]
    result = get_job(client, initial["job_id"])
    assert result["status"] == "done"
    assert result["started_at"] and result["finished_at"]
    group = result["result"]["groups"][0]
    product_id = group["product_id"]
    assert group["match_method"] == "gtin"
    assert group["ozon"]["url"] == OZON_URL and group["wildberries"]["url"] == WB_URL
    assert group["ozon"]["model"] == "R1" and group["ozon"]["brand"] == "Acme"
    assert group["difference_rub"] == "1000.00" and group["savings_percent"] == "10.00"
    repeat = submit(client, text_or_url=" ACME  R1 ")
    assert repeat["cached"] and repeat["job_id"] == initial["job_id"]
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 2
        assert db.query(Product).count() == 1
    for field in ({"region": "Москва"}, {"price_variant": "card"}, {"min_price": "1.00"}, {"limit": 1}):
        new = submit(client, **field)
        assert not new["cached"] and new["job_id"] != initial["job_id"]
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 2  # один и тот же учебный run_id
    for number in (2, 3):
        monkeypatch.setenv("PRICEMATCH_CASE_RUN", f"run{number}")
        new = submit(client)
        assert not new["cached"]
        group = get_job(client, new["job_id"])["result"]["groups"][0]
        assert group["product_id"] == product_id
    assert group["difference_rub"] == "500.00" and group["savings_percent"] == "5.56"
    with factory() as db:
        assert db.query(Product).count() == 1
        assert db.query(Offer).count() == 2
        assert db.query(PriceSnapshot).count() == 6
        assert db.query(PriceHistory).count() == 3
    snapshots = client.get(f"/api/v1/offers/{group['ozon']['id']}/snapshots")
    assert snapshots.status_code == 200
    assert [item["price"] for item in snapshots.json()] == ["10000.00", "10000.00", "8500.00"]
    assert opened["worker"] and not set(opened["worker"]) & set(opened["request"])


def test_partial_then_pair_reuses_original_product(job_client, monkeypatch):
    client, factory, root, _, _ = job_client
    write_run(root, 1, include_wb=False)
    write_run(root, 2)
    initial = submit(client, text_or_url=OZON_URL)
    result = get_job(client, initial["job_id"])
    assert result["status"] == "partial" and result["errors"]["wildberries"]
    group = result["result"]["groups"][0]
    assert group["ozon"]["url"] == OZON_URL and group["wildberries"] is None
    assert group["difference_rub"] is None and group["savings_percent"] is None
    product_id = group["product_id"]
    monkeypatch.setenv("PRICEMATCH_CASE_RUN", "run2")
    result = get_job(client, submit(client, text_or_url=WB_URL)["job_id"])
    assert result["status"] == "done" and result["result"]["groups"][0]["product_id"] == product_id
    with factory() as db:
        assert db.query(Product).count() == 1
        assert db.query(PriceSnapshot).count() == 3


def test_expired_cache_creates_new_job_and_owner_scope(job_client):
    client, factory, root, user, _ = job_client
    write_run(root, 1)
    initial = submit(client)
    with factory() as db:
        job = db.get(SearchJob, initial["job_id"])
        job.finished_at = datetime.now(timezone.utc) - timedelta(minutes=11)
        db.commit()
    new = submit(client)
    assert new["job_id"] != initial["job_id"] and not new["cached"]
    user.id = 2
    assert client.get(f"/api/v1/search/{new['job_id']}").status_code == 404
    assert submit(client)["job_id"] != new["job_id"]


def test_queued_coalescing_and_expiry(job_client):
    client, factory, root, _, _ = job_client
    write_run(root, 1)
    with factory() as db:
        first, cached, created = jobs.enqueue_search(db, 1, SearchRequest(text_or_url="Acme R1"))
        second, cached, created_again = jobs.enqueue_search(db, 1, SearchRequest(text_or_url="Acme R1"))
        assert first.id == second.id and not cached and not created_again
        assert created
        first.deadline_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        job_id = first.id
    expired = get_job(client, job_id)
    assert expired["status"] == "failed" and expired["finished_at"]
    asyncio.run(jobs.run_search_job(job_id))
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 0


def test_timeout_and_both_sources_failed(job_client, monkeypatch):
    client, factory, _, _, _ = job_client
    result = get_job(client, submit(client)["job_id"])
    assert result["status"] == "failed"
    assert result["errors"]["ozon"] and result["errors"]["wildberries"]
    monkeypatch.setattr(jobs, "JOB_TIMEOUT", timedelta(seconds=1))
    async def stalled(*args, **kwargs):
        await asyncio.sleep(5)
    monkeypatch.setattr(ParserService, "search_input", stalled)
    timed_out = get_job(client, submit(client, text_or_url="another query")["job_id"])
    assert timed_out["status"] == "failed" and timed_out["started_at"]
    assert "истекло" in timed_out["errors"]["job"]
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 0


def test_savings_rounding():
    assert savings({"price": "1.00"}, {"price": "3.00"}) == ("2.00", "66.67")
    assert savings({"price": "1.00"}, None) == (None, None)


def test_fresh_live_collection_saves_unchanged_prices_after_cache_expiry(job_client, monkeypatch):
    from app.scrapers.catalog import CatalogOffer, CatalogResult
    from app.scrapers.search_input import SearchInputResult
    from app.services.offer_matching_service import match_offers

    client, factory, _, _, _ = job_client
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    calls = []

    async def collected(self, query, limit=20, **kwargs):
        calls.append(query)
        offers = [
            CatalogOffer(market, article, "Acme R1", "Acme", "R1", "vacuum",
                         "4006381333931", {}, Decimal(price), "RUB", url,
                         datetime.now(timezone.utc), "live")
            for market, article, price, url in (
                ("ozon", "900000000001", "10000", OZON_URL),
                ("wildberries", "800000000001", "9000", WB_URL),
            )
        ]
        return SearchInputResult("text", query,
                                 {offer.marketplace: CatalogResult(offer.marketplace, [offer])
                                  for offer in offers}, groups=match_offers(offers, query).groups)

    monkeypatch.setattr(ParserService, "search_input", collected)
    first = submit(client)
    product_id = get_job(client, first["job_id"])["result"]["groups"][0]["product_id"]
    assert submit(client)["cached"] and len(calls) == 1
    with factory() as db:
        db.get(SearchJob, first["job_id"]).finished_at = datetime.now(timezone.utc) - timedelta(minutes=11)
        db.commit()
    second = submit(client)
    assert not second["cached"] and len(calls) == 2
    assert get_job(client, second["job_id"])["result"]["groups"][0]["product_id"] == product_id
    with factory() as db:
        assert db.query(PriceSnapshot).count() == 4
        assert db.query(PriceHistory).count() == 2
