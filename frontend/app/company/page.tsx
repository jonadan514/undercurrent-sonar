"use client";

// 기업 기초조사 카드(2026-11-05, 마스터 플랜 2단계 첫 항목) - /company?stock=US:MU
// 리서치 실행 가이드 2단계(기업 하나를 보는 순서)를 그대로 따라간다: 무엇을 하는 회사인가 → 숫자 확인 → 최근 일 → 주의할 사실 → 내 기록.
// 워치리스트 후보가 아니어도 열린다. 종합 점수·매수 판단 없음(원칙 1), 숫자는 저장된 값 그대로(원칙 2), 없으면 "데이터 부족"(원칙 4).

import { sectorKo } from "@/src/lib/sectorNames";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import PageHeader from "@/src/components/PageHeader";
import MyWatchBtn from "@/src/components/MyWatchBtn";
import { Section } from "@/src/components/Section";
import EmptyState from "@/src/components/EmptyState";
import { externalQuoteUrl } from "@/src/components/StockLink";
import { ObservationForm } from "@/src/components/Observation";
import DecisionPanel from "@/src/components/DecisionPanel";
import { themeName } from "@/src/lib/themeNames";
import { weekReasonsAll } from "@/src/lib/weekSignals";
import StockTechPanel from "@/src/components/StockTechPanel";
import { labelWithKo } from "@/src/lib/labelNames";
import { tierLabel } from "@/src/lib/valuation";
import { ChecklistSection, InsiderSection, InstitutionSection, NarrativeSection, ThemePeerSection, Us8kSection } from "@/src/components/stock/StockSections";

type Theme = { theme_id: string; linkage: string; stage: string | null; evidence: string | null; label: string | null;
               news: string | null; earn: string | null; price: string | null; week: string | null;
               segment?: number | null; segment_label?: string | null };
type Quarter = { quarter: string; revenue: number | null; operating_income: number | null; net_income: number | null; source: string };
type Company = {
  market: "US" | "KR"; symbol: string; name: string | null;
  profile: { sector: string | null; industry: string | null; summary: string | null; summary_ko?: string | null } | null;
  themes: Theme[];
  screening: { status: string; reasons: string[]; piotroski: number | null; roe: number | null; screened_at: string } | null;
  candidate: Record<string, string | number | null> | null;
  quarters: Quarter[];
  kr_disclosures: { rcept_no: string; date: string; kind: string; title: string | null; pct: number | null }[];
  next_earnings: { date: string; date_end: string; estimate: boolean } | null;
  sentiment: { now: string | null; prev: string | null } | null;
  mine: { note: string | null; added_at: string } | null;
  notes: { id: number; created_at: string; hypothesis: string }[];
  cautions: { text: string; why: string }[];
  chart?: Record<string, number | string | null> | null;
};

const GOOD = "#4ade80", BAD = "#f87171", WARN = "#facc15", INFO = "#6fb3b8", ACCENT = "#ffb020";
const MUTED = "var(--text-muted)", FAINT = "var(--text-faint)", SECONDARY = "var(--text-secondary)";
const LINKAGE: Record<string, { ko: string; color: string }> = {
  direct: { ko: "주력", color: GOOD }, partial: { ko: "일부", color: INFO }, peripheral: { ko: "간접", color: "#8b8271" },
};
const DISC_KO: Record<string, string> = { contract: "공급계약", termination: "계약 해지", prelim: "잠정실적", notice: "실적 발표 예정", amend: "정정" };

function arrow(a: string | null): { g: string; c: string } {
  if (a === "up2") return { g: "↑↑", c: GOOD };
  if (a === "up1") return { g: "↑", c: GOOD };
  if (a === "down") return { g: "↓", c: BAD };
  if (a === "flat") return { g: "→", c: "#8b8271" };
  return { g: "–", c: "#5a5446" };
}
function money(v: number | null, market: string): string {
  if (v == null) return "-";
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (market === "KR") return a >= 1e12 ? `${s}${(a / 1e12).toFixed(2)}조` : `${s}${Math.round(a / 1e8).toLocaleString()}억`;
  return a >= 1e9 ? `${s}$${(a / 1e9).toFixed(2)}B` : `${s}$${(a / 1e6).toFixed(0)}M`;
}
const pct = (v: number | null | undefined, d = 1) => (v == null ? "-" : `${v >= 0 ? "+" : ""}${(v * 100).toFixed(d)}%`);
const md = (s: string) => s.slice(5).replace("-", "/");

