import pandas as pd
import pytest
from types import SimpleNamespace
from src.collectors import sec_client as sec, watchlist_collector as collector
from src.db import fundamentals_cache as cache
from src.db.collection_health import insider_health, screen_health
from scripts.alert_data_health import problems, message


@pytest.mark.parametrize("symbol,cik,effective", [("AES",874761,"2026-12-02"),("EA",712515,"2026-08-05")])
def test_delisted_and_historical(symbol,cik,effective):
    assert sec.insider_cik({},symbol,"2027-01-01") == (None,"delisted")
    assert sec.insider_cik({},symbol,effective) == (cik,"historical")
    assert sec.insider_cik({symbol:123},symbol,"2027-01-01") == (123,"active")


def test_unknown_and_class_share():
    assert sec.insider_cik({}, "UNKNOWN", "2027-01-01") == (None,"unmapped")
    assert sec.cik_for({"BRK-B": 1}," brk.b ") == 1
    assert sec.cik_for({"BRK.B": 1},"BRK-B") == 1


def test_empty_sec_index_is_failure(monkeypatch):
    monkeypatch.setattr(sec,"get",lambda *a: {})
    with pytest.raises(RuntimeError):
        sec.ticker_ciks(None)


def test_delisted_health():
    stats=dict(companies=904,errors=0,no_cik=0,buys=0,excluded_delisted=["AES","EA"])
    result=insider_health(stats,"US","2027-01-01",906)
    assert (result["expected"],result["processed"],result["status"]) == (904,904,"ok")
    stats.update(companies=903,no_cik=1,unmapped_symbols=["UNKNOWN"])
    result=insider_health(stats,"US","2027-01-01",906)
    assert result["status"] == "partial"
    assert result["detail"]["unmapped_symbols"] == ["UNKNOWN"]


def financials(n=1):
    frame = pd.DataFrame({pd.Timestamp(f"{2025-i}-12-31"): [10.0] for i in range(n)},index=["Revenue"])
    return dict(info={"symbol":"TEST","marketCap":1000},financials=frame,balance_sheet=frame.copy(),cashflow=frame.copy())


@pytest.mark.parametrize("periods,reason",[(0,"source_empty"),(1,""),(3,"")])
def test_financial_response(monkeypatch,periods,reason):
    data=financials(periods)
    monkeypatch.setattr(collector.yf,"Ticker",lambda _: SimpleNamespace(**data))
    assert collector.fetch_financials_with_status("TEST",retries=0)[1] == reason


def test_all_nan_is_empty(monkeypatch):
    data=financials()
    data["balance_sheet"][:]=float("nan")
    monkeypatch.setattr(collector.yf,"Ticker",lambda _: SimpleNamespace(**data))
    assert collector.fetch_financials_with_status("TEST",retries=0)[1] == "source_empty"


def test_invalid_response(monkeypatch):
    monkeypatch.setattr(collector.yf,"Ticker",lambda _: SimpleNamespace(info={}))
    assert collector.fetch_financials_with_status("TEST",retries=0) == (None,"invalid_response")


@pytest.mark.parametrize("error,reason",[(TimeoutError(),"fetch_error"),(collector.YFRateLimitError(),"rate_limited")])
def test_fetch_exception_not_empty(monkeypatch,error,reason):
    def fail(_):
        raise error
    monkeypatch.setattr(collector.yf,"Ticker",fail)
    monkeypatch.setattr(collector,"RATE_LIMIT_BACKOFF",[])
    assert collector.fetch_financials_with_status("TEST",retries=0) == (None,reason)


def test_empty_refresh_preserves_cache(turso_like_db,monkeypatch):
    conn=turso_like_db
    cache.ensure_schema(conn)
    item=dict(symbol="TEST",market="US",yf_symbol="TEST")
    state=collector._new_run_state()
    monkeypatch.setattr(collector,"fetch_financials_with_status",lambda _: (financials(3),""))
    collector._fetch_and_cache(conn,item,state)
    old=conn.execute("SELECT last_success_at FROM fetch_status WHERE ticker='TEST'").fetchone()[0]
    monkeypatch.setattr(collector,"fetch_financials_with_status",lambda _: (financials(0),"source_empty"))
    result=collector._fetch_and_cache(conn,item,state)
    assert item["collection_issue"] == "source_empty"
    assert collector.annual_coverage(result)["financials"] == 3
    assert conn.execute("SELECT status,last_success_at FROM fetch_status").fetchone() == ("source_empty",old)
    assert cache.get_cached_financials(conn,"TEST")["_fetch_status"] == "source_empty"
    assert cache.get_cached_financials_bulk(conn,["TEST"])["TEST"]["_fetch_status"] == "source_empty"


@pytest.mark.parametrize("kind,status,field",[(None,"ok","history_short"),("source_empty","partial","source_empty"),("fetch_error","partial","collection_failures"),("legacy_unverified","partial","unverified")])
def test_screen_categories(kind,status,field):
    counts=dict(requested=1,excluded=0,price_missing=0,collection_issues=[])
    rows=[("insufficient",dict(symbol="TEST",collection_issue=kind,red_flags=["손익계산서 1개년"]))]
    result=screen_health("US",counts,rows)
    assert result["status"] == status
    assert result["detail"][field] == 1
    assert result["detail"]["insufficient"] == 1


def test_cached_failure_even_with_passing_rows():
    counts=dict(requested=1,excluded=0,price_missing=0,collection_issues=[dict(symbol="TEST",kind="rate_limited")])
    r=screen_health("US",counts,[("pass",dict(symbol="TEST"))])
    assert r["status"] == "partial" and r["detail"]["collection_failures"] == 1
    it=dict(r,key="x",label="재무",age_days=0,ok_days=7)
    assert problems({"items":[it]}) == [it]
    assert "수집 실패 1건" in message([it])
    assert problems({"items":[dict(it,status="ok")]}) == []

def test_cache_only_failure_retains_actual_reason(turso_like_db):
    cache.ensure_schema(turso_like_db)
    cache.upsert_fetch_status(turso_like_db,"TEST","US","2027-01-01","fetch_error")
    statuses={}
    result=cache.get_cached_financials_bulk(turso_like_db,["TEST"],statuses=statuses)
    assert result["TEST"] is None
    assert collector.financial_collection_issue(result["TEST"],statuses["TEST"]) == "fetch_error"


def test_legacy_empty_not_assumed_normal():
    assert collector.financial_collection_issue(financials(0),"ok") == "legacy_unverified"
    assert collector.financial_collection_issue(financials(0),"source_empty") == "source_empty"
    assert collector.financial_collection_issue(financials(1),"ok") is None


def test_collect_us_exclusions_and_unknown(monkeypatch):
    from scripts import collect_insider_trades as insider
    monkeypatch.setattr(insider.sec,"session",lambda: None)
    monkeypatch.setattr(insider.sec,"ticker_ciks",lambda _: {"A":123})
    monkeypatch.setattr(insider.sec,"get",lambda *a, **k: {"filings":{"recent":{}}})
    stats=insider.collect_us(None,["A","AES","EA","UNKNOWN"],"2027-01-01",False)
    assert stats["companies"] == 1 and stats["no_cik"] == 1
    assert stats["excluded_delisted"] == ["AES","EA"]
    assert stats["unmapped_symbols"] == ["UNKNOWN"]
