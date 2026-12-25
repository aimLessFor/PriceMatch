from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models import Offer, Product, SearchRun, PriceSnapshot, PriceHistory
from app.services.insights import calculate, example, window
from tests.test_workspace import site

NOW = datetime(2026,12,23,10,10,tzinfo=timezone.utc)


def test_example():
    result = example(NOW)
    o = result["offers"][0]
    assert [o[k] for k in ("current","average","minimum","maximum","deviation","verdict")] == [
        108500,119900,106900,134990,-9.5,"good"]
    assert result["difference"] == -2990 and result["demo"]


def test_window_gaps_duplicate_and_future():
    start = window(NOW)
    assert start.astimezone(timezone.utc).isoformat()=="2026-11-23T21:00:00+00:00"
    data = calculate([(start-timedelta(seconds=1),1), (NOW,80), (start,120),
                      (start+timedelta(days=1),100),(NOW-timedelta(seconds=1),300),
                      (NOW+timedelta(seconds=1),2)], NOW)
    assert (data["checks"], data["days"], data["average"],data["maximum"]) == (4,3,100,300)
    assert data["values"] == [120,100]+[None]*27+[80]
    assert data["deviation"] == -20 and data["verdict"]=="good"


@pytest.mark.parametrize("price,label", [(95,"good"),(96,"normal"),(105,"high")])
def test_thresholds(price,label):
    values=[(NOW-timedelta(days=2),100),(NOW-timedelta(days=1),200-price),(NOW,price)]
    assert calculate(values,NOW)["verdict"]==label
    assert calculate(values,NOW,False)["current"] is None
    assert calculate(values,NOW+timedelta(days=2))["verdict"]=="stale"


def test_thin_data():
    assert calculate([],NOW)["average"] is None
    assert calculate([(NOW,150)],NOW)["deviation"] is None
    assert calculate([(NOW,150),(NOW-timedelta(days=1),500)],NOW)["verdict"]=="few"


def test_endpoint(site):
    c=site.c
    assert c.get("insights?demo=true").status_code==401
    def get(**params):
        return c.get("insights",headers=site.u,params=params)
    assert get(offer=str(uuid4())).status_code==404
    assert get().status_code==422
    assert get(demo=True).json()["offers"][0]["verdict"]=="good"
    assert get(demo=True,image=True).content.startswith(b"\x89PNG")
    now=datetime.now(timezone.utc)-timedelta(minutes=1)
    with site.db() as db:
        p=Product(name="Logitech G502")
        run=SearchRun(observed_at=now)
        a,b=[Offer(product=p,marketplace=m,price=Decimal(cost),external_id="42",
                   title=p.name,gtin="4006381333931",product_url="https://example.com/")
             for m,cost in [("Ozon","120"),("Wildberries","110")]]
        db.add_all([p,run,a,b])
        db.flush()
        ids=dict(offer=str(a.id),other=str(b.id))
        db.add(PriceSnapshot(run_id=run.id,offer_id=a.id,observed_at=now,price=a.price))
        db.add(PriceHistory(offer_id=b.id,recorded_at=now,price=b.price))
        db.commit()
        data=get(**ids).json()
        assert data["matched"] and data["difference"]==10
        assert data["offers"][1]["source"]=="changes"
        assert get(**ids,uncertain=True).json()["difference"] is None
        assert get(offer=a.id,other=a.id).status_code==422
        assert len(get(offer=a.id).json()["offers"])==1
        b.gtin="036000291452"
        db.commit()
        assert get(**ids).json()["difference"] is None
        p.archived=True
        db.commit()
        assert get(**ids).status_code==404

def test_sixty_days(site):
    c=site.c
    result=c.get("insights?demo=true&days=60",headers=site.u).json()
    assert len(result["dates"])==60
    assert result["offers"][0]["values"][:30]==[None]*30
    assert c.get("insights?demo=true&days=60&image=true",headers=site.u).content.startswith(b"\x89PNG")
    assert c.get("insights?demo=true&days=61",headers=site.u).status_code==422
    old=NOW-timedelta(days=45)
    assert calculate([(old,50),(NOW,100)],NOW,days=60)["average"]==75
