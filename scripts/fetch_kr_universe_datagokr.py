"""한국 유니버스(코스피·코스닥 시가총액 하한 이상)를 공공데이터포털 '금융위원회_주식시세정보'에서 받아 JSON으로 (2026-12-24, KRX 대체).

KRX 정보데이터시스템이 막혀(12/14 로그인 비밀번호 변경 요구, 12/25 회원 파기) pykrx(fetch_kr_universe_pykrx.py) 대신 쓴다.
같은 한국거래소 시세를 금융위원회가 하루 1회(기준일 다음 영업일 오후 1시 이후) 올린다 - 주간 유니버스에는 충분하다.
출력 형식·우선주 규칙·시총 하한은 pykrx 판과 같다(check_kr_universe_change.py·watchlist_collector 그대로).
키: 환경 변수 DATA_GO_KR_KEY(GitHub Secret, 포털의 '일반 인증키' - Decoding 키. Encoding 키를 넣어도 풀어서 쓴다).

    python scripts/fetch_kr_universe_datagokr.py --out data/kr_universe.json [--date YYYYMMDD] [--min-cap 300000000000]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from urllib.parse import unquote

import requests

URL = "https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo"
MIN_CAP_DEFAULT = 300_000_000_000   # fetch_kr_universe_pykrx.py와 같다(3000억)
SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}
PAGE = 1000
_PREF_NAME = re.compile(r"우(B|\(전환\))?$")
BACK_DAYS = 7   # 기준일 자료가 아직 안 올라왔으면 하루씩 앞으로(최대 영업일 7일)


def _log(msg: str) -> None:
    print(f"[kr_universe] {msg}", flush=True)


def _is_common_share(code: str) -> bool:
    return code.endswith("0")


def service_key() -> str:
    k = os.environ.get("DATA_GO_KR_KEY", "").strip()
    return unquote(k) if "%" in k else k   # Encoding 키를 넣었으면 풀어서 - requests가 다시 인코딩한다


def parse(payload: dict) -> tuple[list[dict], int]:
    """응답 -> (item 목록, totalCount). 결과 코드가 00이 아니면 예외(키 오류·호출 한도 등)."""
    resp = payload.get("response") or {}
    head = resp.get("header") or {}
    if str(head.get("resultCode", "00")) != "00":
        raise RuntimeError(f"data.go.kr {head.get('resultCode')}: {head.get('resultMsg')}")
    body = resp.get("body") or {}
    items = (body.get("items") or {}).get("item") or []
    if isinstance(items, dict):
        items = [items]
    return items, int(body.get("totalCount") or 0)


def fetch_day(key: str, bas_dt: str, market: str) -> list[dict]:
    out, page = [], 1
    while True:
        params = {"serviceKey": key, "numOfRows": PAGE, "pageNo": page, "resultType": "json", "basDt": bas_dt, "mrktCls": market}
        last = None
        for attempt in range(3):
            try:
                r = requests.get(URL, params=params, timeout=60)
                r.raise_for_status()
                items, total = parse(r.json())
                break
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f"{market} {bas_dt} 조회 실패: {type(last).__name__} {str(last)[:200]}")
        out += items
        if not items or len(out) >= total:
            return out
        page += 1


def to_items(rows: list[dict], market: str, min_cap: int) -> tuple[list[dict], list[str], list[str]]:
    items, dropped, mismatched = [], [], []
    for r in rows:
        if str(r.get("mrktCtg") or market).upper() != market:
            continue
        code = str(r.get("srtnCd") or "").lstrip("A").strip()
        name = str(r.get("itmsNm") or code).strip()
        try:
            cap = int(float(r.get("mrktTotAmt") or 0))
        except ValueError:
            continue
        if len(code) != 6 or cap < min_cap:
            continue
        common = _is_common_share(code)
        if common == bool(_PREF_NAME.search(name)):
            mismatched.append(f"{code} {name}")
        if not common:
            dropped.append(f"{code} {name}")
            continue
        items.append({"market": "KR", "symbol": code, "yf_symbol": f"{code}{SUFFIX[market]}", "name": name,
                      "market_cap": cap, "exchange": market})
    return items, dropped, mismatched


def _business_days_back(base: datetime, n: int):
    d = base
    while n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
            yield d.strftime("%Y%m%d")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--date", default=None, help="YYYYMMDD (비우면 자료가 있는 가장 최근 영업일)")
    ap.add_argument("--min-cap", type=int, default=MIN_CAP_DEFAULT)
    args = ap.parse_args()
    key = service_key()
    if not key:
        _log("DATA_GO_KR_KEY 없음 - GitHub Secret에 공공데이터포털 인증키를 넣어야 한다")
        return 2
    kst = datetime.utcnow() + timedelta(hours=9)
    dates = [args.date] if args.date else list(_business_days_back(kst, BACK_DAYS))
    base, by_market = None, {}
    for d in dates:
        got = {m: fetch_day(key, d, m) for m in SUFFIX}
        if all(got.values()):
            base, by_market = d, got
            break
        _log(f"{d} 자료 없음(코스피 {len(got['KOSPI'])}·코스닥 {len(got['KOSDAQ'])}행) - 하루 앞으로")
    if not base:
        _log("자료가 있는 기준일을 못 찾음 - 파일을 쓰지 않는다(기존 폴백 유지)")
        return 2
    _log(f"기준일 {base} / 시총 하한 {args.min_cap:,}")
    items: list[dict] = []
    for market, rows in by_market.items():
        part, dropped, mismatched = to_items(rows, market, args.min_cap)
        _log(f"{market}: 전체 {len(rows)} / 하한 통과 {len(part) + len(dropped)}")
        if dropped:
            _log(f"  우선주 제외 {len(dropped)}: {', '.join(dropped)}")
        if mismatched:
            _log(f"  경고 - 코드규칙과 사명 불일치 {len(mismatched)}: {', '.join(mismatched)}")
        items += part
    if not items:
        _log("수집 결과 0건 - 파일을 쓰지 않는다(기존 폴백 유지)")
        return 2
    payload = {"fetched_at": datetime.now().isoformat(), "base_date": base, "min_cap": args.min_cap,
               "source": "data.go.kr 금융위원회_주식시세정보", "count": len(items), "items": items}
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    _log(f"저장 완료 {args.out} - 총 {len(items)}종목 (KOSPI {sum(i['exchange'] == 'KOSPI' for i in items)}, "
         f"KOSDAQ {sum(i['exchange'] == 'KOSDAQ' for i in items)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
