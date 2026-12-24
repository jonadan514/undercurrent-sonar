"""KRX 대체 출처 응답 형식 점검(읽기 전용, 2026-12-24) - 네이버 금융 투자자별 매매동향·한국은행 ECOS·공공데이터포털 주식시세정보.
키가 있으면 쓰고(ECOS_API_KEY·DATA_GO_KR_KEY), 없으면 ECOS는 공개 sample 키로 본다. 값은 앞부분만 찍는다(키는 찍지 않음)."""
import json
import os
import re
import sys

import requests

UA = {"User-Agent": "Mozilla/5.0 (research radar)"}


def show(title, text, n=1500):
    print(f"\n===== {title} =====\n{text[:n]}")


def naver(sosok: str):
    url = "https://finance.naver.com/sise/investorDealTrendDay.naver"
    r = requests.get(url, params={"bizdate": sys.argv[1] if len(sys.argv) > 1 else "", "sosok": sosok}, headers=UA, timeout=20)
    r.encoding = "euc-kr"
    t = r.text
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)
    cells = [[re.sub(r"<[^>]+>|&nbsp;|\s+", " ", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)] for row in rows]
    cells = [c for c in cells if any(x for x in c)]
    show(f"naver sosok={sosok!r} HTTP {r.status_code} len {len(t)}", "\n".join(" | ".join(c) for c in cells[:14]))


def ecos():
    key = os.environ.get("ECOS_API_KEY") or "sample"
    for code, name in (("010200000", "국고채3년"), ("010210000", "국고채10년")):
        url = f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/10/817Y002/D/20261201/20261224/{code}"
        r = requests.get(url, timeout=20)
        show(f"ecos {name} HTTP {r.status_code} (키 {'있음' if key != 'sample' else 'sample'})", r.text, 900)


def datagokr():
    key = os.environ.get("DATA_GO_KR_KEY")
    if not key:
        print("\n===== data.go.kr: DATA_GO_KR_KEY 없음 - 건너뜀 =====")
        return
    url = "https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo"
    r = requests.get(url, params={"serviceKey": key, "numOfRows": 3, "pageNo": 1, "resultType": "json"}, timeout=30)
    show(f"data.go.kr 주식시세 HTTP {r.status_code}", r.text, 1500)


def npay():
    """네이버 증권 개편 뒤(Npay 증권) 지수 화면이 쓰는 JSON - 투자자별 매매동향(dealTrendInfos)이 있는지 본다."""
    for path in ("api/index/KOSPI/trend?bizdate=20261215", "api/index/KOSPI/trend?bizdate=20261211",
                 "api/index/KOSDAQ/trend?bizdate=20261215", "api/index/KOSPI/trend?bizdate=20261213",
                 "api/index/KOSPI/trend?pageSize=10&startDateTime=202612110000&endDateTime=202612240000"):
        r = requests.get(f"https://m.stock.naver.com/{path}", headers=UA, timeout=20)
        t = r.text
        i = t.find("dealTrend")
        show(f"npay {path} HTTP {r.status_code} len {len(t)} dealTrend@{i}", t[max(0, i - 50):i + 900] if i >= 0 else t[:700], 1000)


if __name__ == "__main__":
    try:
        npay()
    except Exception as e:  # noqa: BLE001
        print("npay 실패", type(e).__name__, e)
    for s in ("", "01", "02"):
        try:
            naver(s)
        except Exception as e:  # noqa: BLE001
            print("naver 실패", s, type(e).__name__, e)
    try:
        ecos()
    except Exception as e:  # noqa: BLE001
        print("ecos 실패", type(e).__name__, e)
    try:
        datagokr()
    except Exception as e:  # noqa: BLE001
        print("data.go.kr 실패", type(e).__name__, e)
