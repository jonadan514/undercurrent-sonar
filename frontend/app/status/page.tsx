"use client";

import { useEffect, useState } from "react";
import InfoTooltip from "@/src/components/InfoTooltip";
import PageHeader from "@/src/components/PageHeader";
import { Section } from "@/src/components/Section";

// 데이터 상태 한눈에 보기(2026-10-21) - 정기 수집마다 마지막 저장 시각과 허용 기간. 사이드바 아래 칸을 누르면 온다.
// 각 표의 마지막 저장 시각으로 본다(GitHub 실행 기록 아님) - 실행은 됐는데 저장이 안 된 것도 지연으로 보인다.
type Item = { key: string; label: string; group: "매일" | "매주" | "분기"; cadence: string; ok_days: number; note: string | null;
  last: string | null; age_days: number | null; status: "ok" | "late" | "missing" | "partial" | "failed"; basis?: string | null; expected?: number | null; processed?: number | null; stored?: number | null; detail?: { basis_stale?: boolean; error?: string; errors?: number; no_cik?: number; source?: string; pending?: number; insufficient?: number; no_financials?: number; price_missing?: number; missing_symbols?: string[]; price_missing_symbols?: string[]; reports?: number; buys?: number; list_failed?: boolean; history_short?: number; source_empty?: number; collection_failures?: number; unverified?: number; excluded_delisted?: number; excluded_delisted_symbols?: string[]; unmapped_symbols?: string[]; collection_issues?: {symbol: string; kind: string}[]; reasons?: {symbol: string; name?: string; reasons: string[]; kind?: string}[] } };
type Health = { checked_at: string; summary: { total: number; ok: number; late: number; missing: number; partial?: number; failed?: number }; items: Item[] };

const STATUS = {
  ok: { label: "정상", color: "#4ade80" },
  late: { label: "지연", color: "#facc15" },
  partial: { label: "부분 수집", color: "#facc15" },
  failed: { label: "실패", color: "#f87171" },
  missing: { label: "없음", color: "#f87171" },
} as const;

const ISSUE_LABEL: Record<string, string> = {
  history_short: "재무 이력 부족", source_empty: "원천 재무표 공백", legacy_unverified: "원인 미확인",
  cache_missing: "캐시 없음", fetch_error: "조회 오류", rate_limited: "요청 제한",
  invalid_response: "비정상 응답", circuit_skipped: "회로차단으로 미조회", market_cap_missing: "시가총액 미확인",
};

// KST로 'MM/DD HH:mm'
function kst(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(new Date(iso).getTime() + 9 * 3_600_000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getUTCMonth() + 1)}/${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
}
function ago(days: number | null): string {
  if (days == null) return "-";
  if (days < 1) return `${Math.max(1, Math.round(days * 24))}시간 전`;
  return `${Math.floor(days)}일 전`;
}

