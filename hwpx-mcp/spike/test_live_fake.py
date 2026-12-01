"""B. 실시간 방식 — 가짜 한글 객체로 '호출 순서와 흐름'만 확인한다.
실제 한글이 이 액션들을 똑같이 처리하는지는 Windows PC에서 확인해야 한다(이 시험은 그것을 보장하지 않는다).
"""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proposal_hwpx import live_hwp  # noqa: E402


class FakeHwp:
    """문단 목록 + 커서(문단 번호)로 한글을 흉내 낸다. 표·메모는 기록만 한다."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.cur = 0
        self.mode = "body"  # body | table | memo
        self.tables, self.memos, self.calls = [], [], []
        self.selection = None
        self._cell = None
        outer = self

        class HAction:
            def GetDefault(self, name, hset):
                outer.calls.append(("GetDefault", name))

            def Execute(self, name, hset):
                outer.calls.append(("Execute", name))
                return outer._execute(name, hset)

            def Run(self, name):
                outer.calls.append(("Run", name))
                outer._run(name)

        self.HAction = HAction()
        self.HParameterSet = SimpleNamespace(
            HInsertText=SimpleNamespace(HSet="HInsertText"),
            HFindReplace=SimpleNamespace(HSet="HFindReplace"),
            HTableCreation=SimpleNamespace(HSet="HTableCreation"),
        )

    # 한글 API 흉내
    def GetPos(self):
        return (0 if self.mode == "body" else 1, self.cur, len(self.lines[self.cur]))

    def SetPos(self, lst, para, pos):
        self.cur = para

    def MovePos(self, where):
        if where == 2:
            self.cur = 0

    def FindDir(self, name):
        return 2

    def GetTextFile(self, fmt, opt):
        if opt == "saveblock":
            return self.lines[self.cur]
        return "\r\n".join(self.lines)

    def _execute(self, name, hset):
        p = self.HParameterSet
        if name == "InsertText":
            text = p.HInsertText.Text
            if self.mode == "table":
                self.tables[-1]["cells"].append(text)
            elif self.mode == "memo":
                self.memos[-1]["text"] += text
            else:
                self.lines[self.cur] += text
        elif name == "TableCreate":
            t = p.HTableCreation
            self.tables.append({"rows": t.Rows, "cols": t.Cols, "after_line": self.cur, "cells": []})
            self.mode = "table"
        elif name == "RepeatFind":
            for i, ln in enumerate(self.lines):
                if p.HFindReplace.FindString in ln:
                    self.cur, self.selection = i, p.HFindReplace.FindString
                    return True
            return False
        elif name == "AllReplace":
            self.lines = [ln.replace(p.HFindReplace.FindString, p.HFindReplace.ReplaceString) for ln in self.lines]
        return True

    def _run(self, name):
        if name == "BreakPara":
            self.cur += 1
            self.lines.insert(self.cur, "")
        elif name == "Delete" and self.selection:
            self.lines[self.cur] = self.lines[self.cur].replace(self.selection, "", 1)
            self.selection = None
        elif name == "InsertFieldMemo":
            self.memos.append({"line": self.cur, "text": ""})
            self.mode = "memo"
        elif name == "CloseEx":
            self.mode = "body"


FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


doc = ["Ⅱ. 제안업체 일반", "□ 강사 프로필 및 인력 배정", "[표: 강사 배정]", "□ 프로그램 상세 설계"]

# 1) 상태·읽기
fake = FakeHwp(doc)
fake.cur = 1
live = live_hwp.Live(fake)
st = live_hwp.status(live)
check("커서 문단 읽기", st["cursor_paragraph"] == "□ 강사 프로필 및 인력 배정" and st["in_body"], str(st))
rd = live_hwp.read(live)
check("본문 읽기", [p["text"] for p in rd["paragraphs"]] == doc, str(rd["paragraphs"]))

# 2) 커서 자리에 블록 쓰기(출처는 메모)
fake = FakeHwp(doc)
fake.cur = 1
live = live_hwp.Live(fake)
live_hwp.write_blocks(live, [
    {"kind": "p", "text": "임직원 42명(2025.11 기준)", "cite": "회사소개서_2025.pdf"},
    {"kind": "skip", "text": "추가 강사 프로필", "why": "이력서 미회신(기한 10-28)"},
])
check("블록이 커서 아래에 순서대로", fake.lines[2:5] == ["ㅇ 임직원 42명(2025.11 기준)", "[건너뜀] 추가 강사 프로필", "↳ 이력서 미회신(기한 10-28)"], str(fake.lines))
check("출처 메모가 해당 문장에", fake.memos == [{"line": 2, "text": "출처: 회사소개서_2025.pdf"}] and fake.mode == "body", str(fake.memos))

# 3) 표시 글자 자리에 표
fake = FakeHwp(doc)
live = live_hwp.Live(fake)
msg = live_hwp.insert_table_at(live, [["강사", "회차"], ["연서진", "1~4회"]], marker="[표: 강사 배정]", cite="이력서 2건")
check("표시 글자 지우고 표", fake.lines[2] == "" and fake.tables[0]["after_line"] == 2 and fake.tables[0]["cells"] == ["강사", "회차", "연서진", "1~4회"], f"{fake.lines} {fake.tables}")
check("칸 이동 3번(4칸)", [c for c in fake.calls if c == ("Run", "TableRightCell")].__len__() == 3)
check("표 다음 출처 줄", "(출처: 이력서 2건)" in fake.lines and fake.mode == "body", str(fake.lines))

# 4) 커서가 표 안이면 거절, 없는 표시 글자 거절
fake = FakeHwp(doc)
fake.mode = "table"
try:
    live_hwp.insert_table_at(live_hwp.Live(fake), [["a"]])
    check("표 안 커서 거절", False)
except live_hwp.LiveError:
    check("표 안 커서 거절", True)
try:
    live_hwp.insert_table_at(live_hwp.Live(FakeHwp(doc)), [["a"]], marker="[표: 없음]")
    check("없는 표시 글자 거절", False)
except live_hwp.LiveError:
    check("없는 표시 글자 거절", True)

# 5) 전체 바꾸기
fake = FakeHwp(doc)
live_hwp.Live(fake).replace_all("강사", "강사진")
check("전체 바꾸기", fake.lines[1] == "□ 강사진 프로필 및 인력 배정", str(fake.lines))

# 6) Mac에서는 붙지 않고 친절한 오류
try:
    live_hwp.Live()
    check("Mac에서 실시간 거절", False)
except live_hwp.LiveError as exc:
    check("Mac에서 실시간 거절", "Windows" in str(exc), str(exc))

print("\n결과:", "모두 통과(가짜 한글 기준)" if not FAILS else f"실패 {len(FAILS)}건 {FAILS}")
