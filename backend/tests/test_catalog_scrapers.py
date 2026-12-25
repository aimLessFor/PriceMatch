import asyncio
import json
from decimal import Decimal

import httpx
import pytest

from app.scrapers.ozon import OzonScraper
from app.scrapers.wildberries import WildberriesScraper
from app.scrapers.parser_service import ParserService


OZON = "https://www.ozon.ru/product/demo-900000000001/"
WB = "https://www.wildberries.ru/catalog/800000000001/detail.aspx"


def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Локальный режим попытался обратиться к сети")
    monkeypatch.setattr(httpx, "AsyncClient", forbidden)


def write_demo(folder, market, url, sku):
    item = {
        "marketplace": market, "external_id": sku, "title": "Робот-пылесос Nova R1",
        "brand": "Nova", "model": "R1", "category": "vacuum", "gtin": "00012345678901",
        "attributes": {"color": "white"}, "price": "10000.25", "currency": "RUB",
        "url": url, "source": "synthetic",
    }
    unrelated = dict(item, title="Apple iPhone", model="16", category="phone",
                     url=url.replace(sku, "111"), external_id="111")
    data = {"run_id": "demo-1", "observed_at": "2026-12-18T12:00:00Z",
            "items": [item, item, unrelated]}
    (folder / f"{market}.json").write_text(json.dumps(data), encoding="utf-8")


def test_demo_filters_words_deduplicates_and_never_uses_network(tmp_path, monkeypatch):
    run = tmp_path / "run1"
    run.mkdir()
    write_demo(run, "ozon", OZON, "900000000001")
    write_demo(run, "wildberries", WB, "800000000001")
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "demo")
    monkeypatch.setenv("PRICEMATCH_CASES_DIR", str(tmp_path))
    monkeypatch.setenv("PRICEMATCH_CASE_RUN", "run1")
    no_network(monkeypatch)
    results = asyncio.run(ParserService().search("робот пылесос"))
    for result in results.values():
        assert result.error is None
        assert len(result.items) == 1
        item = result.items[0]
        assert item.price == Decimal("10000.25")
        assert item.gtin == "00012345678901"
        assert item.attributes == {"color": "white"}
        assert item.source == "demo" and item.run_id == "demo-1"
        assert item.observed_at.utcoffset().total_seconds() == 0
    result = asyncio.run(OzonScraper().search("несуществующий товар"))
    assert result.items == [] and result.error is None
    assert asyncio.run(OzonScraper().get_product(OZON)).items[0].external_id == "900000000001"
    assert asyncio.run(WildberriesScraper().get_product(WB)).items[0].source == "demo"
    assert asyncio.run(WildberriesScraper().get_product(OZON)).error
    assert asyncio.run(ParserService().fetch_product("ozon", OZON))[0].run_id == "demo-1"


def test_missing_demo_source_does_not_stop_other_source(tmp_path, monkeypatch):
    run = tmp_path / "run1"
    run.mkdir()
    write_demo(run, "ozon", OZON, "900000000001")
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "demo")
    monkeypatch.setenv("PRICEMATCH_CASES_DIR", str(tmp_path))
    monkeypatch.setenv("PRICEMATCH_CASE_RUN", "run1")
    no_network(monkeypatch)
    result = asyncio.run(ParserService().search("Nova", limit=1))
    assert len(result["ozon"].items) == 1
    assert result["wildberries"].error and not result["wildberries"].items


def markup(item):
    return '<script type="application/ld+json">' + json.dumps(item) + '</script>'


