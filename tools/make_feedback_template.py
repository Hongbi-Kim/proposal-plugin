"""④ 성과 환류 — 05_성과문서 시트 양식(xlsx) 만들기. 개발·관리자용(Skill 패키지에는 들어가지 않음).

실행: python3 tools/make_feedback_template.py  (openpyxl 필요)
결과: skills/performance-feedback/assets/performance_sheet_template.xlsx (파일 이름은 영문 — .skill 묶음 안에서 한글 이름이 깨질 수 있음)
      (구글 드라이브에 올리면 구글 시트로 바뀜. Skill이 처음 쓸 때 사용자 확인 후 올린다)

열 이름 규칙: 영어 key만(팀 템플릿 C-1과 같음). 한글 뜻은 「열 설명」 탭. Skill은 key로 열을 찾는다. 기준: doc/성과환류_템플릿.md C-1·C-5·C-6.
초기 데이터: 자료/04_결과자료(결과통보 4·평가의견 3) · 자료/05_작성참고(사업이해 AI초안 → 수정본).
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

OUT = Path(__file__).resolve().parents[1] / "skills" / "performance-feedback" / "assets" / "performance_sheet_template.xlsx"

# (한글, key, 채우는 곳)
RESULT_COLS = [
    ("결과ID", "result_id", "자동"), ("공고번호", "notice_id", "공고 수집"), ("공고명", "title", "공고 수집"), ("발주기관", "agency", "공고 수집"),
    ("고객 유형", "client_type", "Skill 초안·서하늘 확인"), ("프로젝트 유형", "project_type", "Skill 초안·서하늘 확인"),
    ("스코프", "scope_tags", "Skill 초안·서하늘 확인"), ("교육 대상", "audience", "Skill 초안·서하늘 확인"), ("예산 구간", "budget_band", "자동(사업금액)"),
    ("참여 결정", "decision", "대표"), ("No-go 사유", "nogo_reason", "대표"), ("No-go 메모", "nogo_note", "대표"),
    ("결정자", "decided_by", "자동"), ("결정일", "decided_at", "자동"), ("Fit 점수", "fit_score", "추천"), ("CHECK 항목", "hard_check_items", "추천"),
    ("사업금액", "budget_krw", "공고 수집(추정가격+부가세)"), ("투찰금액", "bid_krw", "낙찰결과"), ("투찰 비율", "bid_ratio", "자동"),
    ("낙찰금액", "award_krw", "낙찰결과"), ("낙찰 비율", "award_ratio", "자동"),
    ("결과", "outcome", "Claude 채팅(낙찰결과 초안을 서하늘이 확인)"), ("순위", "rank", "낙찰결과"), ("참가 업체 수", "bidders", "낙찰결과"),
    ("기술 점수", "tech_score", "Skill(결과통보)"), ("적격 기준", "pass_score", "Skill(결과통보)"),
    ("탈락 사유 태그", "reason_tags", "Skill 초안·서하늘 확인"), ("평가 의견 원문", "eval_doc_link", "서하늘(04_회고)"),
    ("차별화 포인트", "differentiators", "③ 초안 작성"), ("커리큘럼", "curriculum_id", "③ 초안 작성"), ("강사", "instructors", "③ 초안 작성"),
    ("소회(선택)", "author_note", "서하늘(선택)"), ("다음 제안에 반영", "next_action", "서하늘(필수)"),
    ("스페이스", "space_link", "자동"), ("최종본", "final_doc_link", "③ 초안 작성"), ("입력일", "entered_at", "자동"),
]
EVAL_COLS = [("결과ID", "result_id"), ("평가 항목", "eval_item"), ("의견 원문", "comment"), ("태그", "reason_tag"), ("확인", "confirmed")]
EDIT_COLS = [("결과ID", "result_id"), ("절", "section"), ("수정 전", "before"), ("수정 후", "after"), ("수정 사유", "edit_reason"), ("수정한 사람", "edited_by"), ("확인", "confirmed")]

RESULTS = [
    {"result_id": "R-2025-01", "title": "공공기관 신규 직원 AI 활용 교육 용역", "agency": "○○공단", "client_type": "중앙부처·공공기관", "project_type": "교육 용역", "scope_tags": "집합 교육", "outcome": "선정", "entered_at": "2025-07-11"},
    {"result_id": "R-2025-02", "title": "이러닝 플랫폼 고도화", "agency": "○○진흥원", "client_type": "지자체·진흥원·전담기관", "project_type": "이러닝 플랫폼·콘텐츠 구축", "scope_tags": "플랫폼 구축", "outcome": "탈락", "tech_score": 71.5, "pass_score": 85, "reason_tags": "R1, R3, R6", "entered_at": "2025-09-02"},
    {"result_id": "R-2025-03", "title": "2025 재학생 AI 역량강화 교육 용역(1차년도)", "agency": "○○대학교 산학협력단", "client_type": "대학", "project_type": "교육 용역", "scope_tags": "집합 교육", "audience": "대학(원)생", "outcome": "탈락", "rank": 2, "bidders": 3, "reason_tags": "R1, R2, R4", "next_action": "학과별 맞춤 설계를 목차 단계에서 확정", "entered_at": "2025-10-20"},
    {"result_id": "R-2025-04", "title": "AI 바우처 공급기업", "agency": "○○전담기관", "client_type": "지자체·진흥원·전담기관", "project_type": "AI 바우처 공급기업", "scope_tags": "컨설팅·자문", "outcome": "탈락", "reason_tags": "R2, R4, R5", "entered_at": "2025-12-05"},
]
EVALS = [
    ("R-2025-02", "수행 실적", "유사 SW 사업 실적의 규모와 역할이 구체적으로 제시되지 않음", "R1"),
    ("R-2025-02", "기술 방안", "요구사항 대응표가 일부 요구사항을 누락함(보안 요구 3건)", "R3"),
    ("R-2025-02", "사업 관리", "일정·품질 관리 방안이 일반적임", "R6"),
    ("R-2025-03", "수행 실적", "유사 실적은 있으나 대상·인원·성과가 구체적이지 않음", "R1"),
    ("R-2025-03", "교육 내용", "커리큘럼이 학과 특성을 반영하지 못함", "R4"),
    ("R-2025-03", "차별성", "타 업체와 구별되는 강점이 드러나지 않음", "R2"),
    ("R-2025-04", "솔루션 성숙도", "도입 사례가 부족함", "R5"),
    ("R-2025-04", "차별성", "유사 솔루션과 비교한 강점이 불분명함", "R2"),
    ("R-2025-04", "수요기업 적합성", "수요기업 맞춤 방안이 일반적임", "R4"),
]
EDITS = [
    ("Ⅱ. 사업 이해", "누적 수강생 5만 명 이상의 압도적인 경험을 보유", "누적 수강생은 21,000명(2025년 12월 기준)임", "M1"),
    ("Ⅱ. 사업 이해", "대학 교육의 혁신적인 미래를 여는 AI 역량강화의 새로운 패러다임", "사업 목적(제목만)", "M2"),
    ("Ⅱ. 사업 이해", "이는 본 사업의 성공을 보장하는 초석이 될 것입니다", "(삭제)", "M3"),
    ("Ⅱ. 사업 이해", "3차년도 후속 사업으로 자연스럽게 확장되어 … 기여할 것으로 기대됩니다", "(삭제)", "M3"),
    ("Ⅱ. 사업 이해", "서술형 문단(…목적이 있다고 할 수 있습니다)", "□재학생의 AI 활용 역량 강화 / ㅇC대학교는 … 목적으로 둠", "M4"),
    ("Ⅱ. 사업 이해", "(없음)", "□과업지시서가 정한 운영 규모는 60회차, 1회 50분, 반별 25명 내외임", "M5"),
    ("Ⅱ. 사업 이해", "향상시킬 것입니다 · 목적이 있다고 할 수 있습니다", "운영함 · 목적으로 둠", "M6"),
    ("Ⅱ. 사업 이해", "표 2. 학생 중심의 맞춤형 교육을 통해 … 도약시키는 것을 목표로 함", "표 2. 교육 영역별 내용(프로젝트: 학과별 결과물 제작과 발표)", "M7"),
]

HEAD = Font(bold=True)
FILL = PatternFill("solid", fgColor="E8EAED")


def sheet(ws, cols, rows):
    ws.append([key for _, key, *_ in cols])
    for c in ws[1]:
        c.font, c.fill = HEAD, FILL
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows:
        ws.append(r)
    ws.freeze_panes = "B2"
    for i, col in enumerate(cols, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 14 if i > 1 else 11


def main() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "건별 결과"
    keys = [c[1] for c in RESULT_COLS]
    sheet(ws, RESULT_COLS, [[r.get(k, "") for k in keys] for r in RESULTS])
    sheet(wb.create_sheet("평가 의견"), EVAL_COLS, [[*e, "Y"] for e in EVALS])
    sheet(wb.create_sheet("수정 로그"), EDIT_COLS, [["R-2025-03", s, b, a, m, "서하늘", "Y"] for s, b, a, m in EDITS])
    # 열 설명 탭 — 데이터 탭 옆에 두지 않는다(행을 추가할 때 섞이지 않게)
    guide = wb.create_sheet("열 설명")
    guide.append(["탭", "열(key)", "뜻", "채우는 곳"])
    for c in guide[1]:
        c.font, c.fill = HEAD, FILL
    for k, key, src in RESULT_COLS:
        guide.append(["건별 결과", key, k, src])
    for k, key in EVAL_COLS:
        guide.append(["평가 의견", key, k, "Skill 초안 → 서하늘 확인(confirmed=Y). 1줄 = 평가 의견 한 줄"])
    for k, key in EDIT_COLS:
        guide.append(["수정 로그", key, k, "Skill 초안 → 서하늘 확인(confirmed=Y). 1줄 = 초안→수정본 변경 1건"])
    for col, w in zip("ABCD", (11, 20, 16, 40)):
        guide.column_dimensions[col].width = w
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(OUT, "— 건별 결과", len(RESULTS), "· 평가 의견", len(EVALS), "· 수정 로그", len(EDITS))


if __name__ == "__main__":
    main()
