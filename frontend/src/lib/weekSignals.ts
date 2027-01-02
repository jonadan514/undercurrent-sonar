// 이번 주 이유(2026-11-07 워치리스트 '이번 주 볼 후보', 2026-11-15 공용으로 옮김) - 최신 주간 브리핑 칸에서 종목별 이유를 모은다.
// 이유를 그대로 칩으로 보여 줄 뿐 점수·순위가 아니다(원칙 1). 규칙은 src/analyzers/week_focus.py week_reasons와 같아야 한다.
export type WeekSignals = Map<string, string[]>;
export function weekSignalsFrom(b: Record<string, unknown> | null): WeekSignals {
  const out: WeekSignals = new Map();
  if (!b) return out;
  const add = (m: string | undefined, s: string | undefined, why: string) => {
    if (!m || !s) return;
    const k = `${m}:${s}`;
    const cur = out.get(k) ?? [];
    if (!cur.includes(why)) out.set(k, [...cur, why]);
  };
  type G = { market?: string; symbol?: string; buyers?: number; all_plan?: boolean; pct?: number | null; warn?: boolean };
  const ins = (b.insider_week ?? {}) as { items?: G[]; discovery?: G[] };
  for (const g of [...(ins.items ?? []), ...(ins.discovery ?? [])]) if (!g.all_plan) add(g.market, g.symbol, (g.buyers ?? 0) > 1 ? "내부자 여러 명 매수" : "내부자 매수");
  const kd = (b.kr_disclosures ?? {}) as Record<string, { items?: G[] } | undefined>;
  for (const x of kd.contract?.items ?? []) if ((x.pct ?? 0) >= 10) add("KR", x.symbol, "큰 공급계약");
  for (const x of kd.termination?.items ?? []) add("KR", x.symbol, "계약 해지");
  for (const x of ((b.us_8k_week ?? {}) as { items?: G[] }).items ?? []) if (x.warn) add("US", x.symbol, "8-K 주의");
  for (const x of ((b.turnaround ?? {}) as { added?: G[] }).added ?? []) add(x.market, x.symbol, "실적 반전 신규");
  return out;
}


/** 테마 화면 등 후보 정보가 따로 없는 곳용 - 브리핑의 신규 통과(added_keys)·관심도 HOT 진입까지 더한다(워치리스트는 후보 행에서 따로 본다). */
export function weekReasonsAll(b: Record<string, unknown> | null): WeekSignals {
  const out = weekSignalsFrom(b);
  if (!b) return out;
  const add = (k: string, why: string) => { const cur = out.get(k) ?? []; if (!cur.includes(why)) out.set(k, [why, ...cur]); };
  for (const k of ((b.watchlist ?? {}) as { added_keys?: string[] }).added_keys ?? []) add(k, "신규 통과");
  for (const x of (b.sentiment_heating ?? []) as { market?: string; symbol?: string; path?: string; sentiment?: string }[])
    if (x.market && x.symbol && (x.sentiment === "HOT" || (!x.sentiment && /(?:HOT|높음)$/.test(String(x.path ?? ""))))) add(`${x.market}:${x.symbol}`, "관심도 HOT 진입");
  const snapshot = readWeekFocus(b);
  for (const row of snapshot.rows) out.set(focusKey(row), row.reasons);
  return out;
}

// 주간 브리핑의 저장된 후보만 사용한다. 실시간 스크리닝/관심도는 선정 기준이 아니다.
export type FocusMarket = "US" | "KR";
export type FocusStock = {
  market: FocusMarket; symbol: string; name: string | null;
  reasons: string[]; theme_id: string; theme: string; in_focus: boolean;
};
export type WeekFocusSnapshot = {
  week: string | null;
  status: "complete" | "legacy" | "unavailable";
  rows: FocusStock[];
  total: Record<FocusMarket, number> | null;
};
export const focusKey = (x: { market: string; symbol: string }) => `${x.market}:${x.symbol}`;

export function readWeekFocus(b: Record<string, unknown> | null): WeekFocusSnapshot {
  const week = typeof b?.week === "string" ? b.week : null;
  const unavailable: WeekFocusSnapshot = { week, status: "unavailable", rows: [], total: null };
  const f = b?.week_focus as { stocks?: unknown; all_stocks?: unknown; stock_total?: Record<string, unknown> } | null;
  if (!f || !Array.isArray(f.stocks)) return unavailable;
  const valid = (x: unknown): x is FocusStock => {
    if (!x || typeof x !== "object") return false;
    const r = x as FocusStock;
    return (r.market === "US" || r.market === "KR") && typeof r.symbol === "string" && !!r.symbol
      && (r.name == null || typeof r.name === "string") && typeof r.theme_id === "string"
      && typeof r.theme === "string" && typeof r.in_focus === "boolean"
      && Array.isArray(r.reasons) && r.reasons.length > 0 && r.reasons.every(v => typeof v === "string" && !!v);
  };
  const total = f.stock_total;
  if (!total || !["US", "KR"].every(m => typeof total[m] === "number" && Number.isSafeInteger(total[m]) && Number(total[m]) >= 0))
    return unavailable;
  const counts = { US: total.US as number, KR: total.KR as number };
  const legacy = !Object.prototype.hasOwnProperty.call(f, "all_stocks");
  const rows = legacy ? f.stocks : f.all_stocks;
  if (!Array.isArray(rows) || !rows.every(valid) || !f.stocks.every(valid)) return unavailable;
  if (new Set(rows.map(focusKey)).size !== rows.length || new Set(f.stocks.map(focusKey)).size !== f.stocks.length) return unavailable;
  for (const m of ["US", "KR"] as const) {
    const mine = rows.filter(x => x.market === m);
    const preview = f.stocks.filter(x => x.market === m);
    if (legacy ? mine.length > counts[m] : mine.length !== counts[m]) return unavailable;
    if (!legacy && (preview.length !== Math.min(3, mine.length) || preview.some((x, i) =>
      focusKey(x) !== focusKey(mine[i]) || JSON.stringify(x.reasons) !== JSON.stringify(mine[i].reasons)))) return unavailable;
  }
  return { week, status: legacy ? "legacy" : "complete", rows, total: counts };
}

/** 최신 지표는 표시용으로만 결합. 현재 통과 목록에 없는 과거 후보도 유지한다. */
export function projectWeekFocus<T extends { market: string; symbol: string }>(snapshot: WeekFocusSnapshot, current: T[]) {
  const byKey = new Map(current.map(c => [focusKey(c), c]));
  return snapshot.rows.map(stock => ({ stock, current: byKey.get(focusKey(stock)) ?? null }));
}
