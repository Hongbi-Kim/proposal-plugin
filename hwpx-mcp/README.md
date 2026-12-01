# proposal-hwpx — 제안서 HWPX 로컬 MCP 서버

Claude Desktop에 연결해 **채팅으로 제안서 HWPX를 만들고·읽고·고치는** PC용 프로그램입니다. 서버를 따로 띄우지 않습니다(Desktop이 켜질 때 같이 실행).

## 두 가지 방식

| | A. 파일 방식 | B. 실시간 방식 |
|---|---|---|
| 대상 PC | Mac·Windows | **Windows + 한글** |
| 한글과의 관계 | 저장된 파일을 고침 | **열려 있는 한글 창**을 직접 조작 |
| 사람이 할 일 | 요청 전에 한글에서 **저장**, Claude가 고친 뒤 **다시 열기** | 없음. 화면에서 바로 보고 Ctrl+Z |
| 표 넣을 위치 | `[표: …]` 표시 글자 · 저장된 커서 위치 · 문단 번호 | **지금 커서 위치** · `[표: …]` |
| 도구 | `list_documents` `create_draft` `read_document` `edit_document` `undo_last_edit` `save_version` | `live_status` `live_read` `live_write` `live_insert_table` `live_replace` `live_undo` (Windows에서만 보임) |

공통 규칙: 출처는 **한글 메모**, 출처 없는 수치는 `[미확보]`, 못 받은 자료는 `[건너뜀]`+이유, 사람 몫은 `【사람 작성】`.

## 보안
- A는 `PROPOSAL_HWPX_ROOT` 폴더 **하나만** 읽고 씀(파일 이름만 받음, 폴더 밖 거부). 새로 만들 때 덮어쓰지 않음. 수정은 같은 파일 + 직전 백업 1개(`.이름.이전.hwpx`).
- 읽은 뒤 한글에서 저장돼 파일이 바뀌었으면 수정을 거절(사람이 고친 내용 보호).
- B는 열린 문서만 조작하고 **파일을 열거나 저장하지 않음**(저장은 사람이).
- 네트워크 접속 없음. 엔진은 `python-hwpx`(Apache-2.0) 코어만 사용, 버전 고정(`requirements.lock.txt`). 원래 MCP 서버 `python-hwpx-automation`은 쓰지 않음 — 검토 결과: 엔진 코어에는 네트워크 접속·외부 프로그램 실행·동적 코드 실행·추적 코드가 없음, lxml 5 이상 강제(XML 외부 엔티티 대비), 원래 MCP 서버는 URL 다운로드·외부 프로그램 실행 기능이 있어 제외(2026-11-30).

## 설치 (개발자용 임시 절차 — 담당자용 안내서는 5단계에서)
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
```
Claude Desktop 설정(`claude_desktop_config.json`)의 `mcpServers`에 추가:
```json
"proposal-hwpx": {
  "command": "<이 폴더>/.venv/bin/python",
  "args": ["-m", "proposal_hwpx.server"],
  "env": { "PYTHONPATH": "<이 폴더>", "PROPOSAL_HWPX_ROOT": "<초안 저장 폴더>" }
}
```
Windows는 `command`를 `<이 폴더>\\.venv\\Scripts\\python.exe`로. Desktop을 완전히 종료 후 다시 켜면 도구가 잡힙니다.

## 시험
```bash
.venv/bin/python spike/test_server.py      # A: MCP로 만들기·읽기·고치기·표·되돌리기·경로 거부 (32항목)
.venv/bin/python spike/test_live_fake.py   # B: 가짜 한글로 호출 순서만 확인 (11항목)
```

## Windows PC에서 확인할 것 (B는 실제 한글로 시험 전)
B는 Mac에서 개발해 **실제 한글로 돌려 보지 않았습니다.** Windows PC에서 아래를 순서대로 확인해 주세요.
1. 한글에서 문서를 연 채 Desktop 채팅: "지금 커서 어디야?" → `live_status`가 커서 문단을 맞게 말하는지
   - 안 되면: 열린 한글을 못 찾는 것 → `live_hwp._attach()`의 ROT 이름 확인
2. "커서 자리에 '테스트 문장' 써 줘, 출처는 회사소개서" → 문장 + **메모**가 붙는지 (`InsertFieldMemo`, `CloseEx`)
3. "여기에 2×2 표 넣어 줘" → 표가 생기고 칸이 왼쪽→오른쪽으로 채워지는지, 표 밖으로 커서가 나오는지 (`TableCreate`, `TableRightCell`, `CloseEx`)
4. 본문에 `[표: 시험]`을 적고 "[표: 시험] 자리에 표 넣어 줘" → 표시 글자가 지워지고 그 자리에 표
5. "강사를 강사진으로 모두 바꿔 줘" → `AllReplace`
6. 위 작업 중 **보안 승인 창**(한글의 "접근 허용" 창)이 뜨는지 — 뜨면 한컴 보안 모듈 등록이 필요
7. A 확인: 한글에서 커서를 둔 채 **저장**한 파일을 `read_document`로 읽어 `saved_cursor`가 그 문단인지 (엔진으로 흉내 낸 시험은 통과, 실제 한글 저장본은 미확인)
