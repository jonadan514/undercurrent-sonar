"""실제 KRX 호출 없이 날짜 선택과 JSON 저장 경계를 검증한다."""
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "fetch_kr_universe_pykrx", Path(__file__).resolve().parents[1] / "scripts" / "fetch_kr_universe_pykrx.py")
kr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kr)


def frame(market, cap=400_000_000_000):
    return pd.DataFrame({"시가총액": [cap]}, index=["005930" if market == "KOSPI" else "035720"])


class UniverseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "universe.json"
        self.out.write_bytes(b"previous")
        self.stock = Mock()
        self.stock.get_market_ticker_name.side_effect = str

    def collect(self, fetch, *options):
        module = ModuleType("pykrx")
        module.stock = self.stock
        self.stock.get_market_cap_by_ticker.side_effect = fetch
        with patch.dict(sys.modules, {"pykrx": module, "pykrx.website": None}), \
                patch.object(sys, "argv", ["kr", "--out", str(self.out), *options]), \
                patch.object(kr, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()):
            clock.now.return_value = datetime(2026, 12, 26, tzinfo=kr.KST)
            result = kr.main()
        if result:
            self.assertEqual(self.out.read_bytes(), b"previous")
        return result

    def test_christmas_falls_back_to_24th(self):
        def fetch(date, market):
            return frame(market, 0) if date == "20261225" else frame(market)
        self.assertEqual(self.collect(fetch), 0)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["base_date"], "20261224")
        self.assertEqual(data["count"], 2)

    def test_partial_market_discards_whole_day_and_skips_weekend(self):
        def fetch(date, market):
            if date > "20261218" and market == "KOSDAQ":
                return pd.DataFrame()
            return frame(market, 500_000_000_000 if date > "20261218" else 400_000_000_000)
        self.assertEqual(self.collect(fetch), 0)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["base_date"], "20261218")
        self.assertEqual([i["market_cap"] for i in data["items"]], [400_000_000_000] * 2)
        self.assertEqual(self.stock.get_market_cap_by_ticker.call_count, 12)

    def test_exhaustion_preserves_file(self):
        self.assertEqual(self.collect(lambda date, market: None), 2)
        self.assertEqual(self.stock.get_market_cap_by_ticker.call_count, 10)

    def test_explicit_date_never_falls_back(self):
        self.assertEqual(self.collect(lambda date, market: frame(market, 0), "--date", "20261225"), 2)
        self.stock.get_market_cap_by_ticker.assert_called_once_with("20261225", market="KOSPI")

    def test_transport_error_stops(self):
        self.assertEqual(self.collect(TimeoutError("timeout")), 2)
        self.assertEqual(self.stock.get_market_cap_by_ticker.call_count, 1)

    def test_invalid_caps_and_missing_column(self):
        for bad in [pd.DataFrame({"종가": [1]}), frame("KOSPI", 1),
                    pd.DataFrame({"시가총액": [4e11, None, "bad", float("inf"), -1]})]:
            with self.subTest(bad=bad):
                self.assertEqual(self.collect(lambda date, market: bad, "--date", "20261225"), 2)

    def test_custom_filter_does_not_change_date(self):
        self.assertEqual(self.collect(lambda date, market: frame(market), "--min-cap", "900000000000"), 2)
        self.assertEqual(self.stock.get_market_cap_by_ticker.call_count, 2)

    def test_boundary_and_preferred_shares(self):
        def fetch(date, market):
            return pd.DataFrame({"시가총액": ["300000000000"] * 9 + [None]},
                                index=[f"{i:05d}0" for i in range(8)] + ["005935", "000090"])
        self.assertEqual(self.collect(fetch, "--date", "20261224"), 0)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["count"], 16)
        self.assertEqual({i["market_cap"] for i in data["items"]}, {300_000_000_000})
