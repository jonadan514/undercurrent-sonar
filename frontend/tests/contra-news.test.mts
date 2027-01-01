import { test } from "node:test";
import assert from "node:assert/strict";
import { mentions, pickContra } from "../src/lib/contraNews.ts";

test("Korean exact names and particles, including BRM collision", () => {
  for (const title of ["브이엠, 실적 부진", "브이엠은 실적 부진", "브이엠의 실적 악화", "‘브이엠’ 소송", "브이엠측 우려"])
    assert.equal(mentions(title,"브이엠","089970","KR"), true, title);
  for (const title of ["에이치브이엠, 실적 부진", "브이엠테크 실적 악화", "삼성전자우 실적 감소"])
    assert.equal(mentions(title,title.startsWith("삼성")?"삼성전자":"브이엠","089970","KR"), false, title);
});
test("US full names and explicit tickers", () => {
  assert.equal(mentions("Applied Materials faces lawsuit","Applied Materials","AMAT","US"),true);
  assert.equal(mentions("Applied Digital faces lawsuit","Applied Materials","AMAT","US"),false);
  assert.equal(mentions("NASDAQ:AMAT faces lawsuit","Applied Materials","AMAT","US"),true);
  assert.equal(mentions("MUFG warns of slowdown","Micron Technology","MU","US"),false);
  assert.equal(mentions("Micron Technology (MU) warns","Micron Technology","MU","US"),true);
  assert.equal(mentions("Berkshire Hathaway (BRK.B) warns","Berkshire Hathaway","BRK.B","US"),true);
  assert.equal(mentions("BRKXB warns","Berkshire Hathaway","BRK.B","US"),false);
});
test("pickContra drops neighboring company article before deduplication", () => {
  const rows = [
    {title:"에이치브이엠, 외형 성장에도 수익성은 부진",url:"wrong",source:"test",date:"2026-11-19"},
    {title:"브이엠, 수익성은 부진",url:"right",source:"test",date:"2026-11-19"}
  ];
  assert.deepEqual(pickContra(rows,"KR",6,"브이엠","089970").map(r=>r.url), ["right"]);
});
