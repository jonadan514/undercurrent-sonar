"""복원 캐시·체크아웃·신규 수집본을 분리해 검증한 후 최신 목록만 적용한다."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.check_kr_universe_change import check, compare

DEFAULT_CAP = 300_000_000_000
TARGET = Path("data/kr_universe.json")
CACHE = Path(".kr-cache/universe.json")
FRESH = Path(".kr-fresh.json")
KST = timezone(timedelta(hours=9))


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        day = datetime.strptime(data["base_date"], "%Y%m%d").date()
        if day.strftime("%Y%m%d") != data["base_date"] or day > datetime.now(KST).date():
            raise ValueError("기준일 오류")
        rows = data["items"]
        cap = data["min_cap"]
        if not isinstance(cap, int) or cap <= 0 or len(rows) != data["count"] or not rows:
            raise ValueError("하한 또는 건수 오류")
        if len({row["symbol"] for row in rows}) != len(rows):
            raise ValueError("중복 종목")
        if {row["exchange"] for row in rows} != {"KOSPI", "KOSDAQ"}:
            raise ValueError("시장 누락")
        for row in rows:
            suffix = ".KS" if row["exchange"] == "KOSPI" else ".KQ"
            if (not re.fullmatch("[0-9A-Z]{6}", row["symbol"]) or not row.get("name")
                    or row["yf_symbol"] != row["symbol"] + suffix
                    or not isinstance(row["market_cap"], int) or row["market_cap"] < cap):
                raise ValueError("종목 정보 오류")
        return data
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"::warning::{path} 제외 ({exc})")
        return None


def write(path, data):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def main():
    cap = int(os.getenv("KR_MIN_CAP") or DEFAULT_CAP)
    choices = []
    candidates = {path: read(path) for path in (CACHE, TARGET, FRESH)}
    baseline = candidates[TARGET]
    if not baseline or baseline["min_cap"] != cap:
        baseline = candidates[CACHE]
    for priority, (path, data) in enumerate(candidates.items()):
        if path == FRESH and os.getenv("FETCH_RESULT") in {"failure", "skipped", "cancelled"}:
            continue
        if not data or data["min_cap"] != cap:
            continue
        if data is not baseline and baseline and cap == baseline["min_cap"]:
            old, new = baseline["items"], data["items"]
            reason = check(old, new, *compare(old, new))
            if reason:
                print(f"::warning::{path} 제외 ({reason})")
                continue
        choices.append((data["base_date"], priority, path, data))
    if not choices:
        raise SystemExit("요청 하한에 맞는 유효한 KR 유니버스가 없습니다")
    date, _, source, selected = max(choices)
    if source != TARGET:
        write(TARGET, selected)
    if cap == DEFAULT_CAP:
        write(CACHE, selected)
    if os.getenv("FETCH_RESULT") == "failure" or (FRESH.exists() and source != FRESH):
        print("::warning::신규 수집본 미사용 - 기존 검증 목록으로 진행")
    message = f"KR 유니버스 {date} / {selected['count']}종목 / {source}"
    if (datetime.now(KST).date() - datetime.strptime(date, "%Y%m%d").date()).days > 7:
        print("::warning::기준일 7일 초과 " + message)
    print(message)
    if os.getenv("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
            print(f"KR_UNIVERSE_SELECTED_SOURCE={source}", file=env)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(message, file=summary)


if __name__ == "__main__":
    main()
