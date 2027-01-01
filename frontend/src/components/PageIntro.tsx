import { PAGE_INTROS, type PageIntro as Intro, type PageIntroKey } from "@/src/lib/pageIntros";

export default function PageIntro({ k }: { k: PageIntroKey }) {
  const intro: Intro = PAGE_INTROS[k];
  return <details className="print-hidden mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
    <summary className="cursor-pointer">화면 안내</summary>
    <p className="mt-1">{intro.what} · {intro.when}</p>
    {intro.note && <p>{intro.note}</p>}
    <a href="/guide" className="underline">사용법 및 용어 사전</a>
  </details>;
}
