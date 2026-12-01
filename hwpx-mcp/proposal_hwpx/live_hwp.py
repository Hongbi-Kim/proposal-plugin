"""B. 실시간 방식(Windows 전용) — 열려 있는 한글 창을 한글 공식 자동화(HWP Automation, COM)로 조작한다.

- 사람이 보고 있는 문서의 '지금 커서 위치'에 바로 쓰고 표를 넣는다. 저장·닫기 불필요, 사람은 Ctrl+Z로 되돌린다.
- 파일을 열거나 저장하지 않는다(저장은 사람이 한다). 그래서 한글의 '파일 접근 보안 승인' 창이 뜰 일이 거의 없다.
- 이 모듈은 Mac에서 실제 한글로 시험하지 못했다. 액션 이름·파라미터는 한컴 'HwpAutomation' 문서 기준이며,
  표시된 [확인 필요] 부분은 Windows PC에서 확인해야 한다.
"""

from __future__ import annotations

import sys
from typing import Any

from .builder import BLANK_PREFIX, MISSING_PREFIX, SKIP_PREFIX, BlockError, validate_blocks


class LiveError(RuntimeError):
    pass


def available() -> bool:
    return sys.platform == "win32"


def _attach() -> Any:
    """사람이 이미 열어 둔 한글에 붙는다. 새 한글을 띄우지 않는다."""
    if not available():
        raise LiveError("실시간 편집은 Windows용 한글에서만 됩니다. Mac에서는 파일 방식(read_document·edit_document)을 쓰세요")
    import pythoncom  # pywin32
    import win32com.client

    pythoncom.CoInitialize()
    # 실행 중인 한글은 ROT(Running Object Table)에 '!HwpObject.…' 이름으로 등록된다 [확인 필요: 한글 버전별 이름]
    rot = pythoncom.GetRunningObjectTable()
    ctx = pythoncom.CreateBindCtx(0)
    for moniker in rot:
        try:
            name = moniker.GetDisplayName(ctx, None)
        except Exception:
            continue
        if "HwpObject" in name:
            obj = rot.GetObject(moniker)
            return win32com.client.Dispatch(obj.QueryInterface(pythoncom.IID_IDispatch))
    try:
        return win32com.client.GetActiveObject("HWPFrame.HwpObject")
    except Exception as exc:
        raise LiveError("열려 있는 한글 창을 찾지 못했습니다. 한글에서 문서를 먼저 열어 주세요") from exc


class Live:
    """한글 자동화 호출을 한곳에 모은다(테스트에서는 가짜 객체를 넣는다)."""

    def __init__(self, hwp: Any | None = None) -> None:
        self.hwp = hwp if hwp is not None else _attach()

    # ── 기본 동작 ─────────────────────────────────────────────
    def run(self, action: str) -> None:
        self.hwp.HAction.Run(action)

    def insert_text(self, text: str) -> None:
        pset = self.hwp.HParameterSet.HInsertText
        self.hwp.HAction.GetDefault("InsertText", pset.HSet)
        pset.Text = text
        self.hwp.HAction.Execute("InsertText", pset.HSet)

    def new_paragraph(self) -> None:
        self.run("BreakPara")

    def cursor(self) -> dict[str, int]:
        lst, para, pos = self.hwp.GetPos()
        return {"list": int(lst), "para": int(para), "pos": int(pos)}

    def _selected_text(self) -> str:
        return str(self.hwp.GetTextFile("TEXT", "saveblock") or "")

    def current_paragraph_text(self) -> str:
        here = self.hwp.GetPos()
        try:
            self.run("MoveParaBegin")
            self.run("MoveSelParaEnd")
            return self._selected_text().strip()
        finally:
            self.run("Cancel")
            self.hwp.SetPos(*here)

    def document_text(self) -> str:
        return str(self.hwp.GetTextFile("TEXT", "") or "")

    def find(self, text: str) -> bool:
        """문서 처음부터 text를 찾아 선택한다."""
        self.hwp.MovePos(2)  # 2 = 문서 처음 (moveTopOfFile)
        pset = self.hwp.HParameterSet.HFindReplace
        self.hwp.HAction.GetDefault("RepeatFind", pset.HSet)
        pset.FindString = text
        pset.IgnoreMessage = 1
        pset.Direction = 0  # 앞으로
        return bool(self.hwp.HAction.Execute("RepeatFind", pset.HSet))

    def replace_all(self, old: str, new: str) -> None:
        pset = self.hwp.HParameterSet.HFindReplace
        self.hwp.HAction.GetDefault("AllReplace", pset.HSet)
        pset.FindString = old
        pset.ReplaceString = new
        pset.IgnoreMessage = 1
        pset.Direction = self.hwp.FindDir("AllDoc")
        self.hwp.HAction.Execute("AllReplace", pset.HSet)

    def insert_memo(self, text: str) -> None:
        """커서 자리에 메모를 단다. [확인 필요: 'InsertFieldMemo' 뒤 커서가 메모 본문으로 들어가는지]"""
        self.run("InsertFieldMemo")
        self.insert_text(text)
        self.run("CloseEx")  # 메모 본문에서 빠져나옴 [확인 필요]

    def insert_table(self, rows: list[list[Any]]) -> None:
        r, c = len(rows), len(rows[0])
        pset = self.hwp.HParameterSet.HTableCreation
        self.hwp.HAction.GetDefault("TableCreate", pset.HSet)
        pset.Rows = r
        pset.Cols = c
        pset.WidthType = 2  # 2 = 단에 맞춤
        pset.HeightType = 0  # 0 = 자동
        self.hwp.HAction.Execute("TableCreate", pset.HSet)
        # 만든 직후 커서는 첫 칸. 왼쪽→오른쪽, 위→아래로 채운다
        cells = [str(v) for row in rows for v in row]
        for i, value in enumerate(cells):
            if value:
                self.insert_text(value)
            if i < len(cells) - 1:
                self.run("TableRightCell")
        self.run("CloseEx")  # 표 밖(표가 있는 문단)으로 나옴 [확인 필요]
        self.run("MoveLineEnd")


