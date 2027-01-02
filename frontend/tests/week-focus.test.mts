import test from "node:test";
import assert from "node:assert/strict";
import { readWeekFocus, projectWeekFocus, focusKey, weekReasonsAll, type FocusStock } from "../src/lib/weekSignals.ts";

const full: FocusStock[] = (["US", "KR"] as const).flatMap(market =>
  Array.from({length: market === "US" ? 7 : 6}, (_, i) => ({
    market, symbol: String(i), name: String(i), reasons: [i === 0 ? "신규 통과" : "밸류 LOW·성장"],
    theme_id: "t", theme: "테마", in_focus: false,
  })));
const stocks = [...full.slice(0, 3), ...full.slice(7, 10)];
const week_focus = {stocks, all_stocks: full, stock_total: {US: 7, KR: 6}};
const brief = {week: "2026-12-28", week_focus};

test("13 saved candidates stay 13 even when the new screen contains 18 live candidates", () => {
  const live = [...full.slice(1), ...Array.from({length: 6}, (_, i) => ({market: "US", symbol: "extra"+i}))];
  const snapshot = readWeekFocus(brief);
  assert.equal(live.length, 18);
  assert.equal(snapshot.status, "complete");
  assert.deepEqual(snapshot.total, {US: 7, KR: 6});
  const rows = projectWeekFocus(snapshot, live);
  assert.equal(rows.length, 13);
  assert.deepEqual(rows.map(r => focusKey(r.stock)), full.map(focusKey));
  assert.equal(rows[0].current, null);
  assert.deepEqual(rows[0].stock.reasons, ["신규 통과"]);
  assert.equal(rows.filter(r => r.stock.market === "KR").length, 6);
  assert.deepEqual(weekReasonsAll({...brief, watchlist: {added_keys: ["KR:5"]}}).get("KR:5"), ["밸류 LOW·성장"]);
});

test("legacy partial snapshot never invents the missing seven names", () => {
  const old = readWeekFocus({week_focus: {stocks, stock_total: week_focus.stock_total}});
  assert.equal(old.status, "legacy");
  assert.equal(old.rows.length, 6);
  assert.deepEqual(old.total, {US: 7, KR: 6});
});

test("explicit zero and missing / corrupt data differ", () => {
  assert.equal(readWeekFocus({week_focus: {stocks: [], all_stocks: [], stock_total: {US: 0, KR: 0}}}).status, "complete");
  assert.equal(readWeekFocus(null).status, "unavailable");
  assert.equal(readWeekFocus({week_focus: {...week_focus, all_stocks: full.slice(1)}}).status, "unavailable");
  assert.equal(readWeekFocus({week_focus: {...week_focus, all_stocks: [...full, full[0]]}}).status, "unavailable");
  assert.equal(readWeekFocus({week_focus: {...week_focus, stocks: [{...stocks[0], reasons: ["wrong"]}, ...stocks.slice(1)]}}).status, "unavailable");
});
