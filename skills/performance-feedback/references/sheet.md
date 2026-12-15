# 05_성과문서 시트 — 탭·열·채우는 법

열 이름은 **영어 key만** 씁니다(팀 템플릿 C-1과 같음, 예: `notice_id`, `outcome`, `reason_tags`). **열은 key로 찾습니다**(사람이 열 순서를 바꿔도 동작). 한글 뜻과 채우는 곳은 「열 설명」 탭에 있습니다. 사용자에게 보여 줄 때는 key 대신 한글 뜻을 씁니다.

## 탭 1 「건별 결과」 — 1행 = 1공고 (No-go 건도)

| key | 채우는 법 |
|---|---|
| result_id | `R-{결과 통보 연도}-{그해 일련번호 2자리}`. 시트의 같은 연도 마지막 번호 + 1 |
| notice_id · title · agency | 공고 수집 시트 「공고목록」의 공고번호·공고명·공고기관(수요기관이 다르면 수요기관) |
| client_type · project_type · scope_tags · audience | `references/tags.md` 분류 키로 **초안** → 사용자 확인 |
| budget_band | budget_krw로 자동: 5천만 미만 / 5천만~1억 / 1억~3억 / 3억~7억 / 7억 이상 |
| decision · nogo_reason · nogo_note · decided_by · decided_at | 「공고목록」의 「대표 Go/No-go」·「판단일」 → decided_by=대표. **「대표 Go/No-go」가 비어 있으면** 대표 확인이 필요 없어 서하늘이 정한 공고이므로 「1차 검토(서하늘)」 값을 decision으로, decided_by=서하늘(메모 「대표 확인 불필요(공고 추천 기준)」). 둘 다 비면 빈칸으로 두고 사용자에게 묻습니다. No-go면 사유 코드(N1~N7)를 대표에게 받은 그대로 |
| fit_score · hard_check_items | 추천 테이블이 있으면 복사, 없으면 빈칸 |
| budget_krw | 「공고목록」 **사업금액** 열(= 추정가격 + 부가세). 배정예산을 쓰지 않음 |
| bid_krw · award_krw · rank · bidders | 공고 수집 시트 「낙찰결과」의 우리 투찰금액 · 낙찰금액 · 우리 개찰순위 · 참가업체수 |
| bid_ratio · award_ratio | bid_krw ÷ budget_krw, award_krw ÷ budget_krw. 소수 둘째 자리. 값이 없으면 빈칸 |
| outcome | 선정 / 탈락 / 실격 / 미제출 / 대기. 「낙찰결과」의 결과(초안)을 **사용자가 확인한 뒤** 기록 |
| tech_score · pass_score | 결과 통보·평가 의견서에 적힌 점수만(예: "71.5점 / 적격 85점"). API에는 없음. 없으면 빈칸 |
| reason_tags | 탭 2에서 확정된 태그를 모아 `R1, R2, R4`처럼 |
| eval_doc_link | `04_회고`에 올라온 평가 의견서 링크 |
| differentiators · curriculum_id · instructors · final_doc_link | 초안 작성 때 고른 차별화 포인트·커리큘럼·강사, `03_공고별/{공고번호}/초안·최종본` 최종본 링크. 모르면 물어보거나 빈칸 |
| next_action | **필수** — "다음 제안에 꼭 반영할 것 한 줄" 답 |
| author_note | **선택** — 소회. 사용자가 남기겠다고 할 때만 |
| space_link | 공고 스페이스 링크(있으면) |
| entered_at | 오늘 날짜 |

**금액 4개(budget·bid·award, 비율)는 T1**입니다. 시트에만 적고, 구글챗·스페이스 메시지에는 쓰지 않습니다.

## 「낙찰결과」 → 탭 1 매핑 (공고 수집 시트에서 읽기)

| 「낙찰결과」 열 | 탭 1 key |
|---|---|
| 참가업체수 | bidders |
| 우리 개찰순위 | rank |
| 우리 투찰금액 | bid_krw |
| 낙찰금액 | award_krw |
| 결과(초안): 선정(추정) / 탈락(추정) / 유찰 / 투찰 기록 없음 | outcome 후보: 선정 / 탈락 / (유찰이면 사용자에게 물음) / 미제출 |
| 결과(초안): 낙찰 대기 · 개찰 전 | 아직 기록하지 않음 → "결과가 아직 나라장터에 없습니다. 결과 통보를 받으셨나요?" |
| 결과(초안): 사업자번호 미설정 | 공고 수집 시트 스크립트 속성 `COMPANY_BIZNO` 입력 안내, 순위·투찰금액은 빈칸 |

개찰순위는 **가격 순**이라 협상계약에서는 최종 결과와 다를 수 있습니다. outcome은 반드시 사용자 확인 후 기록합니다.

## 탭 2 「평가 의견」 — 1행 = 평가 의견 한 줄

`result_id · eval_item(평가 항목) · comment(원문 그대로) · reason_tag(R1~R9) · confirmed(Y/빈칸)`

## 탭 3 「수정 로그」 — 1행 = 초안→수정본 변경 1건

`result_id · section(절) · before · after · edit_reason(M1~M8) · edited_by · confirmed(Y/빈칸)`

## 쓰기 규칙

- **이미 값이 있는 칸은 덮어쓰지 않습니다.** 다르면 "시트에는 ○○, 이번에 확인한 값은 △△입니다. 바꿀까요?"라고 묻습니다(사람이 시트에서 직접 고친 값일 수 있음).
- 같은 result_id 행이 있으면 새 행을 만들지 않고 그 행의 빈칸만 채웁니다.
- 사용자가 확인한 줄만 confirmed=Y.
