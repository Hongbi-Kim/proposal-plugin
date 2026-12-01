"""초안과 수정본을 문단 단위로 비교해 바뀐 곳만 보여 준다(수정 로그의 재료). 외부 라이브러리 없음.

사용: python3 compare_drafts.py <초안 파일> <수정본 파일> [--json]
지원: hwpx · hwp · docx · txt/md
출력: 변경마다 [번호] 종류 / 수정 전 / 수정 후 (공백만 다른 문단은 같은 것으로 봄)
종료 코드: 0 정상, 1 읽기 실패, 2 사용법 오류
"""

import difflib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_hwp import read_hwp, read_hwpx  # noqa: E402

DOCX_P = re.compile(r"<w:p[ >].*?</w:p>", re.S)
DOCX_T = re.compile(r"<w:t[^>]*>([^<]*)</w:t>")


def paragraphs(path: str) -> list[str]:
    with open(path, "rb") as f:
        sig = f.read(8)
    if sig.startswith(b"PK"):
        z = zipfile.ZipFile(path)
        if "word/document.xml" in z.namelist():
            xml = z.read("word/document.xml").decode("utf-8")
            out = ["".join(DOCX_T.findall(p)) for p in DOCX_P.findall(xml)]
        else:
            out = [t for _, _, t in read_hwpx(path)]
    elif sig == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
        out = [t for _, _, t in read_hwp(path)]
    else:
        out = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    return [t.strip() for t in out if t and t.strip()]


def norm(t: str) -> str:
    return re.sub(r"\s+", "", t)


SENT = re.compile(r"(?<=[가-힣]\.)\s+")  # 한글로 끝나는 문장의 마침표 뒤에서만 나눈다(「Ⅱ.」 같은 제목 번호는 안 나눔)
MATCH = 0.35  # 이 비율 이상 비슷하면 같은 문장을 고친 것으로 본다


def sentences(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        out += [x.strip() for x in SENT.split(line) if x and x.strip()]
    return out


def pair(before: list[str], after: list[str]) -> list[dict]:
    """큰 변경 묶음을 문장 단위로 쪼개 가장 비슷한 문장끼리 짝짓는다. 짝 없는 문장은 삭제·추가."""
    bs, as_ = sentences(before), sentences(after)
    scores = sorted(((difflib.SequenceMatcher(a=norm(x), b=norm(y), autojunk=False).ratio(), i, j)
                     for i, x in enumerate(bs) for j, y in enumerate(as_)), reverse=True)
    used_b, used_a, pairs = set(), set(), {}
    for r, i, j in scores:
        if r < MATCH:
            break
        if i in used_b or j in used_a:
            continue
        used_b.add(i); used_a.add(j); pairs[i] = j
    out = []
    for i, x in enumerate(bs):
        if i in pairs:
            y = as_[pairs[i]]
            if norm(x) != norm(y):
                out.append({"kind": "바뀜", "before": x, "after": y})
        else:
            out.append({"kind": "삭제", "before": x, "after": "(삭제)"})
    for j, y in enumerate(as_):
        if j not in used_a:
            out.append({"kind": "추가", "before": "(없음)", "after": y})
    return out


def compare(a: list[str], b: list[str]) -> list[dict]:
    sm = difflib.SequenceMatcher(a=[norm(x) for x in a], b=[norm(x) for x in b], autojunk=False)
    changes = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and (i2 - i1 > 1 or j2 - j1 > 1):
            changes += pair(a[i1:i2], b[j1:j2])  # 여러 문단이 한꺼번에 바뀌면 문장 단위로 짝짓기
            continue
        kind = {"replace": "바뀜", "delete": "삭제", "insert": "추가"}[op]
        changes.append({"kind": kind, "before": "\n".join(a[i1:i2]) or "(없음)", "after": "\n".join(b[j1:j2]) or "(삭제)"})
    return changes


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(args) != 2:
        print(__doc__)
        sys.exit(2)
    try:
        a, b = paragraphs(args[0]), paragraphs(args[1])
    except (ValueError, zipfile.BadZipFile, OSError) as e:
        print("읽기 실패: " + str(e), file=sys.stderr)
        sys.exit(1)
    changes = compare(a, b)
    if "--json" in sys.argv:
        print(json.dumps(changes, ensure_ascii=False, indent=1))
        return
    print(f"초안 {len(a)}문단 · 수정본 {len(b)}문단 · 바뀐 곳 {len(changes)}")
    for n, c in enumerate(changes, 1):
        print(f"\n[{n}] {c['kind']}\n  수정 전: {c['before']}\n  수정 후: {c['after']}")


if __name__ == "__main__":
    main()
