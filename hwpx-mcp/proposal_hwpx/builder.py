"""제안서 초안 HWPX 빌더 — python-hwpx(엔진 코어)만 사용한다.

블록 규칙(doc/10 §2-2):
  h1      장 제목 (Ⅱ. 제안업체 일반)
  h2      절 제목 (□ 일반현황)
  p       출처 있는 문장 (ㅇ …) — cite 필수
  missing [미확보] 근거가 없어 쓰지 않은 자리 — why 필수
  skip    [건너뜀] 요청했지만 아직 못 받은 자료 자리 — why 필수
  blank   【사람 작성】 사람이 쓸 자리
  table   표 — rows(첫 행은 머리글), cite 선택
  note    안내 줄(작은 회색 글씨) — 목차의 '작성 주체·RFP 근거·배점', Lv1의 【방향】 등. 제출본에서는 지울 줄

출처 표시 방식(cite_mode): memo(한글 메모, 기본) · inline(문단 끝 괄호) · footnote(각주)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from hwpx import HwpxDocument

CiteMode = Literal["inline", "footnote", "memo"]
KINDS = ("h1", "h2", "p", "missing", "skip", "blank", "table", "note")
NOTE_PREFIXES = ("※", "【")


def note_text(text: str) -> str:
    return text if text.startswith(NOTE_PREFIXES) else f"※ {text}"

MISSING_PREFIX = "[미확보]"
SKIP_PREFIX = "[건너뜀]"
BLANK_PREFIX = "【사람 작성】"


class BlockError(ValueError):
    pass


def validate_blocks(blocks: list[dict[str, Any]]) -> None:
    if not blocks:
        raise BlockError("blocks가 비어 있습니다")
    for i, b in enumerate(blocks):
        kind = b.get("kind")
        if kind not in KINDS:
            raise BlockError(f"{i}번 블록: kind는 {KINDS} 중 하나여야 합니다 (받은 값: {kind!r})")
        if kind == "table":
            rows = b.get("rows")
            if not rows or not all(isinstance(r, list) and r for r in rows):
                raise BlockError(f"{i}번 표: rows는 비어 있지 않은 행 목록이어야 합니다")
            if len({len(r) for r in rows}) != 1:
                raise BlockError(f"{i}번 표: 모든 행의 칸 수가 같아야 합니다")
            continue
        if not str(b.get("text", "")).strip():
            raise BlockError(f"{i}번 블록({kind}): text가 비어 있습니다")
        if kind == "p" and not str(b.get("cite", "")).strip():
            raise BlockError(f"{i}번 문장에 출처(cite)가 없습니다. 출처가 없으면 missing 블록으로 쓰세요")
        if kind in ("missing", "skip") and not str(b.get("why", "")).strip():
            raise BlockError(f"{i}번 {kind} 블록에 이유(why)가 없습니다")


@dataclass
class _Styles:
    title: str
    h1: str
    h2: str
    body: str
    cite: str
    missing: str
    skip: str
    note: str
    blank: str
    p_title: str
    p_h1: str
    p_h2: str
    p_body: str
    p_note: str


def _ensure_styles(doc: HwpxDocument) -> _Styles:
    s = doc.styles
    font = "함초롬바탕"
    return _Styles(
        title=s.ensure_run(bold=True, size=20, font=font),
        h1=s.ensure_run(bold=True, size=15, font=font),
        h2=s.ensure_run(bold=True, size=13, font=font),
        body=s.ensure_run(size=12, font=font),
        cite=s.ensure_run(size=9, color="#2E7D32", font=font),
        missing=s.ensure_run(size=12, bold=True, color="#B45309", highlight="#FEF3C7", font=font),
        skip=s.ensure_run(size=12, bold=True, color="#0369A1", highlight="#E0F2FE", font=font),
        note=s.ensure_run(size=10, italic=True, color="#57534E", font=font),
        blank=s.ensure_run(size=12, bold=True, color="#78716C", font=font),
        p_title=s.ensure_paragraph_format(alignment="CENTER", line_spacing=160),
        p_h1=s.ensure_paragraph_format(alignment="JUSTIFY", line_spacing=160),
        p_h2=s.ensure_paragraph_format(alignment="JUSTIFY", line_spacing=160, margins={"left": 600}),
        p_body=s.ensure_paragraph_format(alignment="JUSTIFY", line_spacing=160, margins={"left": 1800}),
        p_note=s.ensure_paragraph_format(alignment="LEFT", line_spacing=130, margins={"left": 2800}),
    )


def _para(doc: HwpxDocument, text: str, char: str, para: str):
    return doc.add_paragraph(text, char_pr_id_ref=char, para_pr_id_ref=para)


def _add_run(paragraph, text: str, char: str) -> None:
    paragraph.add_run(text, char_pr_id_ref=char)


def _styled_after(anchor, text: str, char: str, para: str):
    """anchor 문단 바로 뒤에 새 문단을 넣고 서식을 입힌다."""
    new = anchor.insert_after("")
    new.para_pr_id_ref = para
    new.add_run(text, char_pr_id_ref=char)
    return new


def insert_block_after(doc: HwpxDocument, anchor, block: dict[str, Any], *, author: str = "Claude") -> list:
    """기존 문서의 anchor 문단 뒤에 블록 하나(h1·h2·p·missing·skip·blank)를 끼워 넣는다. 출처는 메모로 단다.
    표(table)는 아직 지원하지 않는다. 새로 생긴 문단 목록을 돌려준다."""
    kind = block.get("kind")
    if kind == "table":
        raise BlockError("표 추가는 아직 지원하지 않습니다. 한글에서 직접 넣어 주세요")
    validate_blocks([block])
    st = _ensure_styles(doc)
    text = block["text"]
    if kind == "h1":
        return [_styled_after(anchor, text, st.h1, st.p_h1)]
    if kind == "h2":
        return [_styled_after(anchor, text if text.startswith("□") else f"□ {text}", st.h2, st.p_h2)]
    if kind == "p":
        text = text if text.startswith(("ㅇ", "-", "·")) else f"ㅇ {text}"
        para = _styled_after(anchor, text, st.body, st.p_body)
        doc.notes.add_memo(f"출처: {block['cite']}", paragraph=para, author=author, match=text[:20] or None)
        return [para]
    if kind in ("missing", "skip"):
        prefix = MISSING_PREFIX if kind == "missing" else SKIP_PREFIX
        text = text if text.startswith(prefix) else f"{prefix} {text}"
        first = _styled_after(anchor, text, st.missing if kind == "missing" else st.skip, st.p_body)
        second = _styled_after(first, f"↳ {block['why']}", st.note, st.p_note)
        return [first, second]
    if kind == "note":
        return [_styled_after(anchor, note_text(text), st.note, st.p_note)]
    # blank: 문서 중간에는 표 대신 강조 문단으로 넣는다
    text = text if text.startswith(BLANK_PREFIX) else f"{BLANK_PREFIX} {text}"
    return [_styled_after(anchor, text, st.blank, st.p_body)]


def build_draft(
    *,
    title: str,
    blocks: list[dict[str, Any]],
    out_path: Path,
    cite_mode: CiteMode = "memo",
    author: str = "Claude",
) -> dict[str, Any]:
    """블록 목록으로 새 HWPX를 만든다. out_path가 이미 있으면 덮어쓰지 않고 오류를 낸다."""
    validate_blocks(blocks)
    if out_path.exists():
        raise FileExistsError(f"이미 있는 파일입니다: {out_path.name}")

    doc = HwpxDocument.new()
    doc.page.setup(paper_size="A4", margins_mm={"left": 20, "right": 20, "top": 15, "bottom": 15})
    doc.page.set_page_number(prefix="- ", suffix=" -")
    st = _ensure_styles(doc)

    # 새 문서의 빈 첫 문단을 제목으로 쓴다
    first = doc.paragraphs[0]
    first.para_pr_id_ref = st.p_title
    _add_run(first, title, st.title)
    _para(doc, "", st.body, st.p_body)

    counts = {k: 0 for k in KINDS}
    for b in blocks:
        kind = b["kind"]
        counts[kind] += 1
        if kind == "h1":
            _para(doc, "", st.body, st.p_body)
            _para(doc, b["text"], st.h1, st.p_h1)
        elif kind == "h2":
            text = b["text"] if b["text"].startswith("□") else f"□ {b['text']}"
            _para(doc, text, st.h2, st.p_h2)
        elif kind == "p":
            text = b["text"] if b["text"].startswith(("ㅇ", "-", "·")) else f"ㅇ {b['text']}"
            para = _para(doc, text, st.body, st.p_body)
            cite = b["cite"]
            if cite_mode == "inline":
                _add_run(para, f"  (출처: {cite})", st.cite)
            elif cite_mode == "footnote":
                doc.notes.add_footnote(f"출처: {cite}", paragraph=para)
            else:
                doc.notes.add_memo(f"출처: {cite}", paragraph=para, author=author, match=text[:20] or None)
        elif kind in ("missing", "skip"):
            prefix = MISSING_PREFIX if kind == "missing" else SKIP_PREFIX
            text = b["text"] if b["text"].startswith(prefix) else f"{prefix} {b['text']}"
            _para(doc, text, st.missing if kind == "missing" else st.skip, st.p_body)
            _para(doc, f"↳ {b['why']}", st.note, st.p_note)
        elif kind == "note":
            _para(doc, note_text(b["text"]), st.note, st.p_note)
        elif kind == "blank":
            text = b["text"] if b["text"].startswith(BLANK_PREFIX) else f"{BLANK_PREFIX} {b['text']}"
            tbl = doc.add_table(1, 1)
            tbl.cell(0, 0).text = text
            _para(doc, "", st.body, st.p_body)
        elif kind == "table":
            rows = b["rows"]
            tbl = doc.add_table(len(rows), len(rows[0]))
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    tbl.cell(r, c).text = str(value)
            if b.get("cite"):
                _para(doc, f"(출처: {b['cite']})", st.cite, st.p_note)
            _para(doc, "", st.body, st.p_body)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return {"path": str(out_path), "cite_mode": cite_mode, "counts": counts}
