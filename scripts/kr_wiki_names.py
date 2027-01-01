"""위키의 알려진 잘못된 코드·사명 조합은 두 종목을 함께 확인해야 보정한다."""
import json
from pathlib import Path

UNIVERSE = Path(__file__).resolve().parents[1] / "data/kr_universe.json"


def verified_name(code, name):
    if (code, name) != ("111770", "에이피알"):
        return name
    try:
        items = json.loads(UNIVERSE.read_text(encoding="utf-8"))["items"]
        pairs = [(item["symbol"], item["name"]) for item in items
                 if item["symbol"] in {"111770", "278470"}]
    except (OSError, ValueError, TypeError, KeyError):
        pairs = []
    if sorted(pairs, key=lambda pair: pair[0]) != [("111770", "영원무역"), ("278470", "에이피알")]:
        raise ValueError("위키 111770 에이피알 오류 - 두 종목을 확인할 수 없어 검증 중단")
    print("::warning::위키 111770 에이피알 오류 - 국내 목록으로 111770 영원무역, 278470 에이피알 확인")
    return "영원무역"