function Step({ n }: { n: string; children?: React.ReactNode }) {
  return <span className="text-[11px] font-bold px-1.5 py-0.5 rounded mr-1.5" style={{ background: "#ffb02022", color: ACCENT }}>{n}</span>;
}

function QuarterTable({ quarters, market }: { quarters: Quarter[]; market: string }) {
  if (!quarters.length) return <p className="text-[12.5px]" style={{ color: MUTED }}>분기 재무 데이터 부족 - 공시 원본 표에 이 종목 분기가 아직 없습니다.</p>;
  const byQ = new Map(quarters.map((q) => [q.quarter, q]));
  const ago = (q: string) => byQ.get(`${Number(q.slice(0, 4)) - 1}${q.slice(4)}`);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]" style={{ fontVariantNumeric: "tabular-nums" }}>
        <thead>
          <tr style={{ color: MUTED }}>
            {["분기", "매출", "1년 전 대비", "영업이익", "영업이익률", "순이익", "출처"].map((h) => (
              <th key={h} className="text-right first:text-left font-normal px-2 py-1 whitespace-nowrap">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {quarters.map((q) => {
            const a = ago(q.quarter);
            const yoy = q.revenue != null && a?.revenue ? q.revenue / a.revenue - 1 : null;
            const om = q.revenue && q.revenue > 0 && q.operating_income != null ? q.operating_income / q.revenue : null;
            return (
              <tr key={q.quarter} style={{ borderTop: "1px solid var(--border)" }}>
                <td className="px-2 py-1 whitespace-nowrap" style={{ color: SECONDARY }}>{q.quarter}</td>
                <td className="px-2 py-1 text-right">{money(q.revenue, market)}</td>
                <td className="px-2 py-1 text-right" style={{ color: yoy == null ? FAINT : yoy >= 0 ? GOOD : BAD }}>{pct(yoy)}</td>
                <td className="px-2 py-1 text-right" style={{ color: q.operating_income != null && q.operating_income < 0 ? BAD : undefined }}>{money(q.operating_income, market)}</td>
                <td className="px-2 py-1 text-right">{om == null ? "-" : `${(om * 100).toFixed(1)}%`}</td>
                <td className="px-2 py-1 text-right" style={{ color: q.net_income != null && q.net_income < 0 ? BAD : undefined }}>{money(q.net_income, market)}</td>
                <td className="px-2 py-1 text-right text-[11px]" style={{ color: FAINT }}>{q.source}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-1.5 text-[11px]" style={{ color: FAINT }}>공시 원본(DART·SEC)을 먼저, 없으면 yfinance. 분기는 분기 말일의 달력 분기 - 회계연도가 다른 회사는 회사 표기와 다를 수 있습니다.</p>
    </div>
  );
}

// 반대 의견·악재 기사(2026-11-07, 가이드 2-6) - 구글 뉴스 최근 60일에서 부정 낱말이 든 제목만(/api/company/news). GPT 없음.
type Contra = { title: string; url: string; source: string; date: string; words: string[]; price_only?: boolean };
function ContraNews({ stock, market }: { stock: string; market: string }) {
  const [r, setR] = useState<{ query: string; days?: number; total: number | null; items: Contra[]; search_url: string; error?: string } | null | undefined>(undefined);
  useEffect(() => {
    let cancel = false;
    fetch(`/api/company/news?stock=${encodeURIComponent(stock)}`).then((x) => x.json())
      .then((j) => { if (!cancel) setR(j && Array.isArray(j.items) ? j : null); }).catch(() => { if (!cancel) setR(null); });
    return () => { cancel = true; };
  }, [stock]);
  return (
    <div className="mt-3 rounded-lg p-2.5" style={{ background: "var(--bg-inset)", border: "1px solid var(--border)" }}>
      <p className="text-[12.5px] font-semibold" style={{ color: SECONDARY }}>
        반대 의견·악재 기사 <span className="font-normal text-[11.5px]" style={{ color: FAINT }}>
          — 최근 {r?.days ?? 60}일 기사 중 부정적인 낱말이 든 제목{r?.total != null ? ` (${r.total}건 중 ${r.items.length}건)` : ""}</span>
      </p>
      {r === undefined && <p className="mt-1 text-[12px]" style={{ color: MUTED }}>불러오는 중...</p>}
      {r === null && <p className="mt-1 text-[12px]" style={{ color: MUTED }}>기사를 받지 못했습니다.</p>}
      {r && r.items.length === 0 && (
        <p className="mt-1 text-[12px]" style={{ color: MUTED }}>{r.error ? `기사를 받지 못했습니다(${r.error}).` : "걸리는 제목이 없습니다 - 반대 의견이 없다는 뜻은 아닙니다."}</p>
      )}
      {r && r.items.length > 0 && (
        <ul className="mt-1.5 space-y-1 text-[12.5px]">
          {r.items.map((x) => (
            <li key={x.url} className="flex gap-2 min-w-0">
              <span className="shrink-0 w-11 text-[11.5px]" style={{ color: FAINT, fontVariantNumeric: "tabular-nums" }}>{x.date ? md(x.date) : ""}</span>
              <span className="min-w-0">
                <a href={x.url} target="_blank" rel="noopener noreferrer" className="hover:underline" style={{ color: SECONDARY }}>{x.title}</a>
                <span className="ml-1.5 text-[11px]" style={{ color: FAINT }}>{x.source}{x.price_only ? " · 주가 등락" : market === "US" && x.words.length ? ` · ${x.words.join(", ")}` : ""}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
      {r && (
        <p className="mt-1.5 text-[11px]" style={{ color: FAINT }}>
          제목에 회사 이름과 정해 둔 낱말(우려·소송·하향·중단·downgrade 등)이 있는 것만 원문 그대로 - 요약·판단이 아닙니다. 주가 등락만 다룬 기사는 뒤에 2건까지, 같은 날 같은 사건은 1건. 증권사 리포트의 반대 의견은 직접 찾아보세요 ·{" "}
          <a href={r.search_url} target="_blank" rel="noopener noreferrer" className="underline">&ldquo;{r.query}&rdquo; 기사 전체 보기 ↗</a>
        </p>
      )}
    </div>
  );
}

// 숫자 확인 맨 위 목록(2026-11-15 사용자: '밸류·성장 칸이 보기 힘들다', '차트 칸이 안 보인다').
// 예전엔 두 상자에 문장을 이어 써서 줄이 아무 데서나 꺾였고, 차트는 그 아래 따로 있어 눈에 안 띄었다.
// 줄마다 이름 · 핵심 값(굵게) · 근거(작게, 다음 줄)로. 판정·점수 없음 - 저장된 값 그대로(원칙 1·2).
function FactRow({ label, main, color, detail }: { label: string; main: React.ReactNode; color?: string; detail?: React.ReactNode }) {
  return (
    <div className="flex gap-3 py-2" style={{ borderTop: "1px solid var(--border)" }}>
      <span className="w-[4.5rem] shrink-0 pt-px text-[12.5px]" style={{ color: MUTED }}>{label}</span>
      <div className="min-w-0 flex-1">
        <p className="text-[14px] font-semibold" style={{ color: color ?? "var(--text-primary)", fontVariantNumeric: "tabular-nums" }}>{main}</p>
        {detail && <p className="mt-0.5 text-[12px] leading-relaxed" style={{ color: MUTED, fontVariantNumeric: "tabular-nums" }}>{detail}</p>}
      </div>
    </div>
  );
}

const dot = <span style={{ color: FAINT }}> · </span>;

function ChartRow({ f, market }: { f: Record<string, number | string | null> | null; market: "US" | "KR" }) {
  if (!f) return <FactRow label="차트" main={<span style={{ color: FAINT }}>아직 계산 전</span>} detail="평일 밤마다 갱신됩니다" />;
  const n = (k: string) => (f[k] == null ? null : Number(f[k]));
  const pos = n("pos_52w");
  const posPct = pos == null ? null : Math.round(pos * 100);
  const money = (v: number | null) => v == null ? "-" : market === "KR" ? Math.round(v).toLocaleString() + "원" : "$" + v.toFixed(2);
  const above = n("above_ma200"), slope = n("ma200_slope");
  const asOf = String(f.as_of ?? "");
  return (
    <FactRow label="차트"
      main={<>
        {above == null ? <span style={{ color: FAINT }}>200일선 기록 부족</span> : <>200일선 {above ? "위" : "아래"}</>}
        {dot}52주 범위 {posPct == null ? "-" : posPct + "%"} 위치
        {posPct != null && (
          <span className="relative ml-2 inline-block h-1.5 w-20 rounded-full align-middle" style={{ background: "var(--border)" }}>
            <span className="absolute h-2.5 w-1 rounded" style={{ top: -2, left: "calc(" + posPct + "% - 2px)", background: ACCENT }} />
          </span>
        )}
      </>}
      detail={<>
        수익률 1개월 {pct(n("ret_1m"))} · 3개월 {pct(n("ret_3m"))}
        {f.bench_ret_3m != null && <> (같은 기간 {market === "US" ? "SPY" : "코스피200"} {pct(n("bench_ret_3m"))})</>}
        <br />종가 {money(n("close"))} · 200일선 {money(n("ma200"))}{slope != null ? ` (선 ${slope > 0.002 ? "오르는 중" : slope < -0.002 ? "내리는 중" : "평평"})` : ""}
        {" "}· 52주 {money(n("low_52w"))} ~ {money(n("high_52w"))}, 고점 대비 {pct(n("from_high"))}
        {asOf && <span style={{ color: FAINT }}> · {Number(asOf.slice(5, 7))}/{Number(asOf.slice(8, 10))} 종가</span>}
      </>} />
  );
}


function CompanyView() {
  const stock = (useSearchParams().get("stock") ?? "").toUpperCase();
  const [d, setD] = useState<Company | null | undefined>(undefined);
  const [obsOpen, setObsOpen] = useState(false);
  const [weekInfo, setWeekInfo] = useState<{week:string; reasons:string[]} | null>(null);
  useEffect(() => {
    let active = true; setWeekInfo(null);
    fetch("/api/briefing?limit=1").then(r => r.json()).then(j => {
      const b = j.briefings?.[0]; if (!active || !b) return;
      const reasons = weekReasonsAll(b).get(stock) ?? [];
      const focus = b.week_focus?.stocks?.find((x: {market:string;symbol:string}) => `${x.market}:${x.symbol}` === stock);
      setWeekInfo({week:b.week, reasons:[...new Set<string>([...reasons,...(focus?.reasons ?? [])])]});
    }).catch(()=>{});
    return () => {active = false};
  }, [stock]);
  useEffect(() => {
    if (!stock) { setD(null); return; }
    setD(undefined); setObsOpen(false);
    let cancel = false;
    fetch(`/api/company?stock=${encodeURIComponent(stock)}`).then((r) => (r.ok ? r.json() : null))
      .then((j) => { if (!cancel) setD(j && !j.error ? j : null); }).catch(() => { if (!cancel) setD(null); });
    return () => { cancel = true; };
  }, [stock]);

  if (d === undefined) return <p className="text-[13px] p-6" style={{ color: MUTED }}>불러오는 중...</p>;
  if (d === null) return <EmptyState title="종목을 찾지 못했습니다" hint="주소는 /company?stock=US:MU 또는 /company?stock=KR:005930 형식입니다." />;

  const c = { market: d.market, symbol: d.symbol };
  const sc = d.screening;
  const scText = !sc ? "판정 없음 - 재무 필터 스크리닝 대상 밖이거나 아직 안 돌았습니다"
    : sc.status === "pass" ? `통과${sc.piotroski != null ? ` · F-Score ${sc.piotroski}` : ""}`
    : sc.status === "fail" ? `탈락 · ${sc.reasons.slice(0, 3).join(" · ") || "사유 미기록"}`
    : "데이터 부족 - 계산 못 한 항목이 있음(탈락 아님)";
  const scColor = !sc ? MUTED : sc.status === "pass" ? GOOD : sc.status === "fail" ? BAD : WARN;
  const cand = d.candidate;

  return (
    <div className="space-y-5 max-w-5xl">
      <PageHeader title={`${d.name ?? d.symbol}`} prefix={<span className="text-[12px] mr-2" style={{ color: MUTED }}>{d.market === "KR" ? "🇰🇷" : "🇺🇸"} {d.symbol}</span>}
        desc={[sectorKo(d.profile?.sector), d.profile?.industry].filter(Boolean).join(" · ") || "기업 기초조사 카드"}>
        <div className="flex flex-wrap gap-2 text-[12px] mt-1">
          {/* 관심 담기(2026-11-15) - 담겨 있으면 '⭐ 관심 중', 아니면 한 번 눌러 담기 */}
          <MyWatchBtn market={d.market} symbol={d.symbol} name={d.name} size="md" />
          {cand && <Link href="/watchlist" className="px-2 py-0.5 rounded underline" style={{ color: GOOD }}>재무 필터 통과 후보</Link>}
          {d.next_earnings && <span className="px-2 py-0.5 rounded" style={{ border: "1px solid var(--border)", color: SECONDARY }}>
            실적 발표 {md(d.next_earnings.date)}{d.next_earnings.estimate ? "(예상)" : ""}</span>}
          <a href={externalQuoteUrl(d.market, d.symbol)} target="_blank" rel="noopener noreferrer" className="underline" style={{ color: MUTED }}>외부 시세 ↗</a>
          <a href="#decide" className="px-2 py-0.5 rounded" style={{ border: "1px solid #453b1f", color: ACCENT }}>판단 기록 ↓</a>
        </div>
      </PageHeader>

      {/* 이 화면은?(2026-11-13) - 예전 한 줄 안내('리서치 실행 가이드 2단계 순서대로…')를 상자로. 배지 줄 아래에 둔다 */}


      {weekInfo && weekInfo.reasons.length > 0 && <Section title="이번 주 포착 이유" sub={`브리핑 대상 ${weekInfo.week}`}>
        <p className="text-sm">{weekInfo.reasons.join(" · ")}</p>
      </Section>}
      {/* ① 무엇을 하는 회사인가 */}
      <Section title="무엇을 하는 회사인가" sub={d.profile?.summary_ko ? "사업 요약(yfinance 원문을 한국어로) · 소속 테마와 근거" : "사업 요약 원문(yfinance, 영문) · 소속 테마와 근거"}>
        {d.profile?.summary_ko ? (
          <>
            <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-primary)" }}>{d.profile.summary_ko}</p>
            <details className="mt-1.5">
              <summary className="cursor-pointer text-[11.5px]" style={{ color: FAINT }}>GPT 번역 요약(숫자는 뺌) · 영문 원문 보기</summary>
              <p className="mt-1 text-[12px] leading-relaxed" style={{ color: MUTED }}>{d.profile.summary}</p>
            </details>
          </>
        ) : d.profile?.summary
          ? <p className="text-[12.5px] leading-relaxed" style={{ color: SECONDARY }}>{d.profile.summary}</p>
          : <p className="text-[12.5px]" style={{ color: MUTED }}>사업 요약 데이터 부족</p>}
        <div className="mt-3 space-y-1.5">
          {d.themes.length === 0 && <p className="text-[12.5px]" style={{ color: MUTED }}>승인된 소속 테마 없음</p>}
          {d.themes.map((t) => {
            const lk = LINKAGE[t.linkage] ?? LINKAGE.direct;
            return (
              <div key={t.theme_id} className="rounded-lg p-2.5" style={{ background: "var(--bg-inset)", border: "1px solid var(--border)" }}>
                <div className="flex flex-wrap items-center gap-2">
                  <Link href={`/radar/theme?id=${t.theme_id}&market=${d.market}`} className="text-[13px] font-bold hover:underline" style={{ color: "var(--text-primary)" }}>
                    {themeName(t.theme_id).ko}</Link>
                  <span className="text-[11px] px-1.5 rounded" style={{ color: lk.color, border: `1px solid ${lk.color}55` }}>{lk.ko}</span>
                  {t.stage && <span className="text-[11.5px]" style={{ color: MUTED }}>{t.stage}</span>}
                  <span className="ml-auto text-[12px] whitespace-nowrap" style={{ fontFamily: "var(--font-mono, monospace)" }}>
                    {([["뉴스", t.news], ["실적", t.earn], ["주가", t.price]] as const).map(([k, a]) => {
                      const ar = arrow(a); return <span key={k} className="ml-2"><span style={{ color: FAINT }}>{k}</span> <b style={{ color: ar.c }}>{ar.g}</b></span>;
                    })}
                  </span>
                  {t.label && <span className="text-[11.5px] font-bold" style={{ color: ACCENT }}>{labelWithKo(t.label)}</span>}
                </div>
                {t.segment != null && (
                  <p className="mt-1 text-[12px]" style={{ color: SECONDARY }}>
                    가치사슬 {t.segment > 0 ? <b>({t.segment}) {t.segment_label}</b> : <span style={{ color: MUTED }}>어느 구간에도 안 맞음</span>}
                    <Link href={`/radar/theme?id=${t.theme_id}&market=${d.market}`} className="ml-1.5 underline text-[11.5px]" style={{ color: FAINT }}>구간 전체 보기</Link>
                  </p>
                )}
                {t.evidence && <p className="mt-1 text-[12px] leading-relaxed" style={{ color: MUTED }}>근거: {t.evidence}</p>}
              </div>
            );
          })}
          {d.themes.some((t) => t.linkage === "peripheral") && (
            <p className="text-[11px]" style={{ color: FAINT }}>간접(peripheral)은 테마 신호 계산에 넣지 않습니다 - 테마가 좋아도 이 회사 실적과는 거리가 있을 수 있습니다.</p>
          )}
        </div>
      </Section>

      {/* ② 숫자 확인 */}
      <Section title="숫자 확인" sub="재무 필터 · 밸류 · 성장 · 차트 · 최근 8분기 · 같은 테마·업종 동료 대비">
        <div className="rounded-lg px-3 pb-0.5" style={{ background: "var(--bg-inset)", border: "1px solid var(--border)" }}>
          <div className="-mt-px">
            <FactRow label="재무 필터" main={scText} color={scColor}
              detail={sc?.screened_at ? `${sc.screened_at.slice(0, 10)} 기준 · F-Score 6 이상 + 수익성·이자보상·부채 기준` : undefined} />
          </div>
          {cand ? (
            <>
              <FactRow label="재무 상태" main={<>시가총액 {money(cand.market_cap as number | null,d.market)} · 부채비율 {cand.debt_ratio ?? "—"}{cand.debt_ratio != null ? "%" : ""} · 이자보상 {cand.interest_coverage ?? "—"}{cand.interest_coverage != null ? "배" : ""}</>} />
              <FactRow label="밸류"
                main={<>{tierLabel(cand.valuation_tier as string | null) || "등급 없음"}{dot}PSR {cand.psr != null ? Number(cand.psr).toFixed(2) : "-"}{dot}PER {cand.per != null ? Number(cand.per).toFixed(1) : "-"}</>}
                detail={cand.psr_peer_median != null && cand.valuation_basis
                  ? <>같은 {String(cand.valuation_basis).split(" · ")[0]}({String(cand.valuation_basis).split(" · ")[1] ?? ""}) {String(cand.psr_peer_n ?? "-")}곳의 PSR 중앙값 {Number(cand.psr_peer_median).toFixed(2)}</>
                  : !cand.valuation_tier && cand.psr != null ? "같은 업종 동료가 5곳 미만이라 등급 없음(데이터 부족)" : undefined} />
              <FactRow label="성장" main={(cand.growth_tier as string) ?? "-"}
                detail={<>매출 3년 연평균 {pct(cand.revenue_cagr_3y as number | null)} · 최근 1년 {pct(cand.revenue_yoy as number | null)}
                  {cand.fcf_yield_3y != null && <> · FCF 수익률(3년) {pct(cand.fcf_yield_3y as number, 1)}</>}</>} />
            </>
          ) : (
            <FactRow label="밸류·성장" main={<span style={{ color: FAINT }}>계산 안 함</span>} detail="워치리스트 후보(재무 필터 통과 등)일 때만 계산합니다" />
          )}
          <details className="py-2"><summary className="cursor-pointer text-sm">차트·기술 지표</summary><ChartRow f={d.chart ?? null} market={d.market} /><StockTechPanel market={d.market} symbol={d.symbol} /></details>
        </div>
        <div className="mt-3"><QuarterTable quarters={d.quarters} market={d.market} /></div>
        <div className="mt-3"><ThemePeerSection c={c} /></div>
      </Section>

      {/* ③ 최근 일 */}
      <Section title="최근 일" sub="공시 · 8-K · 내부자 매수 · 13F · 관심도">
        {d.market === "KR" && (
          d.kr_disclosures.length ? (
            <div className="mb-3 space-y-0.5 text-[12.5px]">
              {d.kr_disclosures.map((x) => (
                <div key={x.rcept_no} className="flex gap-2 min-w-0">
                  <span className="shrink-0 w-11" style={{ color: FAINT }}>{md(x.date)}</span>
                  <span className="shrink-0" style={{ color: x.kind === "termination" ? BAD : INFO }}>{DISC_KO[x.kind] ?? x.kind}</span>
                  <a href={`https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${x.rcept_no}`} target="_blank" rel="noopener noreferrer" className="truncate hover:underline" style={{ color: SECONDARY }}>
                    {x.title ?? "공시"}{x.pct != null ? ` (매출 대비 ${x.pct.toFixed(1)}%)` : ""}</a>
                </div>
              ))}
            </div>
          ) : <p className="mb-3 text-[12.5px]" style={{ color: MUTED }}>최근 120일 한국 공시(공급계약·해지·잠정실적 등) 없음</p>
        )}
        <div className="space-y-2">
          {d.market === "US" && <Us8kSection c={c} />}
          <InsiderSection c={c} />
          {d.market === "US" && <details><summary className="cursor-pointer text-sm">13F 기관 보유 내역</summary><InstitutionSection c={c} /></details>}
          <NarrativeSection c={c} />
        </div>
      </Section>

      {/* ④ 주의할 사실 */}
      <Section title="주의할 사실" sub="데이터에서 코드가 뽑은 것 - 판정이 아니라 확인해 볼 것">
        {d.cautions.length ? (
          <ul className="space-y-1 text-[12.5px]">
            {d.cautions.map((x, i) => (
              <li key={i} className="flex gap-2"><span style={{ color: WARN }}>⚠</span>
                <span style={{ color: SECONDARY }}>{x.text}<span className="ml-1.5 text-[11.5px]" style={{ color: FAINT }}>{x.why}</span></span></li>
            ))}
          </ul>
        ) : <p className="text-[12.5px]" style={{ color: MUTED }}>저장된 데이터에서 걸리는 것은 없습니다.</p>}
        <ContraNews stock={`${d.market}:${d.symbol}`} market={d.market} />
      </Section>

      {/* 검토 기록(2026-11-15) - 다 읽고 관심·보류·제외. 3개월 가상 매수 검증용 */}
      <Section id="decide" title="판단 기록" sub="가상 매수·보류·제외 + 내가 본 밸류·실적·차트 · 결과는 자동으로 시장 벤치마크(SPY·코스피200)와 비교">
        <DecisionPanel market={d.market} symbol={d.symbol} name={d.name} fromTool={!!cand} />
      </Section>

      {/* ⑤ 내 기록 */}
      <Section title="내 기록" sub="메모 · 정성 체크 · 관찰 노트">
        {d.mine?.note
          ? <p className="text-[12.5px] whitespace-pre-line rounded-lg p-2.5" style={{ background: "var(--bg-inset)", color: SECONDARY }}>{d.mine.note}</p>
          : <p className="text-[12.5px]" style={{ color: MUTED }}>{d.mine ? "메모 없음" : "지켜보기 목록에 없는 종목입니다"}</p>}
        <p className="mt-2 text-xs"><Link href="/my" className="underline">내 관심 목록에서 메모 편집</Link></p><details className="mt-3"><summary className="cursor-pointer text-sm">정성 체크</summary><ChecklistSection c={c} /></details>
        <div className="mt-3 text-[12.5px]">
          {d.notes.length > 0 && (
            <div className="mb-2 space-y-0.5">
              {d.notes.map((n) => (
                <p key={n.id} style={{ color: SECONDARY }}><span style={{ color: FAINT }}>{n.created_at.slice(0, 10)}</span> {n.hypothesis}</p>
              ))}
              <Link href="/my?view=notes" className="underline text-[12px]" style={{ color: INFO }}>관찰 노트에서 회고 보기</Link>
            </div>
          )}
          <button onClick={() => setObsOpen(true)} className="px-3 py-1 rounded text-[12.5px]" style={{ border: "1px solid #453b1f", color: ACCENT }}>
            + 관찰 가설 기록 (4·12주 회고)</button>
        </div>
        {obsOpen && (
          <ObservationForm kind="stock" market={d.market} ticker={d.symbol} title={`${d.name ?? d.symbol} 관찰 노트`}
            onClose={() => setObsOpen(false)} onSaved={() => setObsOpen(false)} />
        )}
      </Section>
    </div>
  );
}

export default function CompanyPage() {
  return (
    <Suspense fallback={<p className="text-[13px] p-6" style={{ color: MUTED }}>불러오는 중...</p>}>
      <CompanyView />
    </Suspense>
  );
}
