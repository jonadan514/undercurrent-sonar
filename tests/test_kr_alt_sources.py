"""KRX 대체 출처(2026-12-24) 응답 읽기 - ECOS 국고채, 네이버 증권 수급, 공공데이터포털 주식시세. 네트워크 안 씀."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_kr_treasury_ecos as ecos  # noqa: E402
import fetch_kr_investor_flows_naver as nav  # noqa: E402
import fetch_kr_universe_datagokr as dg  # noqa: E402


def test_ecos_rows_newest_first_and_errors():
    p = {"StatisticSearch": {"row": [{"TIME": "20261201", "DATA_VALUE": "3.693"}, {"TIME": "20261202", "DATA_VALUE": "3.739"},
                                     {"TIME": "20261203", "DATA_VALUE": ""}]}}
    assert ecos.parse(p) == [{"date": "2026-12-02", "value": 3.739}, {"date": "2026-12-01", "value": 3.693}]
    assert ecos.parse({"RESULT": {"CODE": "INFO-200", "MESSAGE": "해당하는 데이터가 없습니다."}}) == []
    with pytest.raises(RuntimeError):
        ecos.parse({"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}})


def test_naver_flows_units_and_holiday():
    p = {"bizdate": "20261224", "personalValue": "-11,794", "foreignValue": "-4,097", "institutionalValue": "+15,420"}
    rows = nav.parse("KOSPI", p, "20261224")
    v = {r["investor"]: r["value"] for r in rows}
    assert v == {"foreign": -4097e8, "institution": 15420e8, "individual": -11794e8} and rows[0]["date"] == "2026-12-24"
    assert nav.parse("KOSPI", {"bizdate": "20261213", "personalValue": "0", "foreignValue": "0", "institutionalValue": "0"}, "20261213") == []
    assert nav.parse("KOSPI", p, "20261225") == []   # 다른 날짜를 돌려주면(휴장·미래) 버린다


def test_datagokr_items_cap_pref_and_errors():
    payload = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."}, "body": {"totalCount": 3, "items": {"item": [
        {"srtnCd": "005930", "itmsNm": "삼성전자", "mrktCtg": "KOSPI", "mrktTotAmt": "1074546000000000"},
        {"srtnCd": "005935", "itmsNm": "삼성전자우", "mrktCtg": "KOSPI", "mrktTotAmt": "90000000000000"},
        {"srtnCd": "000001", "itmsNm": "작은회사", "mrktCtg": "KOSPI", "mrktTotAmt": "1000"}]}}}}
    rows, total = dg.parse(payload)
    assert total == 3
    items, dropped, mism = dg.to_items(rows, "KOSPI", dg.MIN_CAP_DEFAULT)
    assert [i["symbol"] for i in items] == ["005930"] and items[0]["yf_symbol"] == "005930.KS"
    assert dropped == ["005935 삼성전자우"] and not mism
    with pytest.raises(RuntimeError):
        dg.parse({"response": {"header": {"resultCode": "30", "resultMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}}})


def test_datagokr_key_unquotes_encoding_key(monkeypatch):
    monkeypatch.setenv("DATA_GO_KR_KEY", "abc%2Bdef%3D%3D")
    assert dg.service_key() == "abc+def=="
