"""check_numbers 시험 — 지어낸 원본 파일(엑셀 · 한글 · 워드 · 글자 파일)과 일부러 틀린 숫자를 넣은 초안으로
다섯 가지 판정이 맞게 나오는지 본다. 실제 회사 자료는 쓰지 않는다(CI에서도 돈다).

    cd hwpx-mcp && .venv/bin/python spike/test_numbers.py
"""

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import openpyxl  # noqa: E402

from proposal_hwpx import numbers  # noqa: E402
from proposal_hwpx.builder import build_draft  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


# ── 1. 숫자 뽑기 · 정규화 ─────────────────────────────────

def vals(text: str, **kw) -> list[tuple]:
    return [(n.value if n.kind == "num" else n.date, n.unit, n.qual) for n in numbers.extract(text, **kw)]


check("금액: 쉼표 원", vals("124,000,000원") == [(124_000_000, "money", None)], str(vals("124,000,000원")))
check("금액: 1.24억 원", vals("1.24억 원") == [(124_000_000, "money", None)], str(vals("1.24억 원")))
check("금액: 1억 2,400만 원", vals("1억 2,400만 원") == [(124_000_000, "money", None)], str(vals("1억 2,400만 원")))
check("금액: 4,200만원", vals("4,200만원") == [(42_000_000, "money", None)], str(vals("4,200만원")))
check("금액: 14,500천원", vals("14,500천원") == [(14_500_000, "money", None)], str(vals("14,500천원")))
check("인원: 5만 명 → 50000", vals("5만 명") == [(50_000, "count:명", None)], str(vals("5만 명")))
check("수식어: 90여 개사", vals("90여 개사") == [(90, "count:개사", "여")], str(vals("90여 개사")))
check("수식어: 약 2만 명", vals("약 2만 명") == [(20_000, "count:명", "약")], str(vals("약 2만 명")))
check("수식어: 30시간 이상", vals("30시간 이상") == [(30, "time", "이상")], str(vals("30시간 이상")))
check("날짜: 2026. 1. 15.", vals("2026. 1. 15.") == [("2026-01-15", None, None)], str(vals("2026. 1. 15.")))
check("날짜: 2025년 4월", vals("2025년 4월") == [("2025-04", None, None)], str(vals("2025년 4월")))
check("날짜: 2023-11 ~ 2024-08", vals("2023-11 ~ 2024-08") == [("2023-11", None, None), ("2024-08", None, None)], str(vals("2023-11 ~ 2024-08")))
check("이름표는 건너뜀: SFR-02 · v1.2 · Lv3 · ISO 9001 인증 · s0:p33", vals("SFR-02 v1.2 Lv3 ISO 9001 인증 s0:p33") == [], str(vals("SFR-02 v1.2 Lv3 ISO 9001 인증 s0:p33")))
check("단위 없는 작은 숫자(표 번호)는 건너뜀", vals("표 3. 개선점 1") == [], str(vals("표 3. 개선점 1")))
check("소수는 단위 없어도 봄: α 0.91", vals("Cronbach α 0.91") == [(0.91, None, None)], str(vals("Cronbach α 0.91")))
check("표 머리 (천원) → 열 숫자에 곱함", vals("14,500", col_mult=1000) == [(14_500_000, "money", None)], str(vals("14,500", col_mult=1000)))
check("머리글 단위 읽기", numbers.header_mult("금액(천원)") == 1000 and numbers.header_mult("계약금액(원)") == 1)

parts = numbers.parse_cite("출처: 제안요청서 s0:p10, s0:p13~15 · 회사 현황 — employees (근거 CO-032)")
check("메모 읽기: 자료 2개", [p.name for p in parts] == ["제안요청서", "회사 현황"], str(parts))
check("메모 읽기: 위치 범위 펼침", parts[0].locs == ["s0:p10", "s0:p13", "s0:p14", "s0:p15"], str(parts[0].locs))
check("메모 읽기: 시트 key", "employees" in parts[1].keys and "CO-032" in parts[1].keys, str(parts[1].keys))


# ── 2. 지어낸 원본 폴더 ──────────────────────────────────

