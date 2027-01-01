import json
from src.db.collection_health import DDL, record, insider_health, screen_health
from scripts.alert_data_health import problems, message


def test_dart_normal_empty_and_partial_and_failure(memory_db):
    for read, pending, list_failed, expected_status in [(0,0,False,"ok"),(83,9,False,"partial"),(0,9,False,"failed"),(8,0,True,"failed")]:
        stats = dict(read=read,pending=pending,list_failed=list_failed,buys=0,reports=0)
        result = insider_health(stats,"KR","2027-01-01",310)
        assert result["status"] == expected_status
        record(memory_db,"insider_kr",**result)
    assert memory_db.execute("select count(*) from collection_health_runs").fetchone()[0] == 4


def test_screen_missing_and_structural_reasons(turso_like_db):
    counts = dict(requested=4,excluded=1,no_financials=1,price_missing=0)
    rows = [("pass", {"symbol":"A"}),("insufficient",{"symbol":"B","red_flags":["재무 데이터 없음"]})]
    result = screen_health("KR", counts, rows, "2026-12-30", "data/kr_universe.json")
    assert result["expected"] == 3 and result["processed"] == 2 and result["status"] == "partial"
    record(turso_like_db, "screen_kr", **result)
    detail = json.loads(turso_like_db.execute("select detail from collection_health_runs").fetchone()[0])
    assert detail["reasons"][0]["symbol"] == "B"
    assert detail["insufficient"] == 1 and detail["no_financials"] == 1


def test_screen_normal_and_zero_and_unverified():
    counts = dict(requested=2,excluded=1,no_financials=0,price_missing=0)
    rows = [("fail", {"symbol":"A"})]
    assert screen_health("KR",counts,rows,"2026-12-30")["status"] == "ok"
    assert screen_health("KR",counts,rows)["status"] == "partial"
    assert screen_health("KR",counts,[])["status"] == "failed"


def test_us_errors_visible():
    stats = dict(errors=1,no_cik=0,companies=10,buys=0)
    assert insider_health(stats,"US","2027-01-01",10)["status"] == "partial"


def test_alert_partial_details_and_escaping():
    item = dict(key="x",label="기업 <A>",status="partial",age_days=0,ok_days=4,basis="2026-12-30",
                expected=92, processed=83, detail={"pending":9})
    assert problems({"items":[item]}) == [item]
    text = message([item])
    assert "미처리 9건" in text and "83/92" in text and "&lt;A&gt;" in text


def test_no_spurious_kosdaq_retry(monkeypatch):
    # Yahoo 호출은 모두 가짜 응답으로 대체한다. CI에는 yfinance가 설치되어 있다.
    import importlib
    import sys
    import types
    if importlib.util.find_spec("yfinance") is None:
        yf = types.ModuleType("yfinance")
        exceptions = types.ModuleType("yfinance.exceptions")
        exceptions.YFRateLimitError = type("YFRateLimitError", (Exception,), {})
        monkeypatch.setitem(sys.modules, "yfinance", yf)
        monkeypatch.setitem(sys.modules, "yfinance.exceptions", exceptions)
    from src.collectors import watchlist_collector as collector
    calls = []
    def fetch(symbol):
        calls.append(symbol)
        return None, "no_data"
    monkeypatch.setattr(collector, "fetch_financials_with_status", fetch)
    monkeypatch.setattr(collector, "upsert_fetch_status", lambda *a, **k: None)
    monkeypatch.setattr(collector, "get_cached_financials", lambda *a: None)
    conn = types.SimpleNamespace(commit=lambda: None)
    item = dict(market="KR", symbol="088980", yf_symbol="088980.KS", universe_verified_exchange=True)
    assert collector._fetch_and_cache(conn, item, collector._new_run_state()) is None
    assert calls == ["088980.KS"]
    calls.clear()
    item["universe_verified_exchange"] = False
    assert collector._fetch_and_cache(conn, item, collector._new_run_state()) is None
    assert calls == ["088980.KS", "088980.KQ"]
