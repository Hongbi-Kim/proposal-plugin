#!/usr/bin/env python3
"""
공고 하나의 「요청 기록」 xlsx 를 만든다. 드라이브에 올릴 때 구글 시트로 변환되며,
그 뒤로는 구글 시트 도구로 같은 파일의 칸만 고친다(상태 갱신·다시 알림 기록).

    python3 request_log.py <입력.json> <출력.xlsx>

입력 JSON (모르는 값은 빈 문자열)
{
  "notice": {"no": "R26BK01850754", "title": "…", "deadline": "2026-11-02 10:00",
             "sources": "제안요청서.hwp, 입찰공고문.hwpx"},
  "items": [   # 2·3단계의 필요 자료 전부(요청하지 않는 것도 포함). 구글챗 이메일은 여기 넣지 않음(요청 기록에만)
    {"name": "사업자등록증", "kind": "입찰 제출", "how": "요청", "condition": "사본 1부",
     "evidence": "공고문 s0:p53", "owner": "오은재", "level": "T3",
     "existing": "", "upload_to": "https://drive.google.com/…(취합_T3)", "requested": "2026-10-20",
     "due": "2026-10-28", "status": "요청함", "note": "CO-007"}
  ],
  "requirements": [  # 2단계 RFP 요구사항 표
    {"group": "평가 배점", "text": "기술 80(정량 10·정성 70) / 가격 20, 기술 68점 미만 협상 제외", "evidence": "RFP s1:p161~p167", "check": ""}
  ],
  "schedule": [  # 2단계 마감 역산 일정 (공고 일정 + 우리 일정)
    {"group": "공고", "name": "입찰등록·제안서 접수 마감", "at": "2026-11-02 11:00", "dday": "D-0", "basis": "공고문 s0:p29"},
    {"group": "우리", "name": "대표 승인 요청", "at": "2026-10-31", "dday": "D-2", "basis": "제출 마감 − 검토 2일"}
  ],
  "requests": [  # 4단계에서 보낸(또는 문안을 넘긴) 메시지, 자료 1건 = 1줄
    {"at": "2026-10-20 14:05", "owner": "오은재", "contact": "…", "type": "첫 요청",
     "items": "1, 2, 5", "via": "구글챗 자동", "result": "보냄", "message": "…", "note": ""}
  ]
}
openpyxl 이 필요하다(코드 실행 환경에 기본으로 있음).
"""
import json
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

# (헤더, 입력 키, 열 너비) — 열 순서는 references/request-log.md 의 열 문자와 같아야 한다.
ITEM_COLS = [
    ("No", None, 5), ("자료명(원문)", "name", 28), ("구분", "kind", 12), ("받는 방법", "how", 14),
    ("조건(원문)", "condition", 30), ("근거 위치", "evidence", 18), ("담당자", "owner", 10),
    ("민감도", "level", 8), ("드라이브 위치", "existing", 30), ("올릴 곳", "upload_to", 30),
    ("요청일", "requested", 12), ("회신 기한", "due", 12), ("상태", "status", 10),
    ("받은 파일", "received", 30), ("확인일", "checked", 12), ("메모", "note", 30),
]
REQT_COLS = [("구분", "group", 12), ("요건(원문 표현)", "text", 70), ("근거 위치", "evidence", 22), ("확인", "check", 36)]
SCHED_COLS = [("구분", "group", 8), ("일정", "name", 30), ("날짜·시각", "at", 18), ("D-day", "dday", 8), ("근거·계산", "basis", 40)]
REQ_COLS = [
    ("일시", "at", 17), ("담당자", "owner", 10), ("연락처(구글챗)", "contact", 22), ("종류", "type", 10),
    ("요청 자료(No)", "items", 12), ("방식", "via", 12), ("결과", "result", 14),
    ("메시지", "message", 60), ("비고", "note", 30),
]
HOW = ["요청", "재발급 요청", "드라이브 재사용", "서하늘 작성", "계약 시", "담당자 미정", "확인 필요"]
STATUS = ["요청 전", "요청함", "받음", "아직", "확인 필요", "해당 없음"]
KIND = ["입찰 제출", "정량평가 증빙", "제안서 작성"]
LEVEL = ["T1", "T2", "T3", "T4"]
VIA = ["구글챗 자동", "복사 문안"]
RESULT = ["보냄", "막힘", "실패", "직접 발송 요청"]
TYPE = ["첫 요청", "다시 알림"]

HEAD_FILL = PatternFill("solid", fgColor="DCE6F1")
BOLD = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")


def col(i):
    return chr(ord("A") + i)


