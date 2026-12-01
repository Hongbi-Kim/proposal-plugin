# 변경 기록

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