def make_sources(root: Path) -> None:
    (root / "02_자료" / "T3_실적").mkdir(parents=True)
    (root / "02_자료" / "T1_재무").mkdir(parents=True)
    (root / "01_공고").mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "기업"
    ws.append(["No", "고객사", "기간", "금액(원)", "인원"])
    ws.append([1, "가상기업 A", "2024-03 ~ 2024-09", 65_000_000, 210])
    ws2 = wb.create_sheet("대학")
    ws2.append(["대학", "프로그램", "연도", "금액(천원)"])
    ws2.append(["가상대학교", "해커톤", "2025", 14_500])
    ws3 = wb.create_sheet("만족도")
    ws3.append(["회차", "만족도", "응답률"])
    ws3.append([1, 4.6153, 0.96])
    ws3["C2"].number_format = "0%"
    wb.save(root / "02_자료" / "T3_실적" / "수행실적_정리.xlsx")
    # 실적증명서(글자 파일로 대신)
    (root / "02_자료" / "T3_실적" / "가상협회_실적증명서.txt").write_text(
        "용역 실적 증명서\n계약 금액 24,000,000원(부가세 별도)\n수강 인원 30명\n수행 기간 2025-11-03 ~ 2025-11-07\n", encoding="utf-8"
    )
    # T1 원본(열면 안 됨)
    (root / "02_자료" / "T1_재무" / "신용평가등급확인서.txt").write_text("신용등급 A0\n매출 3,100,000,000원\n", encoding="utf-8")
    # 공고문(한글) — 위치 s0:pN 확인용
    build_draft(
        title="제안요청서",
        blocks=[
            {"kind": "p", "text": "사업금액 47,200,000원(부가세 포함)", "cite": "x"},
            {"kind": "p", "text": "참여 규모 총 40명 이상", "cite": "x"},
            {"kind": "p", "text": "총 30시간 이상 운영", "cite": "x"},
        ],
        out_path=root / "01_공고" / "제안요청서.hwpx",
    )
    # 이력서(워드)
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>강의 경력 2019. 3. ~ 2025. 12.</w:t></w:r></w:p><w:p><w:r><w:t>공공기관 강의 120회</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(root / "02_자료" / "이력서_가상강사.docx", "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", doc_xml)


def rfp_pos(root: Path, needle: str) -> str:
    from proposal_hwpx import read_hwp

    for sec, p, t in read_hwp.read_hwpx(str(root / "01_공고" / "제안요청서.hwpx")):
        if needle in t:
            return f"s{sec}:p{p}"
    raise AssertionError(needle)


work = Path(tempfile.mkdtemp(prefix="check-numbers-"))
src = work / "drive"
src.mkdir()
make_sources(src)
p_money, p_people = rfp_pos(src, "47,200,000원"), rfp_pos(src, "40명")

SHEETS = {
    "회사 현황": [["key", "항목", "value", "기준일"], ["employees", "임직원 수", "42", "2025-11"], ["founded", "설립", "2018-04", ""]],
    "실적 Master": [["perf_id", "고객사", "기간", "금액(원)", "인원"], ["G01", "가상기업 A", "2024-03 ~ 2024-09", "65,000,000", "210"], ["G02", "가상협회", "2025-11", "24,000,000", "30"]],
}

