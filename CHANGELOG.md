# 변경 기록

## v0.3.0 — 2026-12-01

**드라이브 root부터 확인 (Skill 3개 공통)**
- 대화 시작 때 팀 공유 드라이브 root 링크를 받고(프로젝트 지침에 있으면 생략), root 아래 폴더 구조를 기대 구조와 맞춰 본 뒤 시작. 빠진 폴더는 만들지 않고 요청
- 이후 모든 검색은 root 안에서만(`parentId` · `ancestors`) — 드라이브 전체 이름 검색을 없앰. 공고 수집 시트만 root 밖이면 후보를 확인받음
- 각 Skill에 `references/drive-root.md` 추가, README에 「처음 쓸 때」 추가
- Release 자동화: `v*` 태그를 올리면 GitHub Actions가 Skill을 묶어 Release를 만들고 `.skill` 3개를 첨부

## v0.2.0 — 2026-12-01

**한글 문서 도구를 Claude Desktop Code 탭에서 채팅으로 설치**
- `tools/install_hwpx_mcp.py` — Mac·Windows 공통 설치·업데이트·삭제. `--check`(점검, 비밀값 미표시) · `--folder`(설치·업데이트) · `--uninstall`. Desktop 설정은 항상 백업하고 `proposal-hwpx` 항목만 바꿈. 파이썬 3.10 미만이면 uv로 실행하도록 안내
- `CLAUDE.md` — Code 탭(환경: 이 컴퓨터)에서 "설치해 줘"라고 하면 Claude가 따르는 순서(레포 받기 → 점검 → 폴더 선택 → 설치 → 재시작 안내), Skill 파일 내려받기 도움
- README·docs·hwpx-mcp/README의 설치 안내를 Code 탭 방식으로 변경
- 시험: Mac에서 설치·업데이트, 임시 HOME으로 새 PC·다른 MCP 설정 보존·삭제. Windows는 미시험

## v0.1.0 — 2026-12-01 (첫 공개)

proposal-ax 레포에서 사용자 도구만 옮겨 새로 시작했습니다.

**Skill**
- `material-request` — 공고번호로 RFP·공고문을 읽어 필요 자료 추출, 자료 리스트와 맞춰 담당자별 요청 문안·요청 기록, 취합 확인. 받은 자료는 `03_공고별/{공고번호}/취합_T1·T2·T3`(등급별)
- `proposal-draft` — 0~5단계 컨펌 게이트(목차+옵션 동시 → Lv1 → 본문 → 확인 포인트 → 점검·업로드 → 대표 보고). 공고 하나에 HWPX 하나, 출처는 한글 메모. 같은 유형 과거 탈락 사유를 옵션 근거로 사용
- `performance-feedback` — 결과 기록(「낙찰결과」로 미리 채움), 평가 의견 R1~R9 태그, 수정 로그 M1~M8, 과거 이력 조회. `05_성과문서` 시트 양식 포함

**한글 문서 도구 `hwpx-mcp`**
- 파일 방식(Mac·Windows): 만들기·읽기·고치기·표 넣기(표시 글자·저장된 커서·문단 번호)·되돌리기·버전 저장·내보내기
- Windows 실시간 방식: 열린 한글 창에 쓰기·표·메모·바꾸기 — **실제 한글로는 미시험**

**바뀐 점(proposal-ax 때와 비교)**
- Skill 안 양식 파일 이름을 영문으로 바꿈(`material_list_template.csv`, `performance_sheet_template.xlsx`) — 한글 이름은 `.skill` 안에서 깨짐
- `.skill`은 `tools/package_skills.py`로 묶고 Releases에 첨부(레포에 커밋하지 않음)