def header(ws, cols):
    ws.append([h for h, _, _ in cols])
    for i, (_, _, w) in enumerate(cols):
        c = ws.cell(row=1, column=i + 1)
        c.font, c.fill, c.alignment = BOLD, HEAD_FILL, WRAP
        ws.column_dimensions[col(i)].width = w
    ws.freeze_panes = "B2"


def dropdown(ws, cols, key, options, rows=300):
    idx = [k for _, k, _ in cols].index(key)
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col(idx)}2:{col(idx)}{rows}")


def build(data, out):
    n = data.get("notice", {})
    items = data.get("items", [])
    reqs = data.get("requests", [])
    for it in items:
        if it.get("level") and it["level"] not in LEVEL:
            raise SystemExit(f"민감도 값이 이상합니다: {it.get('name')} → {it['level']} (가능: {', '.join(LEVEL)})")
        if it.get("how") not in HOW:
            raise SystemExit(f"받는 방법 값이 이상합니다: {it.get('name')} → {it.get('how')} (가능: {', '.join(HOW)})")
        it.setdefault("status", "요청 전" if it["how"] in ("요청", "재발급 요청") else "해당 없음")
        if it["status"] not in STATUS:
            raise SystemExit(f"상태 값이 이상합니다: {it.get('name')} → {it['status']} (가능: {', '.join(STATUS)})")

    wb = Workbook()
    ws = wb.active
    ws.title = "요약"
    status_col = col([k for _, k, _ in ITEM_COLS].index("status"))
    how_col = col([k for _, k, _ in ITEM_COLS].index("how"))
    rows = [
        ("공고번호", n.get("no", "")), ("공고명", n.get("title", "")), ("입찰 마감", n.get("deadline", "")),
        ("읽은 문서", n.get("sources", "")),
        ("", ""),
        ("필요 자료(전체)", "=COUNTA('필요 자료'!B2:B300)"),
        ("요청 대상", f"=COUNTIF('필요 자료'!{how_col}2:{how_col}300,\"요청\")+COUNTIF('필요 자료'!{how_col}2:{how_col}300,\"재발급 요청\")"),
        ("드라이브 재사용", f"=COUNTIF('필요 자료'!{how_col}2:{how_col}300,\"드라이브 재사용\")"),
        ("담당자 미정·확인 필요", f"=COUNTIF('필요 자료'!{how_col}2:{how_col}300,\"담당자 미정\")+COUNTIF('필요 자료'!{how_col}2:{how_col}300,\"확인 필요\")"),
        ("받음", f"=COUNTIF('필요 자료'!{status_col}2:{status_col}300,\"받음\")"),
        ("아직", f"=COUNTIF('필요 자료'!{status_col}2:{status_col}300,\"요청함\")+COUNTIF('필요 자료'!{status_col}2:{status_col}300,\"아직\")"),
    ]
    for r in rows:
        ws.append(list(r))
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 60
    for r in range(1, len(rows) + 1):
        ws.cell(row=r, column=1).font = BOLD
    ws.append([])
    ws.append(["※ 자료 내용(금액·등급·개인정보)은 적지 않습니다. 자료 이름·조건·상태만 기록합니다."])

    for title, cols, rows_ in (("RFP 요구사항", REQT_COLS, data.get("requirements", [])), ("일정", SCHED_COLS, data.get("schedule", []))):
        ws_ = wb.create_sheet(title)
        header(ws_, cols)
        ws_.freeze_panes = "A2"
        for r in rows_:
            ws_.append([r.get(k, "") for _, k, _ in cols])
        for row in ws_.iter_rows(min_row=2):
            for c in row:
                c.alignment = WRAP

    wi = wb.create_sheet("필요 자료")
    header(wi, ITEM_COLS)
    for i, it in enumerate(items, start=1):
        wi.append([i] + [it.get(k, "") for _, k, _ in ITEM_COLS[1:]])
    for row in wi.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
    dropdown(wi, ITEM_COLS, "kind", KIND)
    dropdown(wi, ITEM_COLS, "how", HOW)
    dropdown(wi, ITEM_COLS, "level", LEVEL)
    dropdown(wi, ITEM_COLS, "status", STATUS)

    wr = wb.create_sheet("요청 기록")
    header(wr, REQ_COLS)
    for rq in reqs:
        wr.append([rq.get(k, "") for _, k, _ in REQ_COLS])
    for row in wr.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
    dropdown(wr, REQ_COLS, "type", TYPE)
    dropdown(wr, REQ_COLS, "via", VIA)
    dropdown(wr, REQ_COLS, "result", RESULT)

    wb.save(out)
    print(f"만듦: {out} — 요구사항 {len(data.get('requirements', []))}개, 일정 {len(data.get('schedule', []))}개, 필요 자료 {len(items)}건, 요청 기록 {len(reqs)}건")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        build(json.load(f), sys.argv[2])