CASES = [
    # (문장, 출처 메모, 기대 판정, 이름)
    ("ㅇ 임직원 42명", "회사 현황 — employees", "일치", "시트 key 행의 값"),
    ("ㅇ 임직원 39명", "회사 현황 — employees", "원본에 없음", "다른 판의 인원(39) 차단"),
    ("ㅇ 가상기업 A 65,000,000원 · 210명(2024. 3. ~ 2024. 9.)", "실적 Master — G01", "일치", "실적 Master 행"),
    ("ㅇ 가상기업 A 210명", "실적 Master — G02", "위치 밖 일치", "다른 실적 행의 값 → 위치 경고"),
    ("ㅇ 가상협회 26,400,000원", "가상협회_실적증명서", "단위·세금 차이", "VAT ×1.1 차단"),
    ("ㅇ 가상협회 26,400,000원(부가세 포함)", "가상협회_실적증명서", "일치", "부가세 기준을 밝히면 통과"),
    ("ㅇ 가상협회 24,000,000원(부가세 별도), 30명", "가상협회_실적증명서", "일치", "증명서 값 그대로"),
    ("ㅇ 해커톤 14,500,000원", "수행실적_정리", "일치", "(천원) 열 환산"),
    ("ㅇ 해커톤 14,500원", "수행실적_정리", "단위·세금 차이", "천원 단위 빠뜨림 차단"),
    ("ㅇ 만족도 4.62점, 응답률 96%", "수행실적_정리", "일치", "반올림 · 백분율 셀"),
    ("ㅇ 만족도 4.8점", "수행실적_정리", "원본에 없음", "없는 만족도 차단"),
    ("ㅇ 사업금액 47,200,000원", f"제안요청서 {p_money}", "일치", "공고문 위치 안"),
    ("ㅇ 참여 인원 40명 이상", f"제안요청서 {p_money}", "위치 밖 일치", "공고문 다른 문단"),
    ("ㅇ 강의 경력 2019. 3. ~ 2025. 12., 공공기관 강의 120회", "이력서_가상강사", "일치", "워드 이력서"),
    ("ㅇ 신용등급 A0, 매출 31억 원", "신용평가등급확인서", "판정 불가", "T1 원본은 열지 않음"),
    ("ㅇ 누적 수강생 5만 명", "없는자료_2025", "판정 불가", "출처 파일을 못 찾음"),
    ("ㅇ 총 272시간", "제안요청서 계산: 16×8 + 8×16 + 4×4", "원본에 없음", "계산식의 숫자(16)가 원본에 없으면 차단"),
    ("ㅇ 총 사업비 47,200,000원", f"RFP {p_money}", "일치", "RFP라고 적어도 제안요청서 파일을 찾음"),
    ("ㅇ 가상협회 수강 인원 32명", "가상협회_실적증명서 — 홍길동 확인 2026-12-05", "판정 불가", "담당자 확인값은 차단하지 않음"),
    ("ㅇ 가상협회 수강 인원 33명", "가상협회_실적증명서 — 담당자 확인 전 — 수행실적: 33명", "원본에 없음", "'확인 전'은 그대로 차단"),
]

blocks = [{"kind": "h1", "text": "Ⅰ. 시험"}] + [{"kind": "p", "text": t, "cite": c} for t, c, _, _ in CASES]
draft_dir = work / "drafts"
draft_dir.mkdir()
build_draft(title="숫자 대조 시험", blocks=blocks, out_path=draft_dir / "t.hwpx")

res = numbers.check(draft_dir / "t.hwpx", src, sheet_rows=SHEETS)
by_text: dict[str, list[dict]] = {}
for it in res["items"]:
    by_text.setdefault(it["text"], []).append(it)


def verdict_of(text: str) -> str:
    """그 문장의 숫자들 가운데 가장 나쁜 판정(목록에 없으면 모두 일치)."""
    order = ["원본에 없음", "단위·세금 차이", "판정 불가", "위치 밖 일치"]
    found = [it["verdict"] for it in by_text.get(text, [])]
    for v in order:
        if v in found:
            return v
    return "일치"


for text, cite, want, name in CASES:
    got = verdict_of(text)
    check(f"판정: {name}", got == want, f"기대 {want} · 결과 {got} · {by_text.get(text)}")

check("T1 파일은 읽은 목록에 없음", not any("T1" in k for k in res["sources"]), str(res["sources"]))
check("차단 건수 = 원본에 없음 + 단위·세금 차이", res["blocked"] == res["counts"]["원본에 없음"] + res["counts"]["단위·세금 차이"])
check("차단이 있으면 업로드 불가", res["ok_to_upload"] is False)
near = [it for it in res["items"] if it["text"] == "ㅇ 임직원 39명"]
check("원본에 없음: 같은 행의 값을 보여 줌", near and "42" in near[0].get("원본의 비슷한 값", []), str(near))

# 원본 폴더가 없으면: 파일 출처는 판정 불가, 시트 출처는 그대로 판정
res2 = numbers.check(draft_dir / "t.hwpx", None, sheet_rows=SHEETS)
fileonly = [it for it in res2["items"] if it["cite"].startswith("출처: 수행실적")]
check("원본 폴더 없음 → 파일 출처는 판정 불가", fileonly and all(it["verdict"] == "판정 불가" for it in fileonly), str(fileonly[:2]))
check("원본 폴더 없음 → 시트 출처는 그대로 차단", any(it["text"] == "ㅇ 임직원 39명" and it["verdict"] == "원본에 없음" for it in res2["items"]))

# 문단 하나만 다시 보기
n39 = next(it["n"] for it in res["items"] if it["text"] == "ㅇ 임직원 39명")
res3 = numbers.check(draft_dir / "t.hwpx", src, sheet_rows=SHEETS, only=[n39])
check("paragraphs로 한 문단만 다시 검사", res3["checked_numbers"] == 1 and res3["blocked"] == 1, str(res3["counts"]))

