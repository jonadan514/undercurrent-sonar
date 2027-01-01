"""외부 호출·운영 DB 없이 캐시 역전, DART 장애, 위키 사명 오류를 재현한다."""
import json
import sqlite3
from unittest.mock import Mock

import pytest

from scripts import audit_kr_universe as audit
from scripts import collect_insider_trades as insider
from scripts import gen_kospi200_universe as gen
from scripts import kr_wiki_names as names
from scripts import select_kr_universe as selector


def sample(day, n=10):
    rows = [{"symbol": f"{i:06}", "name": str(i), "exchange": "KOSPI" if i else "KOSDAQ",
             "yf_symbol": f"{i:06}" + (".KS" if i else ".KQ"), "market_cap": selector.DEFAULT_CAP}
            for i in range(n)]
    return dict(items=rows, base_date=day, min_cap=selector.DEFAULT_CAP, count=n)


@pytest.fixture
def universe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("KR_MIN_CAP", "FETCH_RESULT", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(key, raising=False)
    selector.write(selector.TARGET, sample("20251224"))


@pytest.mark.parametrize("cached,fresh,expected", [
    ("20251204", None, "20251224"),
    ("20251226", "20251223", "20251226"),
    ("20251226", "20251229", "20251229"),
    ("20991231", "20250230", "20251224"),
])
def test_selection(universe, cached, fresh, expected):
    selector.write(selector.CACHE, sample(cached))
    if fresh:
        selector.write(selector.FRESH, sample(fresh))
    selector.main()
    for path in (selector.CACHE, selector.TARGET):
        assert selector.read(path)["base_date"] == expected


def test_swings_duplicates_corruption(universe):
    selector.write(selector.FRESH, sample("20251229", 6))
    bad = sample("20251226")
    bad["items"][1] = bad["items"][2]
    selector.write(selector.CACHE, bad)
    selector.main()
    assert selector.read(selector.TARGET)["base_date"] == "20251224"
    selector.TARGET.write_text("{")
    selector.main()
    assert selector.read(selector.TARGET)["base_date"] == "20251224"


def test_custom_threshold_isolated(universe, monkeypatch):
    monkeypatch.setenv("KR_MIN_CAP", "100")
    with pytest.raises(SystemExit):
        selector.main()
    selector.write(selector.FRESH, dict(sample("20251226"), min_cap=100))
    selector.main()
    assert not selector.CACHE.exists()


@pytest.fixture
def db(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.execute(insider.SEEN_DDL)
    conn.execute(insider.INSIDER_TRADES_DDL)
    monkeypatch.setattr(insider.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(insider.dart, "list_disclosures", Mock(return_value=[]))
    monkeypatch.setattr(insider.dart, "viewer_rows", Mock(return_value=[]))
    yield conn
    conn.close()


def report(i):
    return dict(stock_code="111770", corp_name="영원무역", report_nm=insider.KR_REPORT,
                rcept_no=str(i), rcept_dt="20251014")


def collect(db):
    return insider.collect_kr(db, ["111770"], 1, True)


def test_stop_and_recover_outside_window(db):
    dart = insider.dart
    dart.list_disclosures.return_value = [report(i) for i in range(17)] + [report(0)]
    stats = collect(db)
    assert insider._kr_failed(stats) and stats["pending"] == 17 and stats["new"] == 15
    assert not insider._seen(db, "KR")
    dart.list_disclosures.return_value = []
    dart.viewer_rows.return_value = ["장내매수(+) | 2026.10.15 | 보통주 | 100 | 30 | 130 | 1,322 | - | -"]
    stats = collect(db)
    assert stats["pending"] == 0 and stats["buys"] == 17
    dart.list_disclosures.return_value = [report(1)]
    assert collect(db)["new"] == 0
    assert db.execute("SELECT COUNT(*) FROM insider_trades").fetchone()[0] == 17


def test_partial_then_list_failure(db):
    dart = insider.dart
    dart.list_disclosures.return_value = [report(1), report(2)]
    dart.viewer_rows.side_effect = [["장내매도 | 10"], ["오류 페이지"]]
    stats = collect(db)
    assert stats["pending"] == 1 and stats["read"] == 1 and stats["buys"] == 0
    dart.list_disclosures.side_effect = RuntimeError("timeout")
    dart.viewer_rows.side_effect = [["장내매도 | 10"]]
    stats = collect(db)
    assert insider._kr_failed(stats) and stats["pending"] == 0


def test_one_failure_and_preview(db):
    insider.dart.list_disclosures.return_value = [report(1)]
    insider.collect_kr(db, ["111770"], 1, False)
    assert not db.execute("SELECT name FROM sqlite_master WHERE name='kr_insider_pending'").fetchall()
    assert insider._kr_failed(collect(db))


def test_wiki_pair(monkeypatch, tmp_path):
    response = Mock()
    response.text = '<td><a title="APR">에이피알</a></td><td>111770</td><td>소비재</td>'
    response.text += '<td><a title="영원무역">영원무역</a></td><td>139480</td><td>경기소비재</td>'
    response.text += '<td><a title="이마트">이마트</a></td><td>139480</td><td>생활소비재</td>'
    monkeypatch.setattr(audit.requests, "get", Mock(return_value=response))
    monkeypatch.setattr(names, "UNIVERSE", tmp_path / "sample.json")
    with pytest.raises(ValueError):
        audit.fetch_wiki_names()
    names.UNIVERSE.write_text(json.dumps({"items": [
        {"symbol": "111770", "name": "영원무역"}, {"symbol": "278470", "name": "에이피알"}]}))
    with pytest.raises(ValueError):
        audit.fetch_wiki_names()
    expected = {"278470": "에이피알", "111770": "영원무역", "139480": "이마트"}
    names.UNIVERSE.write_text(json.dumps({"items": [
        {"symbol": code, "name": name} for code, name in expected.items()]}))
    assert audit.fetch_wiki_names() == expected
    assert gen.fetch_kospi200() == [("278470", "에이피알", "소비재"),
                                    ("111770", "영원무역", "경기소비재"),
                                    ("139480", "이마트", "생활소비재")]
    assert names.verified_code("111770", "다른회사") == "111770"
    response.text += '<td><a title="기타">다른회사</a></td><td>111770</td><td>기타</td>'
    with pytest.raises(ValueError):
        audit.fetch_wiki_names()


def test_failed_fetch_not_published(universe, monkeypatch):
    monkeypatch.setenv("FETCH_RESULT", "failure")
    selector.write(selector.FRESH, sample("20251229"))
    selector.main()
    assert selector.read(selector.TARGET)["base_date"] == "20251224"


def test_queue_rotation(db):
    dart = insider.dart
    dart.list_disclosures.return_value = [report(1)]
    for _ in range(3):
        collect(db)
    dart.list_disclosures.return_value = [report(2)]
    dart.viewer_rows.reset_mock()
    dart.viewer_rows.return_value = ["장내매도 | 10"]
    assert collect(db)["pending"] == 0
    assert [call.args[0] for call in dart.viewer_rows.call_args_list] == ["2", "1"]


def test_queue_batches(db):
    dart = insider.dart
    dart.list_disclosures.return_value = [report(i) for i in range(121)]
    dart.viewer_rows.return_value = ["장내매도 | 10"]
    stats = collect(db)
    assert stats["read"] == 121 and stats["pending"] == 0


def test_workflow_cache_isolation():
    from pathlib import Path
    import subprocess
    import yaml

    workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name in ("weekly-watchlist", "theme-mapping", "quarterly-theme-mapping",
                 "audit-mapping-evidence", "theme-etf-perception"):
        config = yaml.safe_load((workflows / (name + ".yml")).read_text(encoding="utf-8"))
        steps = next(iter(config["jobs"].values()))["steps"]
        restore = next(i for i, step in enumerate(steps) if step.get("uses", "").startswith("actions/cache@"))
        select = next(i for i, step in enumerate(steps) if step.get("run") == "python -m scripts.select_kr_universe")
        assert restore < select and steps[restore]["with"]["path"] == str(selector.CACHE)
        for i, step in enumerate(steps):
            if step.get("id") == "fetch_kr":
                assert restore < i < select
                assert step["run"].count("--out .kr-fresh.json") == 2
                subprocess.run(["bash", "-n"], input=step["run"], text=True, check=True)


def test_turso_retry_after_interrupted_cleanup(turso_like_db):
    conn = turso_like_db
    conn.execute(insider.SEEN_DDL)
    assert insider._queue_kr(conn, [report(1)], set()) == [report(1)]
    conn.execute("UPDATE kr_insider_pending SET failures=1")
    assert insider._queue_kr(conn, [], set()) == [report(1)]
    insider._mark(conn, "KR", "1", 0, "2026-12-31")
    assert insider._queue_kr(conn, [report(1)], insider._seen(conn, "KR")) == []
