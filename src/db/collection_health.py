"""수집 실행 이력. 정상 빈 응답, 부분 수집, 실패를 구분해 기록한다."""
import json
from datetime import datetime, timezone

DDL = """CREATE TABLE IF NOT EXISTS collection_health_runs (
    source TEXT NOT NULL, checked_at TEXT NOT NULL, status TEXT NOT NULL,
    basis TEXT, expected INTEGER, processed INTEGER, detail TEXT NOT NULL,
    PRIMARY KEY(source, checked_at)
)"""


def record(conn, source, status, *, basis=None, expected=None, processed=None, detail=None):
    conn.execute(DDL)
    conn.execute("INSERT INTO collection_health_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (source, datetime.now(timezone.utc).isoformat(), status, basis,
                  expected, processed, json.dumps(detail or {}, ensure_ascii=False)))
    conn.commit()


def insider_health(stats, market, since, targets):
    if market == "KR":
        pending = stats["pending"]
        read = stats["read"]
        status = "failed" if stats.get("list_failed") or stats.get("stopped") or (pending and not read) else "partial" if pending else "ok"
        return dict(status=status, basis=since, expected=read + pending, processed=read,
                    detail={"pending": pending, "buys": stats["buys"], "reports": stats["reports"],
                            "list_failed": bool(stats.get("list_failed"))})
    errors, no_cik = stats["errors"], stats["no_cik"]
    companies = stats["companies"]
    return dict(status="failed" if not companies else "partial" if errors or no_cik else "ok",
                basis=since, expected=targets, processed=companies,
                detail={"errors": errors, "no_cik": no_cik, "buys": stats["buys"]})


def screen_health(market, counts, rows, basis=None, source=None):
    expected = counts["requested"] - counts["excluded"]
    insufficient = [e for status, e in rows if status == "insufficient"]
    detail = dict(counts, insufficient=len(insufficient), source=source)
    detail["reasons"] = [{"symbol": e["symbol"], "name": e.get("name"), "reasons": e.get("red_flags") or []}
                         for e in insufficient]
    processed = len(rows)
    status = "failed" if not processed or processed > expected else "partial" if (
        processed != expected or insufficient or counts["price_missing"] or (market == "KR" and not basis)) else "ok"
    return dict(status=status, basis=basis, expected=expected, processed=processed, detail=detail)