# 원본 폴더 밖 경로는 source_map으로도 못 읽음
res4 = numbers.check(draft_dir / "t.hwpx", src, sheet_rows=SHEETS, source_map={"가상협회_실적증명서": "../../etc/passwd"})
esc = [it for it in res4["items"] if it["cite"].startswith("출처: 가상협회")]
check("source_map 경로 탈출 막음", esc and all(it["verdict"] == "판정 불가" for it in esc), str(esc[:1]))

# 표: 캡션 문단 메모가 표의 출처
build_draft(
    title="표 시험",
    blocks=[
        {"kind": "p", "text": "표 1. 유사 실적", "cite": "실적 Master — G01, G02"},
        {"kind": "table", "rows": [["고객사", "금액(천원)", "인원"], ["가상기업 A", "65,000", "210"], ["가상협회", "24,000", "35"]]},
    ],
    out_path=draft_dir / "table.hwpx",
)
rt = numbers.check(draft_dir / "table.hwpx", src, sheet_rows=SHEETS)
bad = [(it["where"], it["number"], it["verdict"]) for it in rt["items"]]
check("표: (천원) 열 환산 + 캡션 출처로 대조, 35명만 차단", bad == [("표 3행 3열", "35", "원본에 없음")], str(bad))

# ── 3. 2차: 항목 확인 · 날짜·자격 규칙 · 계산식 ─────────────────
print("\n[2차]")
check("기간 뽑기: 6년 10개월 → 82개월", [(n.value, n.unit) for n in numbers.extract("강의 경력 6년 10개월")] == [(82, "duration")], str([(n.value, n.unit) for n in numbers.extract("강의 경력 6년 10개월")]))
check("기간 범위: 2025. 4. ~ 10.", numbers.date_ranges("2025. 4. ~ 10.", __import__("datetime").date(2026, 11, 1)) == [(2025 * 12 + 3, 2025 * 12 + 9)])
check("기간 합치기(겹침 제거)", numbers.merged_months([(0, 11), (6, 17), (30, 35)]) == 24)
check("계산식 읽기: 595/620", abs(numbers.calc_expr("출처: 집계 계산: 595/620")[1] - 0.95967) < 1e-4)
check("계산식 아닌 글자는 거부", numbers.calc_expr("계산: import os") is None)

src2 = work / "drive2"
(src2 / "02_자료").mkdir(parents=True)
(src2 / "02_자료" / "회사소개서_가상.txt").write_text(
    "주요 수치\n누적 수강생 21,000명 2025년 12월\n학습 플랫폼 누적 가입자 58,000명 2025년 11월\n", encoding="utf-8")
(src2 / "02_자료" / "ISO9001_인증서_가상.txt").write_text("인증 규격: ISO 9001:2015\n유효기간: 2026년 5월 14일까지\n", encoding="utf-8")
(src2 / "02_자료" / "이력서_가상강사2.txt").write_text(
    "강의 이력\n2019. 3. ~ 2021. 2. 가상대학교 시간강사\n2022. 1. ~ 현재 가상아카데미 전임강사\n", encoding="utf-8")
(src2 / "02_자료" / "만족도집계_가상.txt").write_text("수료 595명 / 등록 620명\n", encoding="utf-8")

CASES2 = [
    ("ㅇ 누적 수강생 21,000명", "회사소개서_가상", "일치", "값과 항목 모두 맞음"),
    ("ㅇ 누적 수강생 58,000명", "회사소개서_가상", "항목 확인", "가입자 수를 수강생으로 씀 → 경고"),
    ("ㅇ 누적 교육생 21,000명", "회사소개서_가상", "일치", "비슷한 말(교육생≈수강생)은 통과"),
    ("ㅇ ISO 9001 인증 보유(2026. 5. 14.까지 유효)", "ISO9001_인증서_가상", "규칙 위반", "문장의 유효기간이 기준일 전"),
    ("ㅇ ISO 9001 인증 보유", "ISO9001_인증서_가상", "규칙 위반", "원본 유효기간이 기준일 전"),
    ("ㅇ ISO 9001 인증 만료(2026. 5. 14.), 갱신 예정", "ISO9001_인증서_가상", "일치", "만료를 밝히면 통과"),
    ("ㅇ 주강사 강의 경력 6년 이상", "이력서_가상강사2", "일치", "이력서 기간 합계 ≥ 6년"),
    ("ㅇ 주강사 강의 경력 9년", "이력서_가상강사2", "규칙 위반", "이력서 기간 합계 < 9년"),
    ("ㅇ 최근 3년 이내 완료 실적: 2025. 4. ~ 10. 교육 운영", "", "판정 불가", "최근 3년 안(출처 없음만 판정 불가)"),
    ("ㅇ 최근 3년 이내 완료 실적: 2021. 3. ~ 2022. 8. 교육 운영", "회사소개서_가상", "규칙 위반", "최근 3년 밖 실적"),
    ("ㅇ 수료율 96%", "만족도집계_가상 계산: 595/620", "일치", "계산식 다시 계산(595/620=95.97%)"),
    ("ㅇ 수료율 98%", "만족도집계_가상 계산: 595/620", "규칙 위반", "계산 결과와 문장 숫자가 다름"),
    ("ㅇ 수료율(재계산) 96%", "만족도집계_가상 계산: 597/620", "원본에 없음", "식의 숫자(597)가 원본에 없음"),
]
build_draft(title="2차 시험", blocks=[{"kind": "h1", "text": "Ⅰ. 시험"}] + [
    ({"kind": "p", "text": t, "cite": c} if c else {"kind": "note", "text": "x"}) for t, c, _, _ in CASES2],
    out_path=draft_dir / "t2.hwpx")