# ── 도구가 부르는 동작 ───────────────────────────────────────────
def status(live: Live) -> dict[str, Any]:
    pos = live.cursor()
    return {"cursor": pos, "cursor_paragraph": live.current_paragraph_text(), "in_body": pos["list"] == 0}


def read(live: Live) -> dict[str, Any]:
    text = live.document_text()
    lines = [ln for ln in text.replace("\r\n", "\n").split("\n")]
    return {
        "paragraphs": [{"n": i, "text": t} for i, t in enumerate(lines) if t.strip()],
        "markers": {
            "missing": [t.strip() for t in lines if t.strip().startswith(MISSING_PREFIX)],
            "skip": [t.strip() for t in lines if t.strip().startswith(SKIP_PREFIX)],
            "blank": [t.strip() for t in lines if BLANK_PREFIX in t],
        },
        **status(live),
        "note": "메모(출처) 내용은 실시간 읽기에서 보이지 않습니다. 메모까지 보려면 저장 후 read_document를 쓰세요",
    }


def write_blocks(live: Live, blocks: list[dict[str, Any]], *, where: str = "cursor") -> list[str]:
    """블록들을 커서 자리(또는 표시 글자 자리)에 쓴다. 각 블록은 새 문단으로 들어간다. 출처는 메모로 단다."""
    validate_blocks(blocks)
    done = []
    for b in blocks:
        kind = b["kind"]
        if kind == "table":
            live.new_paragraph()
            live.insert_table(b["rows"])
            if b.get("cite"):
                live.new_paragraph()
                live.insert_text(f"(출처: {b['cite']})")
            done.append(f"표 {len(b['rows'])}×{len(b['rows'][0])}")
            continue
        text = b["text"]
        if kind == "h2" and not text.startswith("□"):
            text = f"□ {text}"
        elif kind == "p" and not text.startswith(("ㅇ", "-", "·")):
            text = f"ㅇ {text}"
        elif kind == "missing" and not text.startswith(MISSING_PREFIX):
            text = f"{MISSING_PREFIX} {text}"
        elif kind == "skip" and not text.startswith(SKIP_PREFIX):
            text = f"{SKIP_PREFIX} {text}"
        elif kind == "blank" and not text.startswith(BLANK_PREFIX):
            text = f"{BLANK_PREFIX} {text}"
        live.new_paragraph()
        live.insert_text(text)
        if kind == "p":
            live.insert_memo(f"출처: {b['cite']}")
        if kind in ("missing", "skip"):
            live.new_paragraph()
            live.insert_text(f"↳ {b['why']}")
        done.append(f"{kind}: {text[:30]}")
    return done


def insert_table_at(live: Live, rows: list[list[Any]], *, marker: str | None = None, cite: str | None = None) -> str:
    if not rows or len({len(r) for r in rows}) != 1:
        raise BlockError("표 rows는 칸 수가 같은 행 목록이어야 합니다")
    if marker:
        if not live.find(marker):
            raise LiveError(f"표시 글자 '{marker}'를 찾지 못했습니다")
        live.run("Delete")  # 찾은(선택된) 표시 글자를 지운다
    elif live.cursor()["list"] != 0:
        raise LiveError("커서가 표·메모 안에 있습니다. 본문에 커서를 두고 다시 요청해 주세요")
    live.insert_table(rows)
    if cite:
        live.new_paragraph()
        live.insert_text(f"(출처: {cite})")
    return f"{'표시 글자 자리' if marker else '커서 자리'}에 표 {len(rows)}×{len(rows[0])} 추가"
