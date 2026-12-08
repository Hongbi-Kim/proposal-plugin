# Claude Code 작업 안내 — proposal-plugin

이 레포는 러닝메이트랩 사업운영팀의 Claude 도구(Skill 3개 + 한글 문서 도구 MCP)입니다.
**사용자는 대부분 개발자가 아닙니다.** 한국어 존댓말로, 명령어·경로·JSON은 꼭 필요할 때만 보여 주고 결과를 쉬운 말로 알려 주세요.

## 사용자가 "설치해 줘 / 업데이트해 줘 / 지워 줘"라고 할 때 — 한글 문서 도구(hwpx-mcp)

한글 문서 도구는 **사용자 컴퓨터의 Claude Desktop**에 등록되는 프로그램입니다. 아래 순서를 그대로 따릅니다.

### 0. 이 컴퓨터에서 실행 중인지 확인
- Code 탭의 환경이 **"이 컴퓨터"** 여야 합니다. 운영체제가 Linux이고 사용자 홈에 Claude Desktop 설정 폴더가 없으면 클라우드 환경입니다 → 멈추고 "Code 탭 아래쪽 환경을 '이 컴퓨터'로 바꾼 뒤 다시 요청해 주세요"라고 안내합니다.
- `sudo`·관리자 권한은 쓰지 않습니다.

### 1. 레포 받기
- 지금 폴더가 이 레포(`tools/install_hwpx_mcp.py`가 있음)면 그대로 씁니다.
- 아니면 홈 폴더에 받습니다: `git clone https://github.com/Hongbi-Kim/proposal-plugin.git ~/proposal-plugin`
  - 이미 있으면(업데이트) `git -C ~/proposal-plugin pull`
  - git이 없으면 최신 Release의 Source code(zip)를 내려받아 풉니다(Mac `curl -L` + `unzip`, Windows PowerShell `Invoke-WebRequest` + `Expand-Archive`).

### 2. 점검
`python3 tools/install_hwpx_mcp.py --check` (Windows는 `py -3` 또는 `python`). 결과 JSON을 읽고:
- `python_ok`가 false이거나 파이썬이 없으면 → **uv**(공식 파이썬 설치 도구)를 설치해도 되는지 묻고 설치합니다.
  - Mac: `curl -LsSf https://astral.sh/uv/install.sh | sh` → 이후 `~/.local/bin/uv`
  - Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
  - 그다음부터 실행은 `uv run --python 3.12 tools/install_hwpx_mcp.py ...` (파이썬 3.12를 uv가 알아서 받음)
- `claude_config_valid_json`이 false면 멈추고 알립니다(설정 파일이 깨져 있음 — 함부로 고치지 않음).
- `already_installed`가 true면 업데이트입니다. 폴더는 `current_folder`를 그대로 씁니다(사용자가 바꾸자고 하지 않는 한).

### 3. 초안 저장 폴더 정하기 (처음 설치일 때만 질문)
- `google_drive_folders`에 후보가 있으면 **`<그 폴더>/제안초안`을 추천**합니다 — Claude가 만든 한글 파일이 드라이브에 자동으로 올라갑니다.
- 없으면 `default_folder`(문서/제안초안)를 제안합니다.
- 사용자에게 한 번 묻고 답을 받은 뒤 진행합니다.
- 이어서 **자료 폴더**(숫자 대조가 원본을 읽을 곳)를 한 번 묻습니다. 팀 드라이브 root(`01_자료정리문서`·`02_자료`·`03_공고별`이 있는 폴더)의 PC 동기화 경로를 추천합니다 — `google_drive_folders` 아래에서 `02_자료`가 있는 폴더를 찾아 제안. Claude는 이 폴더를 **읽기만** 하고 T1 폴더는 열지 않습니다. 없다고 하면 빼고 진행합니다(파일 출처는 "판정 불가"로 표시됨). 업데이트일 때는 `current_source_folder`를 그대로 쓰고, 비어 있으면(v0.5.3 이하에서 올리는 경우) 이 질문만 한 번 합니다.

### 4. 설치 실행
`python3 tools/install_hwpx_mcp.py --folder "<정한 폴더>" --sources "<자료 폴더>"` (또는 uv run …, 자료 폴더가 없으면 `--sources` 생략). 하는 일: 가상환경·패키지 설치 → 폴더 만들기 → Claude Desktop 설정 백업 후 `proposal-hwpx` 등록 → 도구 동작 확인.

