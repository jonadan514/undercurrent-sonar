"""코스피·코스닥 투자자별 순매수(일별)를 네이버 증권(Npay 증권) 지수 화면 JSON에서 받아 JSON으로 떨어뜨린다 (2026-12-24, KRX 대체).

KRX 정보데이터시스템이 막혀(12/14 로그인 비밀번호 변경 요구, 12/25 회원 파기) pykrx(fetch_kr_investor_flows_pykrx.py) 대신 쓴다.
옛 네이버 금융 투자자별 매매동향 페이지(sise/investorDealTrendDay)는 'HTTP 410 더 이상 제공되지 않습니다' - 지금 화면이 쓰는
m.stock.naver.com/api/index/{KOSPI|KOSDAQ}/trend?bizdate=YYYYMMDD 를 날짜마다 읽는다(키 없음, 지난 날짜도 됨 - 12/24 점검).
값은 억원 단위 문자열('+15,420') -> 원으로 바꿔 pykrx 판과 같은 형식으로 쓴다(save_kr_investor_flows.py 그대로).
휴장일은 세 값이 모두 0으로 와서 뺀다. 공식 공개 API가 아니라 화면 구조가 바뀌면 깨질 수 있다 - 그때는 받은 값 없음으로 실패한다.

    python scripts/fetch_kr_investor_flows_naver.py --out data/kr_investor_flows.json [--lookback-days 21]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta

import requests

MARKETS = ("KOSPI", "KOSDAQ")
FIELDS = {"foreign": "foreignValue", "institution": "institutionalValue", "individual": "personalValue"}
URL = "https://m.stock.naver.com/api/index/{market}/trend"
UA = {"User-Agent": "Mozilla/5.0"}
LOOKBACK_DAYS = 21
EOK = 100_000_000   # 억원 -> 원
SLEEP_SEC = 0.3


def _log(msg: str) -> None:
    print(f"[kr-flows] {msg}", flush=True)


def to_won(v) -> float | None:
    """'+15,420'(억원) -> 1.542e12(원). 비었거나 숫자가 아니면 None."""
    s = str(v or "").replace(",", "").replace("+", "").strip()
    try:
        return float(s) * EOK
    except ValueError:
        return None


def parse(market: str, payload: dict, want: str) -> list[dict]:
    """한 날짜 응답 -> rows. 응답 날짜가 요청과 다르거나(휴장·미래) 세 값이 모두 0이면 빈 목록."""
    if str(payload.get("bizdate")) != want:
        return []
    vals = {k: to_won(payload.get(f)) for k, f in FIELDS.items()}
    if all(not v for v in vals.values()):
        return []
    day = f"{want[:4]}-{want[4:6]}-{want[6:]}"
    return [{"date": day, "market": market, "investor": k, "value": v} for k, v in vals.items() if v is not None]


def fetch(lookback_days: int = LOOKBACK_DAYS) -> list[dict]:
    end = datetime.utcnow() + timedelta(hours=9)   # KST
    rows: list[dict] = []
    fails = 0
    for market in MARKETS:
        day = end
        got = 0
        while (end - day).days <= lookback_days:
            if day.weekday() < 5:
                ymd = day.strftime("%Y%m%d")
                try:
                    r = requests.get(URL.format(market=market), params={"bizdate": ymd}, headers=UA, timeout=20)
                    r.raise_for_status()
                    part = parse(market, r.json(), ymd)
                    rows += part
                    got += bool(part)
                except Exception as e:  # noqa: BLE001
                    fails += 1
                    _log(f"{market} {ymd} 조회 실패 {type(e).__name__}: {str(e)[:120]}")
                time.sleep(SLEEP_SEC)
            day -= timedelta(days=1)
        _log(f"{market} {got}거래일")
    if fails:
        _log(f"조회 실패 {fails}건")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/kr_investor_flows.json")
    ap.add_argument("--lookback-days", type=int, default=LOOKBACK_DAYS)
    args = ap.parse_args()
    rows = fetch(args.lookback_days)
    if not rows:
        _log("받은 값이 없음 - 파일을 쓰지 않는다")
        return 1
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"fetched_at": datetime.utcnow().isoformat(), "source": "naver", "rows": rows}, f, ensure_ascii=False, indent=1)
    last = max(r["date"] for r in rows)
    _log("최근 " + last + " " + ", ".join(f"{r['market']} {r['investor']} {r['value'] / EOK:+,.0f}억" for r in rows if r["date"] == last))
    return 0


if __name__ == "__main__":
    sys.exit(main())
