"""테마 라벨·신호 사후 확인을 한 건씩 출력 (읽기 전용, 2026-11-30 - 성적표 덤프가 잘려 라벨별 12주 결과를 못 읽었다).

signal_log(theme_label 등) + signal_outcomes + signal_universe_returns를 붙여 주·시장·테마·라벨마다
4주·12주 수익률(소속 기업 중앙값), 유니버스 중앙값, 그 차이를 찍는다. 끝에 라벨별 요약(건수·차이 중앙값·앞선 건수).
점수·결론 없음 - 표본이 작다.

    python scripts/report_label_outcomes.py                 # theme_label
    python scripts/report_label_outcomes.py --kind theme_busier
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.db.data_store import get_db  # noqa: E402

H = (28, 84)


def _f(v):
    return None if v in (None, "") else float(v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="theme_label")
    args = ap.parse_args()
    conn = get_db()
    univ = {(m, w): {h: _f(v) for h, v in zip(H, vs)} for m, w, *vs in
            conn.execute("SELECT market, week, univ_28d, univ_84d FROM signal_universe_returns").fetchall()}
    rows = conn.execute(
        "SELECT l.week, l.market, l.symbol, l.detail, l.backfilled, o.ret_28d, o.ret_84d, o.n_priced "
        "FROM signal_log l LEFT JOIN signal_outcomes o ON o.week = l.week AND o.kind = l.kind AND o.market = l.market AND o.symbol = l.symbol "
        "WHERE l.kind = ? ORDER BY l.market, l.week, l.symbol", (args.kind,)).fetchall()
    print(f"{args.kind}: {len(rows)}건")
    summ: dict[tuple, dict[int, list]] = {}
    for week, mk, sym, detail, bf, r28, r84, npr in rows:
        d = json.loads(detail or "{}")
        lab = d.get("label") or ("quiet" if d.get("quiet_axes") else "-")
        u = univ.get((mk, week), {})
        cells = []
        for h, r in zip(H, (_f(r28), _f(r84))):
            ub = u.get(h)
            ex = None if r is None or ub is None else r - ub
            cells.append(f"{h // 7}주 {'-' if r is None else f'{r * 100:+.1f}%'}(유니버스 {'-' if ub is None else f'{ub * 100:+.1f}%'}, 차이 {'-' if ex is None else f'{ex * 100:+.1f}%p'})")
            if ex is not None:
                summ.setdefault((mk, lab), {}).setdefault(h, []).append(ex)
        print(f"{mk} {week} {lab:16} {sym:22} 기업 {npr or '-'}{' 소급' if bf else ''} | " + " | ".join(cells))
    print("\n== 요약(유니버스 대비 차이) ==")
    for (mk, lab), byh in sorted(summ.items()):
        parts = []
        for h in H:
            xs = byh.get(h) or []
            if xs:
                parts.append(f"{h // 7}주 n={len(xs)} 중앙값 {statistics.median(xs) * 100:+.1f}%p · 앞섬 {sum(x > 0 for x in xs)}")
        print(f"{mk} {lab}: " + " / ".join(parts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