export default function StatusPage() {
  const [h, setH] = useState<Health | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    // 응답 모양이 다르면 '불러오지 못함'으로 - 화면 전체가 죽지 않게
    fetch("/api/data/health").then((r) => r.json())
      .then((d) => (d && d.summary && Array.isArray(d.items) ? setH(d) : setErr(true))).catch(() => setErr(true));
  }, []);

  return (
    <div className="space-y-2">
      <PageHeader title="데이터 상태" intro="status"
        asOf={<InfoTooltip content="저장 시각과 수집 실행 이력을 함께 확인합니다. 워치리스트와 내부자 매수는 처리 건수, 기준일 및 미처리·부족 사유도 표시합니다. 이력이 없는 항목은 확인할 수 없음으로 표시됩니다." />}
        desc={err ? "불러오지 못했습니다." : !h ? "확인 중…" :
          `${kst(h.checked_at)} 확인 · ${h.summary.total}개 중 정상 ${h.summary.ok}${h.summary.late ? ` · 지연 ${h.summary.late}` : ""}${h.summary.missing ? ` · 없음 ${h.summary.missing}` : ""}${h.summary.partial ? ` · 부분 ${h.summary.partial}` : ""}${h.summary.failed ? ` · 실패 ${h.summary.failed}` : ""} · 시각은 한국 시간`} />

      {h && (["매일", "매주", "분기"] as const).map((g) => {
        const rows = h.items.filter((x) => x.group === g);
        if (rows.length === 0) return null;
        return (
          <Section key={g} title={`${g} 갱신`} count={rows.length}
            sub={(() => { const bad = rows.filter((x) => x.status !== "ok").length; return bad ? `확인 필요 ${bad}` : "모두 정상"; })()}>
            <div className="space-y-1">
              {rows.map((x) => {
                const st = STATUS[x.status];
                return (
                  <div key={x.key} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 rounded-lg px-3 py-2 text-[13px]"
                    style={{ background: "var(--bg-inset)", border: `1px solid ${x.status === "ok" ? "var(--border)" : st.color + "55"}` }}>
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: st.color }} />
                    <span className="font-semibold min-w-[11rem]" style={{ color: "var(--text-primary)" }}>{x.label}</span>
                    <span className="text-[12px] min-w-[6rem]" style={{ color: "var(--text-muted)" }}>{x.cadence}</span>
                    <span className="text-[12px]" style={{ color: "var(--text-secondary)" }} title="마지막 저장 또는 수집 실행 시각 (한국 시간)">{kst(x.last)}</span>
                    <span className="text-[12px]" style={{ color: st.color }}>{x.status === "missing" ? "없음" : `${ago(x.age_days)} · ${st.label}`}</span>
                    {x.basis && <span className="text-[12px]">자료 기준 {x.basis}{x.detail?.basis_stale ? " (7일 초과)" : ""}</span>}
                    {x.detail?.source && <span className="text-[12px]">출처 {x.detail.source}</span>}
                    {x.expected != null && <span className="text-[12px]">처리 {x.processed ?? "-"} / {x.expected}</span>}
                    {x.stored != null && <span className="text-[12px]">저장 {x.stored}</span>}
                    {x.detail?.error && <span className="text-[12px]">오류 {x.detail.error}</span>}
                    {x.detail?.errors != null && <span className="text-[12px]">오류 {x.detail.errors}건 · CIK 미확인 {x.detail.no_cik ?? 0}건</span>}
                    {x.detail?.pending != null && <span className="text-[12px]">미처리 {x.detail.pending}건</span>}
                    {x.detail?.excluded_delisted != null && <span className="text-[12px]">상장 종료 제외 {x.detail.excluded_delisted}건</span>}
                    {x.detail?.history_short != null && <span className="basis-full text-[12px]">재무 이력 부족 {x.detail.history_short} (참고) · 원천 재무표 공백 {x.detail.source_empty ?? 0} · 수집 실패 {x.detail.collection_failures ?? 0} · 원인 미확인 {x.detail.unverified ?? 0} · 시세 누락 {x.detail.price_missing ?? 0}</span>}
                    {x.detail?.history_short == null && x.detail?.insufficient != null && <span className="text-[12px]">재무 부족(원인 미분류) {x.detail.insufficient} · 미수집 {x.detail.no_financials ?? 0} · 시세 누락 {x.detail.price_missing ?? 0}</span>}
                    <span className="text-[11px] sm:ml-auto" style={{ color: "var(--text-faint)" }}>
                      허용 {x.ok_days}일{x.note ? ` · ${x.note}` : ""}
                    </span>
                    {!!x.detail?.excluded_delisted_symbols?.length && <details className="basis-full text-[12px]"><summary>상장 종료 확인 종목</summary>{x.detail.excluded_delisted_symbols.join(", ")}</details>}
                    {!!x.detail?.unmapped_symbols?.length && <details className="basis-full text-[12px]"><summary>CIK 미확인 종목</summary>{x.detail.unmapped_symbols.join(", ")}</details>}
                    {!!x.detail?.collection_issues?.length && <details className="basis-full text-[12px]"><summary>수집 이상 종목 및 사유</summary>{x.detail.collection_issues.map(r => <p key={r.symbol}>{r.symbol} · {ISSUE_LABEL[r.kind] || r.kind}</p>)}</details>}
                    {!!x.detail?.missing_symbols?.length && <details className="basis-full text-[12px]"><summary>미수집 종목</summary>{x.detail.missing_symbols.join(", ")}</details>}
                    {!!x.detail?.price_missing_symbols?.length && <details className="basis-full text-[12px]"><summary>시세 누락 종목</summary>{x.detail.price_missing_symbols.join(", ")}</details>}
                    {!!x.detail?.reasons?.length && <details className="basis-full text-[12px]">
                      <summary className="cursor-pointer">재무 데이터 부족 종목 및 사유</summary>
                      {x.detail.reasons.map(r => <p key={r.symbol}>{r.name || r.symbol} ({r.symbol}) · {r.kind && (ISSUE_LABEL[r.kind] || r.kind) + " · "}{r.reasons.join(", ")}</p>)}
                    </details>}
                  </div>
                );
              })}
            </div>
          </Section>
        );
      })}

      <p className="text-[12px] px-1" style={{ color: "var(--text-faint)" }}>
        지연은 기준일 또는 갱신 시각이 오래된 경우입니다. 부분 수집과 실패는 처리·저장 건수 및 누락 사유를 확인하세요. 내부자 매수는 신규 공시가 없는 정상 실행도 기록합니다.
      </p>
    </div>
  );
}
