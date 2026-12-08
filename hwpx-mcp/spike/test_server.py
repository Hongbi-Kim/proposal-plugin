"""MCP stdio로 서버를 띄워 Claude Desktop과 같은 방식으로 도구를 불러 본다.

흐름: 만들기 → 읽기 → 고치기(같은 파일) → '한글에서 저장'(파일 변경) 흉내 → 옛 revision으로 고치기 거절 → 다시 읽고 고치기
     → 되돌리기 → 버전 저장 → 경로 탈출 거부
"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
VENV_PY = ROOT / (".venv/Scripts/python.exe" if sys.platform == "win32" else ".venv/bin/python")
sys.path.insert(0, str(ROOT))
from spike.make_sample import BLOCKS  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


async def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="proposal-hwpx-"))
    params = StdioServerParameters(
        # 로컬은 hwpx-mcp/.venv, CI처럼 가상환경이 없으면 지금 실행 중인 파이썬으로 서버를 띄운다
        command=str(VENV_PY if VENV_PY.exists() else Path(sys.executable)),
        args=["-m", "proposal_hwpx.server"],
        env={"PROPOSAL_HWPX_ROOT": str(work)},
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        names = [t.name for t in (await s.list_tools()).tools]
        print("tools:", names)

        async def call(name, **kw):
            res = await s.call_tool(name, kw)
            text = res.content[0].text if res.content else ""
            try:
                return res.isError, json.loads(text)
            except json.JSONDecodeError:
                return res.isError, {"raw": text}

        _, c = await call("create_draft", title="A-01 초안", blocks=BLOCKS, filename="초안_v1.hwpx")
        check("create (memo 기본)", c.get("ok") and c.get("cite_mode") == "memo", str(c))

        _, d = await call("read_document", filename="초안_v1.hwpx")
        rev = d["revision"]
        by_text = {p["text"]: p for p in d["paragraphs"]}
        staff = by_text["ㅇ 임직원 42명(2025.11 기준)"]
        check("read: 문단에 출처 메모", staff.get("memo") == ["출처: 회사소개서_2025.pdf"], str(staff))
        check("read: 표시 자리", len(d["markers"]["missing"]) == 1 and len(d["markers"]["skip"]) == 2, str(d["markers"]))
        n = staff["n"]
        skip_n = d["markers"]["skip"][0]["n"]

        _, e = await call("edit_document", filename="초안_v1.hwpx", revision=rev, edits=[
            {"op": "replace", "n": n, "old": "42명", "new": "45명"},
            {"op": "set_cite", "n": n, "cite": "4대보험_가입자명부_2025-12.pdf"},
            {"op": "insert_after", "n": n, "block": {"kind": "p", "text": "ㅇ 정규직 38명·인턴 2명·파트 2명(2025.12 기준)", "cite": "인력현황_2025-12.xlsx"}},
            {"op": "delete", "n": skip_n + 1},
            {"op": "replace", "n": skip_n, "old": "[건너뜀] 신용평가등급", "new": "ㅇ 신용평가등급 BB+(2026.10 발급)"},
        ])
        check("edit 5건 적용", e.get("ok") and len(e.get("applied", [])) == 5, str(e))
        check("숫자를 고치면 check_numbers 다시 돌리라고 알림", e.get("numbers_touched") is True, str(e))
        files = sorted(p.name for p in work.iterdir())
        check("파일이 늘지 않음(백업 1개만 숨김)", files == [".초안_v1.이전.hwpx", "초안_v1.hwpx"], str(files))

        _, d2 = await call("read_document", filename="초안_v1.hwpx")
        texts = [p["text"] for p in d2["paragraphs"]]
        p45 = next(p for p in d2["paragraphs"] if p["text"].startswith("ㅇ 임직원"))
        check("replace 반영", p45["text"] == "ㅇ 임직원 45명(2025.11 기준)", p45["text"])
        check("set_cite 반영", p45.get("memo") == ["출처: 4대보험_가입자명부_2025-12.pdf"], str(p45))
        new_p = next((p for p in d2["paragraphs"] if p["text"].startswith("ㅇ 정규직")), {})
        check("insert_after 위치·메모", texts.index(new_p.get("text", "")) == texts.index(p45["text"]) + 1 and new_p.get("memo") == ["출처: 인력현황_2025-12.xlsx"], str(new_p))
        check("[건너뜀] 채움 + 이유 줄 삭제", "ㅇ 신용평가등급 BB+(2026.10 발급)" in texts and not any("신용평가등급 확인서를 아직" in t for t in texts) and len(d2["markers"]["skip"]) == 1, str(d2["markers"]["skip"]))
        check("메모 수 유지(6→7)", d2["memo_count"] == 7, str(d2["memo_count"]))

        # 한글에서 저장한 것처럼 파일을 바꾼다
        import hwpx  # noqa: F401
        from hwpx import HwpxDocument
        doc = HwpxDocument.open(str(work / "초안_v1.hwpx"))
        doc.paragraphs[0].replace_range(0, 0, "[사람 수정] ")
        doc.save(str(work / "초안_v1.hwpx"))
        _, stale = await call("edit_document", filename="초안_v1.hwpx", revision=d2["revision"], edits=[{"op": "replace", "n": 0, "old": "A-01", "new": "A01"}])
        check("한글 저장 뒤 옛 revision 수정 거절", stale.get("ok") is False and "바뀌었습니다" in stale.get("error", ""), str(stale))

        _, d3 = await call("read_document", filename="초안_v1.hwpx")
        check("사람 수정이 읽힘", d3["paragraphs"][0]["text"].startswith("[사람 수정]"), d3["paragraphs"][0]["text"])
        _, e2 = await call("edit_document", filename="초안_v1.hwpx", revision=d3["revision"], edits=[{"op": "replace", "n": 0, "old": "A-01", "new": "A01"}])
        _, d4 = await call("read_document", filename="초안_v1.hwpx")
        check("다시 읽고 고치면 사람 수정 유지", e2.get("ok") and d4["paragraphs"][0]["text"] == "[사람 수정] A01 초안", d4["paragraphs"][0]["text"])

        _, u = await call("undo_last_edit", filename="초안_v1.hwpx")
        _, d5 = await call("read_document", filename="초안_v1.hwpx")
        check("undo", u.get("ok") and d5["paragraphs"][0]["text"] == "[사람 수정] A-01 초안", d5["paragraphs"][0]["text"])
        _, u2 = await call("undo_last_edit", filename="초안_v1.hwpx")
        check("undo 두 번은 거절", u2.get("ok") is False, str(u2))

        _, v = await call("save_version", filename="초안_v1.hwpx", new_filename="초안_v2.hwpx")
        _, v2 = await call("save_version", filename="초안_v1.hwpx", new_filename="초안_v2.hwpx")
        check("save_version 1회만", v.get("ok") and v2.get("ok") is False, f"{v} {v2}")
        _, lst = await call("list_documents")
        check("list_documents(숨김 백업 제외)", lst["files"] == ["초안_v1.hwpx", "초안_v2.hwpx"], str(lst))

        for bad in ["../escape.hwpx", "/tmp/abs.hwpx", "sub/dir.hwpx", ".초안_v1.이전.hwpx"]:
            err, _ = await call("read_document", filename=bad)
            check(f"경로 거부 {bad}", err)

        # ── 표 넣기: 사람이 한글에서 [표: …]를 적고 커서를 둔 채 저장한 상황을 흉내 ──
        doc = HwpxDocument.open(str(work / "초안_v1.hwpx"))
        ps = list(doc.paragraphs)
        h_staff = next(p for p in ps if (p.text or "").startswith("□ 강사 프로필"))
        mark_p = h_staff.insert_after("[표: 강사 배정]")
        h_plan = next(p for p in ps if (p.text or "").startswith("□ 프로그램 상세 설계"))
        doc.set_caret(h_plan, len(h_plan.text))
        doc.save(str(work / "초안_v1.hwpx"))

        _, t0 = await call("read_document", filename="초안_v1.hwpx")
        sc = t0.get("saved_cursor") or {}
        check("저장된 커서 위치 읽기", sc.get("text", "").startswith("□ 프로그램 상세 설계"), str(sc))
        check("[표: …] 표시 찾기", [m["marker"] for m in t0["markers"]["table_here"]] == ["[표: 강사 배정]"], str(t0["markers"]["table_here"]))
        tables_before = len(t0["tables"])
        _, t1 = await call("edit_document", filename="초안_v1.hwpx", revision=t0["revision"], edits=[
            {"op": "insert_table", "at": {"marker": "[표: 강사 배정]"}, "rows": [["강사", "회차"], ["연서진", "1~4회"], ["길태오", "5~8회 중 4회"]], "cite": "강사 이력서 2건"},
            {"op": "insert_table", "at": {"cursor": True}, "rows": [["회차", "시간"], ["1~8회", "각 4시간"]]},
        ])
        check("표 2개 추가(표시 글자·커서)", t1.get("ok") and len(t1.get("applied", [])) == 2, str(t1))
        _, t2 = await call("read_document", filename="초안_v1.hwpx")
        texts2 = [p["text"] for p in t2["paragraphs"]]
        check("표 수 +2", len(t2["tables"]) == tables_before + 2, f"{tables_before}→{len(t2['tables'])}")
        check("표시 글자 지워짐", not t2["markers"]["table_here"] and not any("[표:" in t for t in texts2), str(t2["markers"]["table_here"]))
        check("표 내용", any(len(tb["rows"]) > 1 and tb["rows"][1] == ["연서진", "1~4회"] for tb in t2["tables"]), str(t2["tables"][-2:]))
        i_staff = texts2.index("□ 강사 프로필 및 인력 배정")
        nxt = t2["paragraphs"][[p["text"] for p in t2["paragraphs"]].index("□ 강사 프로필 및 인력 배정") + 1]
        check("표가 강사 제목 바로 아래", nxt.get("has_table") is True, str(nxt))
        i_plan = [p["text"] for p in t2["paragraphs"]].index("□ 프로그램 상세 설계")
        check("커서 표가 설계 제목 바로 아래", t2["paragraphs"][i_plan + 1].get("has_table") is True, str(t2["paragraphs"][i_plan + 1]))
        _, bad = await call("edit_document", filename="초안_v1.hwpx", revision=t2["revision"], edits=[{"op": "insert_table", "at": {"marker": "[표: 없음]"}, "rows": [["a"]]}])
        check("없는 표시 글자 거절", bad.get("ok") is False, str(bad))
        _ = i_staff

        check("check_numbers 도구 등록", "check_numbers" in names, str(names))
        _, cn = await call("check_numbers", filename="초안_v1.hwpx", sheet_rows={"회사 현황": [["key", "value"], ["employees", "42"]]}, as_of="2026-11-02")
        check("check_numbers: 원본 폴더 없이도 돌고 안내를 줌", cn.get("ok") is True and "note" in cn and cn.get("checked_numbers", 0) > 0, str(cn)[:300])
        check("check_numbers: 기준일을 받음", cn.get("as_of") == "2026-11-02", str(cn.get("as_of")))

        from hwpx.tools import package_validator as pv
        for f in ["초안_v1.hwpx", "초안_v2.hwpx"]:
            ok1 = pv.validate_package(str(work / f)).ok
            ok2 = pv.validate_editor_open_safety(str(work / f)).ok
            check(f"엔진 검사(패키지·한글 열기) {f}", ok1 and ok2)
        out = ROOT / "out" / "edit_test_초안_v1.hwpx"
        out.parent.mkdir(exist_ok=True)
        out.write_bytes((work / "초안_v1.hwpx").read_bytes())

    print("\n결과:", "모두 통과" if not FAILS else f"실패 {len(FAILS)}건 {FAILS}")


asyncio.run(main())
