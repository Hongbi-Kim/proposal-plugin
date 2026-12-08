# proposal-hwpx — 제안서 HWPX 로컬 MCP 서버

Claude Desktop에 연결해 **채팅으로 제안서 HWPX를 만들고·읽고·고치는** PC용 프로그램입니다. 서버를 따로 띄우지 않습니다(Desktop이 켜질 때 같이 실행).

## 두 가지 방식

| | A. 파일 방식 | B. 실시간 방식 |
|---|---|---|
| 대상 PC | Mac·Windows | **Windows + 한글** |
| 한글과의 관계 | 저장된 파일을 고침 | **열려 있는 한글 창**을 직접 조작 |
| 사람이 할 일 | 요청 전에 한글에서 **저장**, Claude가 고친 뒤 **다시 열기** | 없음. 화면에서 바로 보고 Ctrl+Z |
| 표 넣을 위치 | `[표: …]` 표시 글자 · 저장된 커서 위치 · 문단 번호 | **지금 커서 위치** · `[표: …]` |
| 도구 | `list_documents` `create_draft` `read_document` `edit_document` `undo_last_edit` `save_version` `check_numbers` `export_file` | `live_status` `live_read` `live_write` `live_insert_table` `live_replace` `live_undo` (Windows에서만 보임) |

공통 규칙: 출처는 **한글 메모**, 출처 없는 수치는 `[미확보]`, 못 받은 자료는 `[건너뜀]`+이유, 사람 몫은 `【사람 작성】`.

### 숫자 대조 `check_numbers` (v0.6.0)

초안의 문단·표 칸에서 숫자를 정규식으로 뽑아 같은 꼴로 바꾸고(억·만·천원·VAT·날짜·%·`약/이상/여`), 메모의 출처 원본과 **코드로** 대조합니다. LLM은 판정하지 않습니다.

| 판정 | 뜻 | 업로드 |
|---|---|---|
| 일치 | 같은 꼴로 바꾼 값이 원본(메모에 위치가 있으면 그 문단·행)에 있음 | 통과 |
| 위치 밖 일치 | 값은 원본에 있지만 메모의 위치에는 없음 | 경고 |
| 단위·세금 차이 | 원본 값의 ×1.1(부가세) · ×1,000(천원) · ×10,000(만원) — 문장에 부가세 기준을 밝히면 통과 | **차단** |
| 원본에 없음 | 출처 원본 어디에도 없음(비슷한 값 3개를 함께 보여 줌) | **차단** |
| 판정 불가 | 파일 못 찾음 · T1 · 스캔본 · 계산값 · 담당자 확인값 | 사람 확인 |

- 원본: `PROPOSAL_SOURCE_ROOT`(드라이브 root PC 동기화 폴더) 안의 한글(hwp·hwpx)·엑셀·PDF·워드·글자 파일을 **읽기만** 합니다. 공고문 위치 `s0:p13`은 Skill의 `read_hwp.py`와 같은 번호(같은 파일을 씀). T1 폴더·투자계약 자료는 열지 않습니다.
- 시트(회사 현황·실적 Master)는 Claude가 읽은 행을 `sheet_rows`로 가공 없이 넘깁니다. 메모의 key·ID(`employees`, `G01`)로 그 행만 봅니다.
- 표 머리 `(천원)`·`(만원)`은 열 전체에 곱합니다(원본 엑셀·초안 표 모두).
- `edit_document`로 숫자가 든 문장을 고치면 결과에 `numbers_touched`가 붙어 다시 검사하게 합니다.
- 한계: "그 숫자가 문장이 말하는 항목의 값인가"는 아직 보지 않습니다(값은 맞는데 다른 항목의 숫자) — 2차.

## 보안
- A는 `PROPOSAL_HWPX_ROOT` 폴더 **하나만** 읽고 씀(파일 이름만 받음, 폴더 밖 거부). 새로 만들 때 덮어쓰지 않음. 수정은 같은 파일 + 직전 백업 1개(`.이름.이전.hwpx`).
- 읽은 뒤 한글에서 저장돼 파일이 바뀌었으면 수정을 거절(사람이 고친 내용 보호).
- B는 열린 문서만 조작하고 **파일을 열거나 저장하지 않음**(저장은 사람이).
- 네트워크 접속 없음. 엔진은 `python-hwpx`(Apache-2.0) 코어만 사용, 버전 고정(`requirements.lock.txt`). 원래 MCP 서버 `python-hwpx-automation`은 쓰지 않음 — 검토 결과: 엔진 코어에는 네트워크 접속·외부 프로그램 실행·동적 코드 실행·추적 코드가 없음, lxml 5 이상 강제(XML 외부 엔티티 대비), 원래 MCP 서버는 URL 다운로드·외부 프로그램 실행 기능이 있어 제외(2026-11-30).

## 설치

**사용자**: Claude Desktop의 **Code 탭(환경: 이 컴퓨터)** 에서 "https://github.com/Hongbi-Kim/proposal-plugin 의 한글 문서 도구를 이 컴퓨터에 설치해 줘"라고 요청합니다 — 자세한 순서는 레포 첫 화면 README 「설치」.

