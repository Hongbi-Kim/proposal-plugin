"""1단계 확인 실험 — 시연 데이터(lib/demo/draftflow.ts DRAFT_BODY)로 출처 표시 방식 3가지를 각각 만든다.

실행: .venv/bin/python spike/make_sample.py  →  out/ 아래 3개 파일
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proposal_hwpx.builder import build_draft  # noqa: E402

BLOCKS = [
    {"kind": "h1", "text": "Ⅱ. 제안업체 일반"},
    {"kind": "h2", "text": "□ 일반현황"},
    {"kind": "p", "text": "ㅇ 교육 운영 누적 수강생 21,000명(2025.12 기준)", "cite": "회사소개서_2025.pdf"},
    {"kind": "p", "text": "ㅇ 임직원 42명(2025.11 기준)", "cite": "회사소개서_2025.pdf"},
    {"kind": "h2", "text": "□ 관련 사업실적(최근 3년)"},
    {"kind": "p", "text": "ㅇ 산업협회F 회원사 재직자 데이터 활용 교육 위탁 수행(계약 24,000,000원, VAT 별도)", "cite": "산업협회F_실적증명서.pdf"},
    {"kind": "p", "text": "ㅇ 통신대기업B 임직원 AI 실무 역량 과정 운영(2022.11.~2023.08.)", "cite": "실적증명_통신대기업B_재발급.pdf (발급 2026-10-24)"},
    {"kind": "missing", "text": "[미확보] 리빙랩·시민참여형 프로젝트 직접 운영 실적", "why": "공동 자료 리스트에 원본 없음 — 쓰지 않음"},
    {"kind": "p", "text": "ㅇ 인접 경험: H대학교 SW 해커톤 운영(팀 프로젝트 완주 운영)", "cite": "수행실적_정리_v3.xlsx"},
    {"kind": "h2", "text": "□ 정량평가 증빙"},
    {"kind": "skip", "text": "[건너뜀] 신용평가등급", "why": "신용평가등급 확인서를 아직 못 받음(오은재 발급 중, 회신 기한 10-28). 받으면 등급만 채움 — 정량 10점 항목"},
    {"kind": "h1", "text": "Ⅲ. 추진 계획"},
    {"kind": "h2", "text": "□ 프로그램 상세 설계"},
    {"kind": "p", "text": "ㅇ 총 32시간(8회 × 4시간) · 모집 44명 — 요구 30시간·40명 이상 충족", "cite": "커리큘럼_리빙랩_30h.xlsx · RFP s1:p48·p53"},
    {"kind": "h2", "text": "□ 강사 프로필 및 인력 배정"},
    {"kind": "table", "rows": [["강사", "담당 회차", "주제"], ["연서진", "1~4회", "문제 탐사·AI 기회 탐색"], ["길태오", "5~8회 중 4회", "요구사항 기획·실습"]], "cite": "연서진_이력서.pdf · 이력서_길태오(2025).docx"},
    {"kind": "skip", "text": "[건너뜀] 추가 강사(석다원·하예린·정다솔) 프로필", "why": "이력서를 아직 못 받음(문가람 회신 대기, 기한 10-28). 받으면 투입 계획 표에 추가"},
    {"kind": "h1", "text": "Ⅵ. 기타 — 차별화 방안"},
    {"kind": "blank", "text": "【사람 작성】 차별화 전략은 AI가 쓰지 않습니다 — 고른 방향: 맞춤형 커리큘럼(중심) + 실적 구체성"},
]

if __name__ == "__main__":
    out = ROOT / "out"
    for mode in ("inline", "footnote", "memo"):
        target = out / f"spike_A01_초안_{mode}.hwpx"
        target.unlink(missing_ok=True)
        r = build_draft(title="시민체감형 지역문제 탐사·AI 활용기획 리빙랩 프로젝트 운영 제안서(초안)", blocks=BLOCKS, out_path=target, cite_mode=mode)
        print(mode, r["counts"], target.stat().st_size, "bytes")