# 출처 없는 문장은 note로 만들 수 없으므로 따로 고친다: 최근 N년 규칙은 출처가 있어도 없어도 돈다
res5 = numbers.check(draft_dir / "t2.hwpx", src2, as_of="2026-11-02")
by5: dict[str, list[dict]] = {}
for it in res5["items"]:
    by5.setdefault(it["text"], []).append(it)


def worst5(text: str) -> str:
    found = [it["verdict"] for it in by5.get(text, [])]
    for v in ["원본에 없음", "규칙 위반", "단위·세금 차이", "판정 불가", "항목 확인", "위치 밖 일치"]:
        if v in found:
            return v
    return "일치"


for text, cite, want, name in CASES2:
    if not cite:
        continue
    found = [it["verdict"] for it in by5.get(text, [])]
    # 한 문장에 판정이 여럿일 수 있다(예: 날짜가 원본에 없음 + 최근 N년 위반) — 기대한 판정이 나왔는지 본다
    ok = (not found) if want == "일치" else (want in found and (want != "항목 확인" or not any(v in numbers.BLOCKING for v in found)))
    check(f"2차 판정: {name}", ok, f"기대 {want} · 결과 {found} · {by5.get(text)}")
check("기준일이 결과에 나옴", res5["as_of"] == "2026-11-02", str(res5.get("as_of")))
check("규칙 위반도 차단 건수에 셈", res5["blocked"] >= res5["counts"]["규칙 위반"] > 0, str(res5["counts"]))
check("항목 확인은 경고(차단 아님)", "항목 확인" not in numbers.BLOCKING)

# 표: '최근 N년'은 캡션에서, 행마다 끝난 때로
build_draft(
    title="표 시험 2",
    blocks=[
        {"kind": "p", "text": "표 2. 유사 실적(최근 3년 이내 완료)", "cite": "회사소개서_가상"},
        {"kind": "table", "rows": [["사업명", "기간"], ["가상 교육 A", "2025. 4. ~ 10."], ["가상 교육 B", "2020. 3. ~ 2021. 12."]]},
    ],
    out_path=draft_dir / "table2.hwpx",
)
rt2 = numbers.check(draft_dir / "table2.hwpx", src2, as_of="2026-11-02")
viol = [(it["where"], it["verdict"]) for it in rt2["items"] if it["verdict"] == "규칙 위반"]
check("표: 캡션의 '최근 3년'으로 3행(2021-12 종료)만 위반", viol == [("표 3행", "규칙 위반")], str(viol))

# 속도
check(f"속도: {res['elapsed_ms']}ms (2초 안)", res["elapsed_ms"] < 2000)

# 같은 HWP 읽기 코드가 Skill 쪽과 같은지
skill_copy = ROOT.parent / "skills" / "proposal-draft" / "scripts" / "read_hwp.py"
if skill_copy.exists():
    check("read_hwp.py가 Skill 사본과 같음(위치 번호 일치)", skill_copy.read_bytes() == (ROOT / "proposal_hwpx" / "read_hwp.py").read_bytes())

shutil.rmtree(work, ignore_errors=True)
print(f"\n{'모두 통과' if not FAILS else f'실패 {len(FAILS)}개: ' + ', '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
