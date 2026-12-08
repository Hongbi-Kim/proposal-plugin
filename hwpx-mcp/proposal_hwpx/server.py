"""proposal-hwpx — Claude Desktop용 로컬 MCP 서버.

사람은 한글에서, Claude는 이 서버로 '같은 HWPX 파일'을 읽고 고친다.

보안 원칙
- PROPOSAL_HWPX_ROOT 폴더 하나만 읽고 쓴다. 파일 '이름'만 받고 경로는 받지 않는다.
- 새로 만들 때 기존 파일은 덮어쓰지 않는다. 수정은 같은 파일을 그 자리에서 고치고 직전 상태 1개만 백업한다.
- 네트워크 접속·외부 프로그램 실행 없음. 엔진은 python-hwpx 코어만 쓴다.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from . import editor, live_hwp
from .builder import BlockError, build_draft

mcp = FastMCP(
    "proposal-hwpx",
    instructions=(
        "제안서 HWPX를 만들고 읽고 고치는 도구. 고치기 전에는 반드시 read_document로 읽고, 받은 revision을 edit_document에 넘긴다. "
        "출처가 없는 수치는 쓰지 않고 [미확보]로, 아직 못 받은 자료 자리는 [건너뜀]+짧은 이유로 남긴다. "
        "한글에서 같은 파일을 열어 둔 채 고치면 한글에서 저장할 때 Claude의 수정이 사라지므로, 사용자에게 '한글에서 저장하고 닫은 뒤' 요청하도록 안내한다."
    ),
)

_NAME_RE = re.compile(r"^[^/\\:*?\"<>|\x00-\x1f]{1,120}\.hwpx$")


def _root() -> Path:
    raw = os.environ.get("PROPOSAL_HWPX_ROOT", "").strip()
    if not raw:
        raise RuntimeError("PROPOSAL_HWPX_ROOT(초안을 저장할 폴더)가 설정되지 않았습니다")
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise RuntimeError(f"저장 폴더가 없습니다: {root}")
    return root


def _safe_path(filename: str, *, must_exist: bool = False) -> Path:
    name = filename.strip()
    if not name.endswith(".hwpx"):
        name += ".hwpx"
    if name.startswith(".") or ".." in name or not _NAME_RE.match(name):
        raise ValueError("파일 이름만 넣어 주세요(폴더 경로·특수문자 불가). 예: 초안_v1.hwpx")
    root = _root()
    path = (root / name).resolve()
    if path.parent != root:
        raise ValueError("저장 폴더 밖에는 쓸 수 없습니다")
    if must_exist and not path.is_file():
        raise ValueError(f"파일이 없습니다: {name} (list_documents로 이름을 확인하세요)")
    return path


@mcp.tool()
def list_documents() -> dict[str, Any]:
    """저장 폴더에 있는 HWPX 문서 이름 목록."""
    root = _root()
    files = sorted(p.name for p in root.glob("*.hwpx") if not p.name.startswith("."))
    return {"folder": str(root), "files": files}


@mcp.tool()
def create_draft(
    title: str,
    blocks: list[dict[str, Any]],
    filename: str,
    cite_mode: Literal["memo", "inline", "footnote"] = "memo",
) -> dict[str, Any]:
    """제안서 초안을 HWPX(한글 문서)로 새로 만든다. 같은 이름의 파일이 있으면 만들지 않는다.

    blocks: 순서대로 쓰는 블록 목록.
      {"kind":"h1","text":"Ⅱ. 제안업체 일반"}                 장 제목
      {"kind":"h2","text":"□ 일반현황"}                         절 제목
      {"kind":"p","text":"ㅇ 임직원 42명(2025.11 기준)","cite":"회사소개서_2025.pdf"}  출처 있는 문장(cite 필수)
      {"kind":"missing","text":"[미확보] …","why":"원본 없음"}     근거가 없어 쓰지 않은 자리
      {"kind":"skip","text":"[건너뜀] …","why":"자료 미회신 …"}   아직 못 받은 자료 자리(짧은 이유 필수)
      {"kind":"blank","text":"【사람 작성】 …"}                  사람이 쓸 자리
      {"kind":"table","rows":[["머리글",…],[…]],"cite":"…"}     표
      {"kind":"note","text":"작성: AI · 근거: RFP p.128 · 배점: 사업수행 30점"}  안내 줄(작은 회색 글씨, 앞에 ※)
    목차 파일은 h1·h2·note만으로 만들고, 같은 파일에 Lv1·본문을 edit_document로 채워 간다(공고 하나에 파일 하나).
    cite_mode: 출처 표시 — memo(한글 메모, 기본) · inline(문단 끝 괄호) · footnote(각주)
    """
    path = _safe_path(filename)
    try:
        result = build_draft(title=title, blocks=blocks, out_path=path, cite_mode=cite_mode)
    except (BlockError, FileExistsError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "file": path.name, "revision": editor.revision(path), "cite_mode": cite_mode, "counts": result["counts"]}


@mcp.tool()
def read_document(filename: str) -> dict[str, Any]:
    """HWPX 문서를 읽는다. 번호(n)가 붙은 문단, 문단에 달린 메모(출처), 표, [미확보]·[건너뜀]·【사람 작성】 자리,
    그리고 revision(파일 지문)을 돌려준다. 수정하려면 이 revision과 문단 번호를 edit_document에 넘긴다.
    한글에서 사람이 고친 내용도 그대로 읽힌다."""
    path = _safe_path(filename, must_exist=True)
    return {"ok": True, "file": path.name, **editor.read(path)}


@mcp.tool()
def edit_document(filename: str, revision: str, edits: list[dict[str, Any]]) -> dict[str, Any]:
    """같은 HWPX 파일을 그 자리에서 고친다(새 파일을 만들지 않음). 고치기 직전 상태 1개는 undo_last_edit로 되돌릴 수 있다.
    revision: read_document가 준 값. 그 뒤 한글에서 저장돼 파일이 바뀌었으면 고치지 않고 거절한다.
    edits: 한 번에 여러 개 가능. n은 모두 '읽었을 때'의 문단 번호.
      {"op":"replace","n":6,"old":"42명","new":"45명"}                 문단 안의 문구 바꾸기(서식 유지, old는 그 문단에 한 번만 있어야 함)
      {"op":"insert_after","n":6,"block":{"kind":"p","text":"ㅇ …","cite":"…"}}  문단 뒤에 블록 추가(h1·h2·p·missing·skip·blank, 출처는 메모)
      {"op":"delete","n":8}                                           문단 삭제(달린 메모도 삭제)
      {"op":"set_cite","n":6,"cite":"회사소개서_2026.pdf"}               문단의 출처 메모 바꾸기/달기
      {"op":"insert_table","at":{...},"rows":[["머리글",…],[…]],"cite":"…"}  표 넣기. at은 셋 중 하나:
          {"marker":"[표: 강사 배정]"}  사람이 한글에서 적어 둔 표시 글자 자리(표시 글자는 지움) — 가장 확실
          {"cursor":true}              한글에서 저장할 때의 커서 위치(read_document의 saved_cursor) 바로 뒤
          {"n":20}                     문단 번호 뒤
    사람이 '커서 자리에', '여기에'라고 하면 cursor를, '[표…]라고 적어 뒀다'고 하면 marker를 쓴다.
    Windows에서 한글이 열려 있으면 live_* 도구가 더 편하다(저장·닫기 불필요).
    """
    path = _safe_path(filename, must_exist=True)
    try:
        result = editor.edit(path, revision, edits)
    except editor.EditError as exc:
        return {"ok": False, "error": str(exc)}
    out = {"ok": True, "file": path.name, **result}
    if _touches_numbers(edits):
        out["numbers_touched"] = True
        out["next"] = "숫자가 든 문장을 고쳤습니다. check_numbers를 다시 돌려 차단 0건인지 확인하세요"
    return out


def _touches_numbers(edits: list[dict[str, Any]]) -> bool:
    for e in edits:
        texts = [str(e.get("old", "")), str(e.get("new", ""))]
        block = e.get("block") or {}
        texts.append(str(block.get("text", "")))
        for row in e.get("rows") or []:
            texts += [str(c) for c in row]
        if e.get("op") == "set_cite" or any(re.search(r"\d", t) for t in texts):
            return True
    return False


@mcp.tool()
def undo_last_edit(filename: str) -> dict[str, Any]:
    """직전의 edit_document 한 번을 되돌린다(백업은 1개뿐이라 두 번 되돌릴 수는 없다)."""
    path = _safe_path(filename, must_exist=True)
    try:
        result = editor.undo(path)
    except editor.EditError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "file": path.name, **result}


@mcp.tool()
def save_version(filename: str, new_filename: str) -> dict[str, Any]:
    """지금 문서를 새 이름으로 한 부 저장한다(예: 초안_v1.hwpx → 초안_v2.hwpx). 대표 보고·자료 반영처럼 단계가 바뀔 때만 쓴다.
    이후 수정은 새 파일에 한다. 같은 이름이 있으면 만들지 않는다."""
    src = _safe_path(filename, must_exist=True)
    dst = _safe_path(new_filename)
    if dst.exists():
        return {"ok": False, "error": f"이미 있는 파일입니다: {dst.name}"}
    shutil.copy2(src, dst)
    return {"ok": True, "file": dst.name, "from": src.name, "revision": editor.revision(dst)}


def _source_root() -> Path | None:
    raw = os.environ.get("PROPOSAL_SOURCE_ROOT", "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser().resolve()
    return root if root.is_dir() else None


@mcp.tool()
def check_numbers(
    filename: str,
    sheet_rows: dict[str, list[list[Any]]] | None = None,
    source_map: dict[str, str] | None = None,
    paragraphs: list[int] | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """초안 속 숫자를 출처 원본과 '규칙으로' 대조한다(LLM 판단 없음). 업로드를 묻기 전에 반드시 돌리고, blocked가 0이어야 업로드를 묻는다.

    각 문단의 출처 메모(출처: {자료명} — {위치})로 원본을 찾아, 숫자마다 판정한다.
      일치 · 위치 밖 일치(경고: 메모의 위치를 고칠 것) · 항목 확인(경고: 값은 원본에 있지만 다른 항목의 숫자일 수 있음)
      · 단위·세금 차이(차단) · 원본에 없음(차단) · 규칙 위반(차단: 만료 인증을 유효로 씀 · 이력서 기간보다 긴 경력 · '최근 N년' 밖 실적 · 계산 결과 불일치)
      · 판정 불가(사람 확인)
    메모에 '계산: 595/620'이 있으면 코드가 다시 계산해 문장 숫자와 비교하고, 식의 숫자도 원본과 대조한다.
    파일 원본은 원본 폴더(PROPOSAL_SOURCE_ROOT, 드라이브 PC 동기화 폴더)에서 코드가 직접 읽는다. T1·투자계약 원본은 열지 않는다.
    sheet_rows: 구글 시트 출처. {"회사 현황": [[…행…], …], "실적 Master": [[…], …]} — 시트 도구로 읽은 값을 '가공 없이 그대로'(머리글 행 포함) 넘긴다.
    source_map: 자료명 → 원본 폴더 기준 상대 경로(자료 목록의 location이 폴더 경로일 때). 없으면 파일 이름으로 찾는다.
    paragraphs: 이 문단 번호만 다시 검사(고친 뒤 다시 볼 때). 없으면 전체.
    as_of: 기준일 YYYY-MM-DD — 보통 입찰 마감일(공고문). 만료·경력·'최근 N년' 판단에 씀. 없으면 오늘.
    돌려주는 items에는 '일치'가 아닌 것만 있다. 문장을 고칠 때는 n(문단 번호)과 edit_document를 쓴다.
    """
    from . import numbers

    path = _safe_path(filename, must_exist=True)
    try:
        result = numbers.check(path, _source_root(), sheet_rows=sheet_rows, source_map=source_map, only=paragraphs, as_of=as_of)
    except Exception as exc:  # 문서를 못 읽는 등
        return {"ok": False, "error": f"숫자 대조 실패: {str(exc)[:200]}"}
    if not result["source_folder_set"]:
        result["note"] = "원본 폴더가 설정되지 않아 파일 출처는 '판정 불가'입니다. 설치 도구를 --sources \"<드라이브 root 동기화 폴더>\"로 다시 실행하세요"
    return {"ok": True, "file": path.name, **result}


_EXPORT_LIMIT = 5 * 1024 * 1024


@mcp.tool()
def export_file(filename: str) -> dict[str, Any]:
    """구글 드라이브 업로드용으로 문서를 base64로 넘긴다. 받은 값을 Google Drive 커넥터의 create_file에
    base64Content로, contentMimeType은 돌려준 mime_type으로, disableConversionToGoogleType=true로 넘겨 업로드한다.
    저장 폴더가 이미 구글 드라이브 동기화 폴더(in_google_drive=true)라면 업로드할 필요 없이 드라이브에서 찾으면 된다."""
    import base64

    path = _safe_path(filename, must_exist=True)
    size = path.stat().st_size
    if size > _EXPORT_LIMIT:
        return {"ok": False, "error": f"파일이 너무 큽니다({size // 1024}KB). 드라이브 동기화 폴더에 저장하는 방식을 쓰세요"}
    folder = str(path.parent)
    in_drive = any(k in folder for k in ("Google Drive", "GoogleDrive", "CloudStorage/GoogleDrive", "내 드라이브", "My Drive"))
    return {
        "ok": True,
        "file": path.name,
        "mime_type": "application/haansofthwpx",
        "size_bytes": size,
        "in_google_drive": in_drive,
        "base64": base64.b64encode(path.read_bytes()).decode("ascii"),
    }


# ── B. 실시간 방식(Windows 한글 전용) ─────────────────────────────
def _live_call(fn, *args, **kwargs) -> dict[str, Any]:
    try:
        return {"ok": True, **fn(live_hwp.Live(), *args, **kwargs)}
    except (live_hwp.LiveError, BlockError) as exc:
        return {"ok": False, "error": str(exc)}


def _register_live_tools() -> None:
    @mcp.tool()
    def live_status() -> dict[str, Any]:
        """[Windows 한글] 지금 열린 한글 문서에서 커서가 어디(어느 문단)에 있는지 알려 준다."""
        return _live_call(live_hwp.status)

    @mcp.tool()
    def live_read() -> dict[str, Any]:
        """[Windows 한글] 지금 열린 한글 문서의 본문과 커서 위치를 읽는다(저장 불필요). 메모 내용은 안 보인다."""
        return _live_call(live_hwp.read)

    @mcp.tool()
    def live_write(blocks: list[dict[str, Any]]) -> dict[str, Any]:
        """[Windows 한글] 지금 커서 자리 뒤에 블록들을 새 문단으로 바로 쓴다. 출처(cite)는 한글 메모로 단다.
        블록 형식은 create_draft와 같다(h1·h2·p·missing·skip·blank·table). 사람은 화면에서 바로 보고 Ctrl+Z로 되돌린다."""
        return _live_call(lambda live: {"applied": live_hwp.write_blocks(live, blocks)})

    @mcp.tool()
    def live_insert_table(rows: list[list[str]], marker: str | None = None, cite: str | None = None) -> dict[str, Any]:
        """[Windows 한글] 지금 커서 자리(또는 marker로 준 '[표: …]' 표시 글자 자리)에 표를 넣고 칸을 채운다. 첫 행은 머리글."""
        return _live_call(lambda live: {"applied": live_hwp.insert_table_at(live, rows, marker=marker, cite=cite)})

    @mcp.tool()
    def live_replace(old: str, new: str) -> dict[str, Any]:
        """[Windows 한글] 열린 문서 전체에서 old를 new로 모두 바꾼다(서식 유지)."""
        return _live_call(lambda live: (live.replace_all(old, new), {"applied": f"'{old}' → '{new}'"})[1])

    @mcp.tool()
    def live_undo() -> dict[str, Any]:
        """[Windows 한글] 한글의 되돌리기(Ctrl+Z)를 한 번 실행한다."""
        return _live_call(lambda live: (live.run("Undo"), {"applied": "되돌리기 1회"})[1])


if live_hwp.available() or os.environ.get("PROPOSAL_HWPX_LIVE") == "1":
    _register_live_tools()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