@pytest.mark.parametrize("scraper, html, url, title, price, brand", [
    (OzonScraper(), '<div class="tile-root g9w_22"><a class="tile-clickable-element" href="/product/perchatki-yutredi-1-para-5955361677/"></a>'
     '<span class="c36_0_2-a1 tsHeadline500Medium">298 ₽</span><span class="tsBodyControl400Small">6 990 ₽</span>'
     '<a class="tile-clickable-element" href="/product/perchatki-yutredi-1-para-5955361677/"><span class="tsBody500Medium">Перчатки ЮТРЕДИ, 1 пара</span></a></div>',
     'https://www.ozon.ru/', 'Перчатки ЮТРЕДИ, 1 пара', '298', None),
    (OzonScraper(), '<div class="tile-root"><span class="tsHeadline500Medium">1 047 ₽</span>'
     '<span class="tsBodyControl400Small">3 000 ₽</span><a class="tile-clickable-element" href="/product/balaklava-rockbros-1-sht-4673191307/">'
     '<span class="tsBody500Medium">Балаклава ROCKBROS, 1 шт</span></a></div>',
     'https://www.ozon.ru/', 'Балаклава ROCKBROS, 1 шт', '1047', None),
    (WildberriesScraper(), '<div class="catalogCard--KV2df abRedesignSnippetOnHome--Fx8kf">'
     '<a data-testid="product-card-link" href="/catalog/1094494909/detail.aspx"></a>'
     '<ins data-testid="product-card-current-price">908&nbsp;₽</ins><del>1&nbsp;250&nbsp;₽</del>'
     '<span data-testid="productBrand">ENMY</span><span data-testid="productName">Внешний аккумулятор повербанк 20000 mah</span></div>',
     'https://www.wildberries.ru/', 'Внешний аккумулятор повербанк 20000 mah', '908', 'ENMY'),
])
def test_observed_card_markup(scraper, html, url, title, price, brand):
    from app.scrapers.catalog import parse_search_html
    result = list(parse_search_html(scraper, html, url))
    assert len(result) == 1
    assert (result[0].name, result[0].price, result[0].brand) == (title, Decimal(price), brand)


def test_visible_cards_reject_ambiguous_prices_and_old_price_only():
    from app.scrapers.catalog import parse_search_html
    card = '<div class="catalogCard--KV2df"><a data-testid="product-card-link" href="/catalog/123/detail.aspx"></a>' \
           '<span data-testid="productName">Example</span><del>1 250 ₽</del>{}</div>'
    for prices in ("", '<ins data-testid="product-card-current-price">900 ₽</ins>'
                       '<ins data-testid="product-card-current-price">800 ₽</ins>'):
        assert not list(parse_search_html(WildberriesScraper(), card.format(prices), "https://www.wildberries.ru/"))


def test_snapshot_search_and_card_are_parsed_separately(tmp_path, monkeypatch):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "snapshot")
    monkeypatch.setenv("PRICEMATCH_SNAPSHOT_DIR", str(tmp_path))
    no_network(monkeypatch)
    item = {"@type": "Product", "name": "Nova R1", "url": OZON,
            "brand": {"name": "Nova"}, "model": "R1", "gtin13": "0123456789012",
            "color": "white", "offers": {"price": "4990", "priceCurrency": "RUB"}}
    listing = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "item": item}, {"@type": "ListItem", "item": item},
        {"@type": "ListItem", "item": {"@type": "Product", "name": "Unknown price", "url": OZON}},
    ]}
    (tmp_path / "ozon-search.html").write_text(markup(listing), encoding="utf-8")
    (tmp_path / "ozon-900000000001.html").write_text(markup(item), encoding="utf-8")
    search = asyncio.run(OzonScraper().search("Nova"))
    assert search.error is None and len(search.items) == 1
    assert search.items[0].price == Decimal("4990")
    assert search.items[0].source == "snapshot"
    card = asyncio.run(OzonScraper().get_product(OZON))
    assert card.items[0].attributes == {"color": "white"}
    assert card.items[0].gtin == "0123456789012"
    (tmp_path / "ozon-search.html").write_text(markup(item), encoding="utf-8")
    assert asyncio.run(OzonScraper().search("Nova")).error


@pytest.mark.parametrize("blocked_code", [403, 498])
def test_live_sources_report_http_failure_independently(monkeypatch, blocked_code):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    original = httpx.AsyncClient
    urls = []
    def handler(request):
        urls.append(request.url)
        if request.url.host == "www.ozon.ru":
            return httpx.Response(blocked_code)
        item = {"@type": "Product", "name": "Nova R1", "url": WB, "offers": {"price": 9000}}
        return httpx.Response(200, text=markup({"@type": "ItemList", "itemListElement": [item]}))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(ParserService().search("Nova"))
    assert str(blocked_code) in result["ozon"].error
    assert "отклонил" in result["ozon"].error
    assert not result["ozon"].items
    assert result["wildberries"].items[0].price == Decimal("9000")
    assert len(urls) == 2


