"use client";
import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import WatchlistPage from "../watchlist/page";
import NotesPage from "../notes/page";
import DecisionScorecard from "@/src/components/DecisionScorecard";
import PageHeader from "@/src/components/PageHeader";

function MineView() {
  const view = useSearchParams().get("view") ?? "stocks";
  return <div className="space-y-4">
    <PageHeader title="내 관심" desc="지켜보는 기업, 관찰 가설과 판단 결과를 한곳에서 확인합니다." />
    <nav aria-label="내 관심 세부 메뉴" className="flex flex-wrap gap-2">
      {([["stocks","관심 종목"],["notes","관찰·회고"],["decisions","판단 결과"]] as const).map(([id,label]) => <Link key={id} href={id==="stocks"?"/my":`/my?view=${id}`} aria-current={view===id?"page":undefined} className="px-3 py-2 rounded border text-sm" style={{borderColor:"var(--border)",color:view===id?"var(--accent)":"var(--text-secondary)"}}>{label}</Link>)}
      <Link href="/briefing#mine" className="px-3 py-2 text-sm underline">이번 주 소식</Link>
      <Link href="/calendar" className="px-3 py-2 text-sm underline">일정</Link>
    </nav>
    {view==="notes" ? <NotesPage /> : view==="decisions" ? <DecisionScorecard /> : <WatchlistPage />}
  </div>;
}
export default function MyPage(){return <Suspense fallback={<p>불러오는 중…</p>}><MineView /></Suspense>}
