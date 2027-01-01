"""SEC EDGAR 공통 호출 (2026-10-21) - 내부자 매수(Form 4)·8-K 수집이 같이 쓴다.

SEC는 User-Agent에 연락처 필수(SEC_USER_AGENT, GitHub Secrets - 코드·로그에 남기지 않는다), 초당 10회 한도 -> 호출 사이 0.15초.
"""
from __future__ import annotations

import os
import time

import requests

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
SEC_SLEEP = 0.15


def session() -> requests.Session:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        raise SystemExit("SEC_USER_AGENT 환경변수가 없다 (GitHub Secrets)")
    s = requests.Session()
    s.headers.update({"User-Agent": ua, "Accept-Encoding": "gzip, deflate"})
    return s


def get(s: requests.Session, url: str, as_json: bool = True):
    for attempt in range(4):
        try:
            r = s.get(url, timeout=60)
            if r.status_code == 404:
                return None
            if r.status_code in (403, 429) or r.status_code >= 500:
                time.sleep(2 ** (attempt + 1))
                continue
            r.raise_for_status()
            return r.json() if as_json else r.text
        except (requests.Timeout, requests.ConnectionError, ValueError):
            time.sleep(2 ** (attempt + 1))
        finally:
            time.sleep(SEC_SLEEP)
    raise RuntimeError(f"SEC 호출 실패 {url}")


def ticker_ciks(s: requests.Session) -> dict[str, int]:
    raw = get(s, SEC_TICKERS_URL)
    if not isinstance(raw, dict) or not raw:
        raise RuntimeError("SEC 종목-CIK 목록 빈 응답")
    ciks = {str(v["ticker"]).strip().upper(): int(v["cik_str"]) for v in raw.values()}
    if not ciks:
        raise RuntimeError("SEC 종목-CIK 목록 없음")
    return ciks


def cik_for(ciks: dict[str, int], ticker: str) -> int | None:
    """클래스주 표기 차이만 허용한다. 다른 회사로 추측 매핑하지 않는다."""
    key = ticker.strip().upper()
    return ciks.get(key) or ciks.get(key.replace(".", "-")) or ciks.get(key.replace("-", "."))


# 확인된 상장 종료 이력만 관리. SEC 종목 목록에 다시 등장하면 현재 매핑을 우선한다.
# historical CIK는 종료 전 기간 백필에만 사용한다.
DELISTED_INSIDER_TICKERS = {
    "AES": {"cik": 874761, "effective": "2026-12-02",
            "source": "https://www.sec.gov/Archives/edgar/data/874761/000114036126046489/ef20086798_ex99-1.htm"},
    "EA": {"cik": 712515, "effective": "2026-08-05",
           "source": "https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-545"},
}


def insider_cik(ciks: dict[str, int], ticker: str, since: str) -> tuple[int | None, str]:
    cik = cik_for(ciks, ticker)
    if cik:
        return cik, "active"
    retired = DELISTED_INSIDER_TICKERS.get(ticker.strip().upper())
    if retired is not None:
        if since > retired["effective"]:
            return None, "delisted"
        return retired["cik"], "historical"
    return None, "unmapped"


def doc_url(cik: int, accession: str, doc: str) -> str:
    return SEC_DOC_URL.format(cik=cik, acc=accession.replace("-", ""), doc=doc)