def test_live_search_reads_item_list_rendered_by_javascript(monkeypatch):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    item = {"@type": "Product", "name": "Nova R1", "url": WB,
            "offers": {"price": 9000, "priceCurrency": "RUB"}}
    listing = {"@type": "ItemList", "itemListElement": [item]}
    html = "<html><head></head><body><script>setTimeout(() => {" + (
        "const node = document.createElement('script');"
        "node.type = 'application/ld+json';"
        "node.textContent = " + json.dumps(json.dumps(listing)) + ";"
        "document.head.append(node);}, 300);</script></body></html>"
    )
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=html)), **kw))
    result = asyncio.run(WildberriesScraper().search("Nova"))
    assert result.error is None
    assert len(result.items) == 1
    assert result.items[0].price == Decimal("9000")


@pytest.fixture
def demo_catalog(tmp_path, monkeypatch):
    run = tmp_path / "run1"
    run.mkdir()
    write_demo(run, "ozon", OZON, "900000000001")
    write_demo(run, "wildberries", WB, "800000000001")
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "demo")
    monkeypatch.setenv("PRICEMATCH_CASES_DIR", str(tmp_path))
    monkeypatch.setenv("PRICEMATCH_CASE_RUN", "run1")
    no_network(monkeypatch)
    return run


@pytest.mark.parametrize("url, original, counterpart", [
    (OZON, "900000000001", "800000000001"),
    (WB + "?targetUrl=SN", "800000000001", "900000000001"),
])
def test_search_input_finds_other_marketplace_by_model(demo_catalog, url, original, counterpart):
    result = asyncio.run(ParserService().search_input(url))
    assert result.kind == "url"
    assert result.source.external_id == original
    assert result.pair.external_id == counterpart
    assert result.source.marketplace != result.pair.marketplace
    assert result.query == "Nova R1 white"
    assert original not in result.query
    assert result.message is None


def test_text_input_searches_both_sources(demo_catalog):
    result = asyncio.run(ParserService().search_input("робот-пылесос"))
    assert result.kind == "text"
    assert set(result.results) == {"ozon", "wildberries"}
    assert all(len(source.items) == 1 for source in result.results.values())


@pytest.mark.parametrize("url", [
    "https://example.com/product/900000000001/",
    "http://www.ozon.ru/product/900000000001/",
    "https://www.ozon.ru.evil.example/product/900000000001/",
    "https://www.ozon.ru@evil.example/product/900000000001/",
    "https://www.ozon.ru:8443/product/900000000001/",
    "https://www.ozon.ru/search/?text=Nova",
    "https://www.wildberries.ru/catalog/0/search.aspx",
    "www.ozon.ru/product/900000000001/",
    "https://www.ozon.ru/product/de\nmo-900000000001/",
])
def test_unsupported_link_is_rejected_before_collection(monkeypatch, url):
    no_network(monkeypatch)
    service = ParserService()
    # Даже поиск по тексту не должен вызываться для неверной ссылки.
    async def forbidden(*args, **kwargs):
        pytest.fail("Недопустимый адрес передан сборщику")
    for scraper in service.scrapers.values():
        monkeypatch.setattr(scraper, "get_product", forbidden)
        monkeypatch.setattr(scraper, "search", forbidden)
    with pytest.raises(ValueError, match="HTTPS"):
        asyncio.run(service.search_input(url))


def test_unknown_article_does_not_search_other_marketplace(demo_catalog, monkeypatch):
    service = ParserService()
    async def forbidden(*args, **kwargs):
        pytest.fail("Поиск без исходной карточки")
    monkeypatch.setattr(service.scrapers["wildberries"], "search", forbidden)
    result = asyncio.run(service.search_input("https://www.ozon.ru/product/999/"))
    assert result.source is None and result.pair is None
    assert "отсутствует" in result.message


