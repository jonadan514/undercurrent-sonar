"""국고채 금리(3년·10년)를 한국은행 ECOS에서 받아 JSON으로 떨어뜨린다 (2026-12-24, KRX 대체).

KRX 정보데이터시스템이 12/14부터 로그인(비밀번호 변경 요구)으로 막히고 12/25 회원제 개편으로 계정이 파기돼
pykrx(fetch_kr_treasury_pykrx.py) 대신 쓴다. ECOS 817Y002 시장금리(일별) - 국고채(3년) 010200000·국고채(10년) 010210000.
KRX 장외 최종호가 수익률과 같은 값(12/1 3년 3.693% 양쪽 같음, 12/24 점검). 출력 형식은 pykrx 판과 같아 save_kr_treasury.py 그대로.
키: 환경 변수 ECOS_API_KEY(GitHub Secret). 거래일만 오므로 휴장일 반복 거르기는 필요 없다.

    python scripts/fetch_kr_treasury_ecos.py --out data/kr_treasury.json [--lookback-days 21]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta

import requests

TENORS = {"kr3y": "010200000", "kr10y": "010210000"}
STAT = "817Y002"
LOOKBACK_DAYS = 21
URL = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{start}/{end}/{stat}/D/{frm}/{to}/{item}"
PAGE = 1000


def _log(msg: str) -> None:
    print(f"[kr-treasury] {msg}", flush=True)


def parse(payload: dict) -> list[dict]:
    """ECOS 응답 -> [{date, value}] (최신이 앞). 데이터 없음(INFO-200)은 빈 목록, 그 밖의 오류는 예외."""
    if "StatisticSearch" in payload:
        out = []
        for r in payload["StatisticSearch"].get("row") or []:
            t, v = str(r.get("TIME") or ""), r.get("DATA_VALUE")
            if len(t) == 8 and v not in (None, ""):
                try:
                    out.append({"date": f"{t[:4]}-{t[4:6]}-{t[6:]}", "value": float(v)})
                except ValueError:
                    pass
        return sorted(out, key=lambda x: x["date"], reverse=True)
    res = payload.get("RESULT") or {}
    if str(res.get("CODE", "")).startswith("INFO-200"):
        return []
    raise RuntimeError(f"ECOS 오류 {res.get('CODE')}: {res.get('MESSAGE')}")


def fetch(key: str, lookback_days: int = LOOKBACK_DAYS, skip_days: int = 0) -> dict[str, list[dict]]:
    end = datetime.utcnow() + timedelta(hours=9) - timedelta(days=skip_days)   # KST
    start = end - timedelta(days=lookback_days)
    out: dict[str, list[dict]] = {}
    for name, item in TENORS.items():
        url = URL.format(key=key, start=1, end=PAGE, stat=STAT, frm=start.strftime("%Y%m%d"), to=end.strftime("%Y%m%d"), item=item)
        last = None
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=30)
                r.raise_for_status()
                out[name] = parse(r.json())
                break
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(5 * (attempt + 1))
        else:
            _log(f"{name} 조회 실패 {type(last).__name__}: {str(last)[:150]}")
            out[name] = []
    _log(f"{start:%Y-%m-%d}~{end:%Y-%m-%d} - " + ", ".join(f"{k} {len(v)}개" for k, v in out.items()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/kr_treasury.json")
    ap.add_argument("--lookback-days", type=int, default=LOOKBACK_DAYS)
    ap.add_argument("--skip-days", type=int, default=0, help="최근 며칠(달력일)은 건너뛴다")
    ap.add_argument("--sleep", type=float, default=0.0, help="(pykrx 판과 같은 인자 - 쓰지 않음)")
    args = ap.parse_args()
    key = os.environ.get("ECOS_API_KEY", "").strip()
    if not key:
        _log("ECOS_API_KEY 없음 - GitHub Secret에 한국은행 ECOS 인증키를 넣어야 한다")
        return 1
    data = fetch(key, args.lookback_days, args.skip_days)
    if not any(data.values()):
        _log("받은 값이 없음 - 파일을 쓰지 않는다")
        return 1
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"fetched_at": datetime.utcnow().isoformat(), "source": "ECOS", "items": data}, f, ensure_ascii=False, indent=1)
    for k, v in data.items():
        if v:
            _log(f"{k} 최근 {v[0]['date']} {v[0]['value']}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