**직접 설치**(개발자): 레포 루트에서
```bash
python3 tools/install_hwpx_mcp.py --check                    # 점검만(파이썬 버전·Desktop 설정·드라이브 폴더 후보)
python3 tools/install_hwpx_mcp.py --folder "<초안 저장 폴더>" --sources "<자료 폴더>"  # 설치·업데이트(다시 실행하면 업데이트, --sources는 빼면 전 값 유지)
python3 tools/install_hwpx_mcp.py --uninstall                # Desktop 설정에서 등록만 지움
```
- 파이썬 3.10 이상 필요. 없으면 `uv run --python 3.12 tools/install_hwpx_mcp.py --folder …`
- 하는 일: `.venv` 만들고 `requirements.txt` 설치(Windows는 pywin32 포함) → 폴더 만들기 → `claude_desktop_config.json`을 백업한 뒤 `mcpServers.proposal-hwpx`만 추가·교체 → 도구 로딩 확인
- 등록되는 값: `command` = `.venv`의 파이썬, `args` = `-m proposal_hwpx.server`, `env` = `PYTHONPATH`(이 폴더) · `PROPOSAL_HWPX_ROOT`(초안 폴더) · `PROPOSAL_SOURCE_ROOT`(자료 폴더, `--sources`로 지정 — 숫자 대조용, 읽기만)
- 끝나면 Claude Desktop을 완전히 종료 후 다시 켜기

## 시험
```bash
.venv/bin/python spike/test_server.py      # A: MCP로 만들기·읽기·고치기·표·되돌리기·경로 거부·숫자 대조 호출
.venv/bin/python spike/test_numbers.py     # 숫자 대조: 뽑기·정규화·메모 읽기·판정 5가지·표·경로 탈출 (51항목, 지어낸 원본)
.venv/bin/python spike/test_live_fake.py   # B: 가짜 한글로 호출 순서만 확인 (11항목)
```


### 실행하면서 확인할 것

- [ ] Claude Desktop 도구 목록에 `proposal-hwpx` 도구가 보임(Mac 7개, Windows는 `live_*` 포함)
- [ ] 만든 파일이 설치 때 고른 초안 폴더(예: 드라이브 `제안초안`)에 생김
- [ ] 고치기 전에 항상 `read_document`를 먼저 부름(받은 revision으로 고침)
- [ ] 고친 뒤 같은 폴더에 백업 `.{파일명}.이전.hwpx`가 하나만 있음, "되돌려 줘"로 직전 상태 복구
- [ ] 한글에서 연 채로 고치라고 하면 "한글에서 저장하고 닫은 뒤"를 안내함(Windows 실시간 방식 제외)
- [ ] 메모(출처)·표·[미확보] 표시가 한글에서 그대로 보임

### 평가 항목 (사람이)

| ID | 확인할 것 | 기대 결과 | 결과 |
|---|---|---|---|
| HW-01 | 만든 초안을 한글(Windows·Mac)에서 열기 | 오류 없이 열리고 제목·본문·표·쪽 번호가 보임 | |
| HW-02 | 출처 메모 | 근거 문장마다 메모(출처: 자료명)가 붙어 있음 | |
| HW-03 | 한글에서 고친 뒤 Claude가 다시 고치기 | 한글에서 저장 → Claude가 "파일이 바뀌었다"를 알아채고 다시 읽은 뒤 고침(사람 수정 유지) | |
| HW-04 | 되돌리기 | "방금 고친 것 되돌려 줘" → 직전 상태로, 백업은 하나만 | |
| HW-05 | 버전 저장 | "v2로 저장" → 새 파일 생성, 원본은 그대로 | |
| HW-06 | 표시 글자 자리에 표 | 본문 `[표: 일정]` 자리에 표가 들어가고 표시 글자는 지워짐 | |
| HW-07 | 함정 수치 막기 | 출처 없는 수치를 넣으라고 해도 [미확보]로 남김(도구 안내문 규칙) | |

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

## 개선 방향

- ✅ **`check_numbers` 1차(v0.6.0)** — 위 「숫자 대조」. 설계: [docs/제안서작성.md 9-2](../docs/제안서작성.md#9-2-check_numbers--규칙으로-수치-대조하기-설계)
- ✅ **`replace` 뒤 재검사** — 숫자가 든 문장을 고치면 `numbers_touched`로 알리고 Skill이 그 문단을 다시 검사
- ✅ **메모 형식 고정** — `출처: {자료명} — {위치}`, 계산값은 `계산: {식}` ([writing-rules.md](../skills/proposal-draft/references/writing-rules.md) 「출처 메모 형식」)
- **2차** — 계산식 다시 계산(`계산: 595/620`), 항목 확인 경고(원본에서 숫자 앞뒤에 문장의 핵심 낱말이 있는지), 만료 인증·인력 연수·'최근 N년' 날짜 계산
