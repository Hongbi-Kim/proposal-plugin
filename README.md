# proposal-plugin — 정부사업 제안 업무 Claude 도구 모음

러닝메이트랩 사업운영팀이 **Claude Desktop 채팅**에서 쓰는 제안 업무 도구입니다. 코딩 없이 채팅으로 말하면 됩니다.

| 도구 | 하는 일 | 형태 | 안내 |
|---|---|---|---|
| **자료 요청·취합** `material-request` | 공고번호 → RFP·공고문을 읽고 필요한 자료를 원문 근거와 함께 뽑아 담당자별 요청 문안·요청 기록을 만들고, 올라왔는지 확인 | Claude Skill | [docs/자료요청.md](docs/자료요청.md) |
| **제안서 초안 작성** `proposal-draft` | 목차(한글 파일)+옵션 → Lv1 방향 → 본문 → 확인 포인트 → 업로드 → 대표 보고까지 한 단계씩 확인받으며 HWPX 초안을 씀 | Claude Skill | [docs/제안서작성.md](docs/제안서작성.md) |
| **한글 문서 도구** `hwpx-mcp` | 한글 파일(HWPX)을 만들고·읽고·고치고 표·메모를 넣음. Windows에서는 열린 한글 창에 바로 씀 | PC용 MCP 서버 | [hwpx-mcp/README.md](hwpx-mcp/README.md) |
| **성과 환류** `performance-feedback` | 결과·평가 의견·수정 내용을 태그로 `05_성과문서` 시트에 쌓고, 다음 제안에서 같은 유형의 과거 탈락 사유와 할 일을 찾아 줌 | Claude Skill | [docs/성과환류.md](docs/성과환류.md) |

공고 수집(나라장터 → 구글 시트 Apps Script)은 시트에 붙여 넣는 방식이라 **proposal-ax 레포의 `bid-collector/`** 에 있습니다. 위 도구들은 그 시트(「공고목록」「첨부파일」「낙찰결과」)를 읽습니다.

---

## 설치

### Skill (3개, 각 1회)
1. 이 레포의 **[Releases](../../releases)** 에서 최신 `.skill` 파일 3개를 내려받습니다.
2. Claude Desktop → **설정 → 기능 → Skills → Skill 업로드** → 파일 선택.
3. Claude 설정에서 **Google Drive** 커넥터를 켭니다. 성과 환류는 **구글 시트 편집**도 필요합니다.
4. 자료 요청·초안 작성은 RFP를 내려받으므로 **코드 실행**을 켜고, 관리자에게 `www.g2b.go.kr` 접속 허용을 확인합니다(막혀 있으면 "파일을 첨부해 주세요"로 바뀜).

업데이트는 Releases의 새 `.skill`을 같은 방법으로 다시 올리면 됩니다.

### 한글 문서 도구 (제안서 초안 작성에 필요, PC마다 1회)
[hwpx-mcp/README.md](hwpx-mcp/README.md)의 「설치」를 따릅니다. 지금은 개발자가 설치합니다(파이썬 가상환경 + Claude Desktop 설정 파일 등록). 한 번 클릭 설치 파일(`.mcpb`)은 다음 단계입니다.

## 쓰는 법 (말하는 예)

| 이렇게 말하면 | 도구 |
|---|---|
| "R26BK01850754 자료 요청안 만들어 줘" · "요청한 자료 다 올라왔어?" | 자료 요청·취합 |
| "R26BK01850754 초안 시작하자" · "초안 이어서 하자" | 제안서 초안 작성 (+ 한글 문서 도구) |
| "R26BK01850754 결과 나왔어" · "수정본 올렸어" · "대학 교육 용역 예전에 어땠어?" | 성과 환류 |

모든 도구는 **보내기·업로드·시트 기록 전에 멈추고 확인**을 받습니다.

## 공통 규칙

- **원본은 구글 드라이브 권한 폴더에만.** 폴더 구조: `02_자료/T1·T2·T3_*` · `03_공고별/{공고번호}/공고원문·취합_T1·T2·T3·초안·최종본` · `04_회고` · `05_성과문서`
- **AI가 읽는 범위**: T1(신용·매출·인증) 원본은 읽지 않고 담당자가 적은 값만 · T2(이력서)는 해당 공고 투입 후보만, 연락처·주소 제외 · 투자계약 자료는 읽지 않음
- **출처 없는 수치는 쓰지 않음**: 근거가 없으면 `[미확보]`, 아직 못 받은 자료는 `[건너뜀]`+이유, 사람 몫은 `【사람 작성】`
- **금액은 T1**: 시트와 Claude 채팅에만, 구글챗 스페이스에는 쓰지 않음

---

## 개발·관리

```
skills/<이름>/              Skill 원본(SKILL.md · references · scripts · assets)
hwpx-mcp/                   한글 문서 도구(파이썬 MCP 서버) + spike/ 시험
docs/                       도구별 담당자 안내
tools/package_skills.py     skills/ → dist/<이름>.skill (검사 포함)
tools/make_feedback_template.py   성과 시트 양식(xlsx) 다시 만들기 — openpyxl 필요
dist/                       묶은 .skill(커밋하지 않음 → Releases에 첨부)
```

**고친 뒤 배포**
1. `python3 tools/package_skills.py` — frontmatter·파일 이름(영문만)을 검사하고 `dist/`에 묶습니다.
2. 한글 문서 도구를 고쳤으면 시험: `cd hwpx-mcp && .venv/bin/python spike/test_server.py`(MCP 연결 32항목) · `.venv/bin/python spike/test_live_fake.py`(Windows 실시간 방식, 가짜 한글 11항목)
3. `CHANGELOG.md`에 바뀐 점을 적고 버전을 올립니다.
4. GitHub **Releases**에서 새 버전 태그를 만들고 `dist/*.skill`을 첨부합니다.

**보안**: 인증키·시트 주소·개인 경로·`자료/` 원본은 이 레포에 올리지 않습니다. 나라장터 API 키는 공고 수집 Apps Script(스크립트 속성)에만 있고, 이 도구들은 시트만 읽습니다.
