"""위키 표에서 코드가 밀린 행을 국내 종목 목록과 대조한다. 회사명과 업종은 함께 유지한다."""
import json
from pathlib import Path

UNIVERSE = Path(__file__).resolve().parents[1] / "data/kr_universe.json"
CORRECTIONS = {
    ("111770", "에이피알"): ("영원무역", "278470"),
    ("139480", "영원무역"): ("이마트", "111770"),
}


def verified_code(code, name):
    rule = CORRECTIONS.get((code, name))
    if not rule:
        return code
    actual, corrected = rule
    try:
        items = json.loads(UNIVERSE.read_text(encoding="utf-8"))["items"]
        pairs = [(item["symbol"], item["name"]) for item in items
                 if item["symbol"] in {code, corrected}]
    except (OSError, ValueError, TypeError, KeyError):
        pairs = []
    if len(pairs) != 2 or (code, actual) not in pairs or (corrected, name) not in pairs:
        raise ValueError(f"위키 {code} {name} 오류 - 두 종목을 확인할 수 없어 검증 중단")
    print(f"::warning::위키 {code} {name} 오류 - 국내 목록으로 {code} {actual}, {corrected} {name} 확인")
    return corrected
