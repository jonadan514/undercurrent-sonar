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
    excluded = stats.get("excluded_delisted", [])
    expected = targets - len(excluded)
    status = ("failed" if not targets or (expected > 0 and not companies) or companies > expected
              else "partial" if errors or no_cik or companies != expected else "ok")
    return dict(status=status, basis=since, expected=expected, processed=companies,
                detail={"errors": errors, "no_cik": no_cik, "buys": stats["buys"],
                        "requested": targets, "excluded_delisted": len(excluded),
                        "excluded_delisted_symbols": excluded,
                        "unmapped_symbols": stats.get("unmapped_symbols", [])})


def screen_health(market, counts, rows, basis=None, source=None):
    expected = counts["requested"] - counts["excluded"]
    insufficient = [e for status, e in rows if status == "insufficient"]
    detail = dict(counts, insufficient=len(insufficient), source=source)
    issues = {i["symbol"]: i["kind"] for i in counts.get("collection_issues", []) if i.get("kind")}
    history = set()
    reasons = []
    for e in insufficient:
        symbol = e["symbol"]
        kind = issues.get(symbol) or e.get("collection_issue")
        if not kind:
            kind = "history_short" if "collection_issue" in e else "legacy_unverified"
        if kind == "history_short":
            history.add(symbol)
        else:
            issues[symbol] = kind
        reasons.append({"symbol": symbol, "name": e.get("name"), "reasons": e.get("red_flags") or [], "kind": kind})
    # 이전 실행의 상세 사유가 없는 누락도 정상으로 간주하지 않는다.
    for symbol in counts.get("missing_symbols", []):
        issues.setdefault(symbol, "legacy_unverified")
    detail.update(
        history_short=len(history),
        source_empty=sum(k == "source_empty" for k in issues.values()),
        unverified=sum(k == "legacy_unverified" for k in issues.values()),
        collection_failures=sum(k not in {"source_empty", "legacy_unverified"} for k in issues.values()),
        collection_issues=[{"symbol": s, "kind": k} for s, k in sorted(issues.items())],
        reasons=reasons,
    )
    processed = len(rows)
    status = "failed" if not processed or processed > expected else "partial" if (
        processed != expected or issues or counts["price_missing"] or (market == "KR" and not basis)) else "ok"
    return dict(status=status, basis=basis, expected=expected, processed=processed, detail=detail)