### 5. 알려 주기
- 성공: "설치됐습니다. **Claude Desktop을 완전히 종료했다가 다시 켜 주세요**(Mac: ⌘Q · Windows: 오른쪽 아래 트레이 아이콘 → 종료). 다시 켠 뒤 일반 채팅에서 '한글 문서 도구로 시험.hwpx 빈 제안서 만들어 줘'라고 해 보세요."
- 실패: 마지막 오류 몇 줄을 보고 원인을 쉬운 말로 설명하고, 아래 「문제 해결」을 따릅니다.

### 지우기
`python3 tools/install_hwpx_mcp.py --uninstall` — 설정에서 등록만 지웁니다. 초안 폴더와 파일은 지우지 않습니다.

### 지킬 것
- **Claude Desktop 설정 파일 내용을 화면에 출력하지 않습니다.** 다른 도구의 비밀값(토큰 등)이 들어 있을 수 있습니다. 필요한 정보는 `--check` 결과만 씁니다.
- 설정 파일을 직접 편집하지 않고 항상 설치 스크립트로 바꿉니다(백업·다른 항목 보존이 들어 있음).
- 사용자의 초안 폴더나 문서를 지우지 않습니다.

### 문제 해결

| 증상 | 조치 |
|---|---|
| `python3`가 없거나 3.9 이하 | 2단계의 uv 경로 |
| `pip install` 실패(네트워크) | 회사 네트워크·프록시 확인 요청, 잠시 뒤 다시 |
| Windows에서 `py`/`python` 이 Microsoft Store를 염 | uv 경로 사용 |
| 설치 후 Desktop에 도구가 안 보임 | Desktop을 **완전히** 종료(창 닫기 아님) 후 다시 켜기. 그래도 안 되면 `--check`로 `already_installed` 확인 |
| 설정 파일이 올바른 JSON이 아님 | 사용자에게 알리고 멈춤. 같은 폴더의 `claude_desktop_config.backup-…json` 중 최근 것을 되살릴지 물어봄 |

## Skill 3개 설치를 요청받으면

Skill은 **Claude Desktop 화면에서 사람이 올려야** 합니다(코드로 설치할 수 없음). 도와줄 수 있는 것:
1. 최신 Release의 묶음 zip `proposal-plugin-<버전>.zip`을 내려받기 폴더에 받아 줍니다(Release 페이지에서 이름 확인). 하나씩 원하면 `.skill`:
   `https://github.com/Hongbi-Kim/proposal-plugin/releases/latest/download/<이름>.skill` — 이름: `material-request`, `proposal-draft`, `performance-feedback`
2. 안내: "Claude Desktop → 설정 → 기능 → Skills → Skill 업로드에서 내려받기 폴더의 zip 파일 하나를 올려 주세요. 3개가 함께 설치됩니다."

---

## 개발자용

- Skill 원본: `skills/<이름>/` · 묶기: `python3 tools/package_skills.py` → `dist/` (커밋하지 않음, Releases에 첨부)
- 공통 안내 `shared/*.md`가 원본 — 묶을 때 각 Skill `references/`로 복사됨. Skill 폴더의 사본을 직접 고치지 않음
- 푸시하면 GitHub Actions `test.yml`이 시험을 돌림(Actions 탭에서 확인)
- Skill 안 파일 이름은 **영문만**(한글 이름은 `.skill` 안에서 깨짐 — package_skills.py가 막음). SKILL.md description에 `: `(콜론+공백) 금지.
- 한글 문서 도구 시험: `cd hwpx-mcp && .venv/bin/python spike/test_server.py` · `.venv/bin/python spike/test_live_fake.py`(11항목) · `.venv/bin/python spike/test_numbers.py`(숫자 대조, 지어낸 원본만 씀)
- 설치 스크립트 시험은 임시 HOME으로: `HOME=$(mktemp -d) python3 tools/install_hwpx_mcp.py --folder /tmp/x` (실제 Desktop 설정을 건드리지 않음)
- 바꾼 뒤 `CHANGELOG.md`에 `## vX.Y.Z — 날짜` 항목을 적고 커밋·푸시 → `git tag vX.Y.Z && git push origin vX.Y.Z`. Release와 `.skill` 첨부는 GitHub Actions(`release.yml`)가 자동으로 함. **push는 사용자 확인 후에만.**
- 올리지 않는 것: `.venv/`, `dist/`, `hwpx-mcp/out/`, `.env*`, 사용자 자료·시트 주소·인증키.