def test_different_variant_is_not_a_pair(demo_catalog):
    file = demo_catalog / "wildberries.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    for item in data["items"][:2]:
        item["attributes"]["color"] = "black"
        item["title"] += " white"
    file.write_text(json.dumps(data), encoding="utf-8")
    result = asyncio.run(ParserService().search_input(OZON))
    assert result.source is not None
    assert result.results["wildberries"].items
    assert result.pair is None and "не найдена" in result.message


def test_phone_capacity_in_title_is_a_variant(demo_catalog):
    for market, capacity, url in (("ozon", "128 GB", OZON), ("wildberries", "256ГБ", WB)):
        file = demo_catalog / f"{market}.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        for item in data["items"]:
            item.update(title=f"Apple iPhone 16 {capacity}", brand=None, model="iPhone 16",
                        category="phone", gtin=None, attributes={})
        file.write_text(json.dumps(data), encoding="utf-8")
    result = asyncio.run(ParserService().search_input(OZON))
    assert "128 GB" in result.query
    assert result.pair is None and result.source is not None


def test_search_redirect_path_is_rejected_before_following(monkeypatch):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    original = httpx.AsyncClient
    visited = []
    def handler(request):
        visited.append(request.url)
        return httpx.Response(302, headers={"Location": OZON})
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(OzonScraper().search("Nova"))
    assert result.error and "перенаправление" in result.error.lower()
    assert len(visited) == 1 and visited[0].path == "/search/"


def test_search_input_api_returns_pair_without_second_url(demo_catalog, monkeypatch):
    import httpx
    from app.wsgi import application

    monkeypatch.setattr("app.web.Bearer.__call__", lambda self,request: object())
    with httpx.Client(transport=httpx.WSGITransport(app=application),base_url="http://testserver") as client:
        response = client.post("/api/v1/scraping/search", json={"text_or_url": WB})
        assert response.status_code == 200
        data = response.json()
        assert data["source"]["external_id"] == "800000000001"
        assert data["pair"]["external_id"] == "900000000001"
        assert data["pair"]["price"] == "10000.25"
        assert data["groups"][0]["status"] == "fuzzy"
        assert data["groups"][0]["match_method"] == "rapidfuzz"
        assert data["groups"][0]["score"] >= 85
        assert data["groups"][0]["reason"]
        limited = client.post("/api/v1/scraping/search",
                              json={"text_or_url": WB, "max_price": "10000"})
        assert limited.status_code == 200 and limited.json()["pair"] is None
        assert len(limited.json()["excluded"]) == 2
        invalid_range = client.post("/api/v1/scraping/search",
                                    json={"text_or_url": WB, "min_price": "100", "max_price": "1"})
        assert invalid_range.status_code == 400
        invalid = client.post("/api/v1/scraping/search", json={"text_or_url": "https://example.com/"})
        assert invalid.status_code == 400


def test_live_link_flow_follows_only_same_article_redirect(monkeypatch):
    monkeypatch.setenv("PRICEMATCH_SCRAPER_MODE", "live")
    original = httpx.AsyncClient
    visited = []
    redirected = OZON.replace("www.ozon.ru", "ozon.ru")
    product = {"@type": "Product", "name": "Nova R1 robot", "brand": "Nova", "model": "R1",
               "gtin13": "0123456789012", "color": "white", "offers": {"price": 4990}}

    def handler(request):
        visited.append(request.url)
        if str(request.url) == OZON:
            return httpx.Response(302, headers={"Location": redirected})
        if str(request.url) == redirected:
            return httpx.Response(200, text=markup(dict(product, url=redirected)))
        assert request.url.host == "www.wildberries.ru"
        assert request.url.path == "/catalog/0/search.aspx"
        assert request.url.params["search"] == "Nova R1 white"
        item = dict(product, url=WB)
        return httpx.Response(200, text=markup({"@type": "ItemList", "itemListElement": [item]}))

    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(ParserService().search_input(OZON))
    assert result.pair.external_id == "800000000001"
    assert len(visited) == 3
