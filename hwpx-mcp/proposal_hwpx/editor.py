"""기존 HWPX를 그 자리에서 읽고 고친다 — 문서를 다시 만들지 않으므로 한글에서 사람이 바꾼 서식·내용이 남는다.

- 문단 번호(n)는 read_document가 돌려준 번호다. 한 번의 edit 안에서는 모두 '읽었을 때' 번호를 쓴다.
- revision(파일 지문)이 읽었을 때와 다르면(한글에서 저장 등) 고치지 않고 거절한다.
- 고치기 전 상태 1개를 숨김 백업(.{이름}.이전.hwpx)으로 남긴다 → undo.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from hwpx import HwpxDocument

from .builder import BLANK_PREFIX, MISSING_PREFIX, SKIP_PREFIX, BlockError, insert_block_after


class EditError(ValueError):
    pass


TABLE_MARK_RE = re.compile(r"\[표(?::\s*[^\]]*)?\]")


def _caret_index(doc: HwpxDocument, paras: list) -> dict[str, Any] | None:
    """한글이 저장할 때 기록한 커서 위치(settings.xml)를 문단 번호로 바꾼다. 본문 문단이 아니면 None."""
    try:
        caret = doc.caret
    except Exception:
        return None
    if caret is None or str(caret.list_id_ref) != "0":
        return None
    # paraIDRef는 본문 문단의 '순번'이다(문단 고유 id가 아님). 순번이 범위 밖이면 id로 한 번 더 찾아 본다.
    ref = int(caret.para_id_ref)
    if 0 <= ref < len(paras):
        return {"n": ref, "pos": int(caret.pos), "text": paras[ref].text or ""}
    for i, p in enumerate(paras):
        if p.element.get("id") == str(ref):
            return {"n": i, "pos": int(caret.pos), "text": p.text or ""}
    return None


def _insert_table_after(anchor, rows: list[list[Any]], cite: str | None):
    if not rows or not all(isinstance(r, list) and r for r in rows) or len({len(r) for r in rows}) != 1:
        raise EditError("표 rows는 칸 수가 같은 행 목록이어야 합니다(첫 행은 머리글)")
    holder = anchor.insert_after("")
    tbl = holder.add_table(len(rows), len(rows[0]))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            tbl.cell(r, c).text = str(value)
    if cite:
        holder.insert_after(f"(출처: {cite})")
    return holder


def revision(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def backup_path(path: Path) -> Path:
    return path.with_name(f".{path.stem}.이전{path.suffix}")


def _memos_by_paragraph(doc: HwpxDocument, paras: list) -> dict[int, list[Any]]:
    # XML 요소 객체를 리스트로 붙잡아 둬야 같은 문단이 같은 객체로 비교된다(lxml 프록시는 놓으면 id가 재사용됨)
    elements = [p.element for p in paras]
    index = {el: i for i, el in enumerate(elements)}
    out: dict[int, list[Any]] = {}
    for memo in doc.notes.memos:
        try:
            n = index.get(memo.paragraph.element)
        except Exception:  # 메모 위치를 못 찾으면 건너뜀
            n = None
        if n is not None:
            out.setdefault(n, []).append(memo)
    return out


def read(path: Path) -> dict[str, Any]:
    doc = HwpxDocument.open(str(path))
    paras = list(doc.paragraphs)
    memos = _memos_by_paragraph(doc, paras)
    paragraphs, markers = [], {"missing": [], "skip": [], "blank": [], "table_here": []}
    texts = [p.text or "" for p in paras]
    for n, text in enumerate(texts):
        item: dict[str, Any] = {"n": n, "text": text}
        if n in memos:
            item["memo"] = [m.text for m in memos[n]]
        if paras[n].tables:
            item["has_table"] = True
        if text.strip() or "memo" in item or "has_table" in item:
            paragraphs.append(item)
        for m in TABLE_MARK_RE.finditer(text):
            markers["table_here"].append({"n": n, "marker": m.group(0)})
        t = text.strip()
        if t.startswith(MISSING_PREFIX):
            markers["missing"].append({"n": n, "text": t})
        elif t.startswith(SKIP_PREFIX):
            nxt = texts[n + 1].strip() if n + 1 < len(texts) else ""
            markers["skip"].append({"n": n, "text": t, "why": nxt.lstrip("↳ ") if nxt.startswith("↳") else ""})
        elif BLANK_PREFIX in t:
            markers["blank"].append({"n": n, "text": t})
    tables = []
    for ti, tbl in enumerate(doc.tables.all if not callable(doc.tables.all) else doc.tables.all()):
        rows = []
        for r in range(tbl.row_count):
            rows.append([tbl.cell(r, c).text for c in range(tbl.column_count)])
        tables.append({"table": ti, "rows": rows})
        for row in rows:
            for cell in row:
                if BLANK_PREFIX in (cell or ""):
                    markers["blank"].append({"table": ti, "text": cell.strip()})
    return {
        "revision": revision(path),
        "paragraphs": paragraphs,
        "tables": tables,
        "markers": markers,
        "memo_count": len(doc.notes.memos),
        "saved_cursor": _caret_index(doc, paras),
    }


def _apply_one(doc: HwpxDocument, paras: list, memos: dict[int, list[Any]], e: dict[str, Any]) -> str:
    op = e.get("op")
    n = e.get("n")
    if not isinstance(n, int) or not 0 <= n < len(paras):
        raise EditError(f"문단 번호 n={n!r}가 없습니다")
    p = paras[n]
    if op == "replace":
        old, new = e.get("old", ""), e.get("new", "")
        if not old:
            raise EditError(f"{n}번 문단: 바꿀 문구(old)가 비어 있습니다")
        text = p.text or ""
        if text.count(old) != 1:
            raise EditError(f"{n}번 문단에서 '{old}'를 {'찾지 못했습니다' if old not in text else '여러 번 찾았습니다 — 더 길게 지정해 주세요'}")
        start = text.index(old)
        p.replace_range(start, start + len(old), new)
        return f"{n}번 문단 '{old}' → '{new}'"
    if op == "delete":
        for m in memos.get(n, []):
            m.remove()
        p.remove()
        return f"{n}번 문단 삭제"
    if op == "set_cite":
        cite = str(e.get("cite", "")).strip()
        if not cite:
            raise EditError(f"{n}번 문단: 출처(cite)가 비어 있습니다")
        existing = memos.get(n, [])
        if existing:
            existing[0].set_text(f"출처: {cite}")
        else:
            doc.notes.add_memo(f"출처: {cite}", paragraph=p, author="Claude", match=(p.text or "")[:20] or None)
        return f"{n}번 문단 출처 → {cite}"
    if op == "insert_after":
        block = e.get("block") or {}
        try:
            insert_block_after(doc, p, block)
        except BlockError as exc:
            raise EditError(f"{n}번 뒤에 추가 실패: {exc}") from exc
        return f"{n}번 문단 뒤에 {block.get('kind')} 추가"
    if op == "insert_table":
        marker = e.get("_marker")
        _insert_table_after(p, e.get("rows") or [], e.get("cite"))
        if marker:  # 표시 글자는 지우고, 문단에 다른 글자가 없으면 문단도 지운다
            text = p.text or ""
            start = text.index(marker)
            p.replace_range(start, start + len(marker), "")
            if not (p.text or "").strip() and not p.tables and not memos.get(n):
                p.remove()
            return f"'{marker}' 자리에 표 추가"
        return f"{n}번 문단 뒤에 표 추가"
    raise EditError(f"op는 replace·delete·set_cite·insert_after·insert_table 중 하나여야 합니다 (받은 값: {op!r})")


def _resolve_positions(doc: HwpxDocument, paras: list, edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """insert_table의 at(문단 번호·표시 글자·저장된 커서)을 문단 번호 n으로 바꾼다."""
    out = []
    for e in edits:
        if e.get("op") != "insert_table":
            out.append(e)
            continue
        e = dict(e)
        at = e.pop("at", None) or {}
        if "n" in at:
            e["n"] = at["n"]
        elif "marker" in at:
            marker = str(at["marker"])
            hits = [i for i, p in enumerate(paras) if marker in (p.text or "")]
            if len(hits) != 1:
                raise EditError(f"표시 글자 '{marker}'를 {'찾지 못했습니다' if not hits else '여러 곳에서 찾았습니다'}")
            e["n"], e["_marker"] = hits[0], marker
        elif at.get("cursor"):
            caret = _caret_index(doc, paras)
            if caret is None:
                raise EditError("파일에 저장된 커서 위치가 없거나 본문이 아닙니다(표 안·메모 안 등). [표: …] 표시 글자를 써 주세요")
            e["n"] = caret["n"]
        else:
            raise EditError("insert_table에는 at이 필요합니다: {\"n\":번호} · {\"marker\":\"[표: …]\"} · {\"cursor\":true}")
        out.append(e)
    return out


def edit(path: Path, expected_revision: str, edits: list[dict[str, Any]]) -> dict[str, Any]:
    if not edits:
        raise EditError("edits가 비어 있습니다")
    current = revision(path)
    if current != expected_revision:
        raise EditError(
            "읽은 뒤에 파일이 바뀌었습니다(한글에서 저장했을 수 있음). 사람이 고친 내용을 지키기 위해 고치지 않았습니다. "
            "read_document로 다시 읽은 뒤 수정해 주세요"
        )
    doc = HwpxDocument.open(str(path))
    paras = list(doc.paragraphs)
    memos = _memos_by_paragraph(doc, paras)
    edits = _resolve_positions(doc, paras, edits)
    # 뒤쪽 문단부터 고쳐야 앞쪽 번호가 밀리지 않는다(같은 문단은 요청 순서대로)
    order = sorted(range(len(edits)), key=lambda i: (-int(edits[i].get("n", -1)) if isinstance(edits[i].get("n"), int) else 1, i))
    done = [_apply_one(doc, paras, memos, edits[i]) for i in order]

    # 원자적 저장: 임시 파일에 쓰고 → 지금 파일을 백업으로 → 임시 파일을 제자리에
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".hwpx")
    os.close(fd)
    try:
        doc.save(tmp)
        shutil.copy2(path, backup_path(path))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return {"revision": revision(path), "applied": [done[order.index(i)] for i in range(len(edits))]}


def undo(path: Path) -> dict[str, Any]:
    bak = backup_path(path)
    if not bak.exists():
        raise EditError("되돌릴 직전 상태가 없습니다")
    os.replace(bak, path)
    return {"revision": revision(path)}
