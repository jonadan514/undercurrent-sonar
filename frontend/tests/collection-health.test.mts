import { test } from "node:test";
import assert from "node:assert/strict";
import { assessRun, summarize } from "../src/lib/collection-health.ts";
const now = Date.parse("2027-01-01T12:00:00Z");
const row = (status: string, expected: number, processed: number, checked="2027-01-01T00:00:00Z") =>
  [checked,status,"2026-12-30",expected,processed,"{}"];
test("normal empty, incomplete and stale are distinct", () => {
  assert.equal(assessRun(row("ok",0,0),now,4).status,"ok");
  assert.equal(assessRun(row("ok",92,83),now,4).status,"partial");
  assert.equal(assessRun(row("ok",1,1,"2026-12-20T00:00:00Z"),now,4).status,"late");
  assert.equal(assessRun(undefined,now,4).status,"missing");
});
test("stored count, future time, and collection failure are validated", () => {
  assert.equal(assessRun(row("ok",466,466),now,9,465).status,"failed");
  assert.equal(assessRun(row("failed",92,0),now,4).status,"failed");
  assert.equal(assessRun(row("ok",2,3),now,4).status,"failed");
  assert.equal(assessRun(row("ok",1,1,"2027-01-02T00:00:00Z"),now,4).status,"failed");
});
test("all five states counted", () => {
  assert.deepEqual(summarize(["ok","partial","missing","late","failed"].map(status=>({status:status as any}))),{total:5,ok:1,partial:1,missing:1,late:1,failed:1});
});
