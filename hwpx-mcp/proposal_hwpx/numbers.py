"""check_numbers — 초안 속 숫자를 출처 원본과 규칙으로 대조한다(LLM 판단 없음).

흐름
  ① 숫자 뽑기(정규식)  ② 같은 꼴로 바꾸기(억·만·천원·날짜·%)  ③ 출처 메모로 원본 찾기
  ④ 대조해 판정 — 일치 · 위치 밖 일치 · 단위·세금 차이(차단) · 원본에 없음(차단) · 판정 불가
  ⑤ 항목 확인(경고) — 값은 원본에 있지만 문장이 말하는 항목의 값이 아닐 수 있음(원본 숫자 앞뒤 낱말 대조)
  ⑥ 날짜·자격 규칙(차단) — 만료 인증을 유효로 씀 · 이력서 기간보다 긴 경력 · '최근 N년' 밖 실적
  계산식 — 메모의 `계산: 595/620`을 코드가 다시 계산해 문장 숫자와 비교

원본은 PROPOSAL_SOURCE_ROOT(드라이브 PC 동기화 폴더) 안에서만 읽기 전용으로 읽는다.
T1 폴더(이름이 T1로 시작하거나 _T1을 포함)와 투자계약 자료는 열지 않는다.
구글 시트(회사 현황 · 실적 Master)는 Claude가 시트 도구로 읽은 행을 가공 없이 sheet_rows로 넘긴다.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import time
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

# ── ① 숫자 뽑기 ─────────────────────────────────────────────

_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
# 긴 것부터(회차가 회보다 먼저)
_UNITS = [
    "천원", "만원", "억원", "원",
    "개사", "개월", "개국", "개교", "개",
    "회차", "회", "차시", "시간", "분기", "분", "일", "주",
    "명", "인", "급", "건", "종", "반", "석", "문항", "곳", "쪽", "페이지", "과정", "학점",
    "년", "점", "%", "퍼센트", "h", "배",
]
_UNIT_RE = "|".join(re.escape(u) + ("(?![가-힣])" if u == "인" else "") for u in _UNITS)
_UNIT_CLASS = {
    "원": "money", "천원": "money", "만원": "money", "억원": "money",
    "시간": "time", "h": "time", "분": "minute",
    "%": "percent", "퍼센트": "percent",
    "점": "score", "년": "year", "개월": "month", "일": "day", "주": "week", "배": "ratio",
}
_UNIT_MULT = {"천원": 1_000, "만원": 10_000, "억원": 100_000_000}
_MAG = {"억": 100_000_000, "만": 10_000, "천": 1_000}

_DATE_RE = re.compile(
    r"(?<![\d.])((?:19|20)\d{2})\s*(?:\.|-|/|년)\s*(\d{1,2})(?!\d)"
    r"(?:\s*(?:\.|-|/|월)(?:\s*(\d{1,2})(?!\d)\s*(?:\.|일)?)?)?"
)
_MONEY_COMPOUND_RE = re.compile(
    rf"(?<![\w.,])({_NUM})\s*억\s*(?:({_NUM})\s*만)?\s*(?:({_NUM}))?\s*원"
)
_QTY_RE = re.compile(
    rf"(?P<pre>약\s*)?(?<![A-Za-z0-9_.,:\-/])(?P<num>{_NUM})(?![\d,])"
    rf"\s*(?P<mag>억|만|천(?!원))?\s*(?P<yeo>여|남짓)?\s*(?P<unit>{_UNIT_RE})?"
    rf"(?P<post>\s*(?:이상|이하|미만|초과|내외|가량|정도))?"
)
_DURATION_RE = re.compile(r"(?<![\d.,])(\d{1,2})\s*년(?:\s*(\d{1,2})\s*개월)?(?![가-힣]?\s*\d)")
_IDENT_BEFORE = re.compile(r"[A-Za-z][A-Za-z\s]{0,3}$")  # ISO 9001, Lv 3 같은 이름표


@dataclass
class Num:
    value: float
    kind: str  # "num" | "date"
    unit: str | None  # 단위 분류(money·time…) 또는 단위 글자, 없으면 None
    raw: str
    decimals: int = 0
    qual: str | None = None  # 약 · 이상 · 이하 · 미만 · 초과 · 여
    date: str | None = None  # YYYY-MM 또는 YYYY-MM-DD
    mult_applied: int = 1
    aux: bool = False  # 단위 차이를 알아보려고만 두는 값(일치 판정에는 쓰지 않음)
    pos: int = -1  # 뽑은 글에서의 시작 위치(항목 확인에 씀)


def _to_float(s: str) -> float:
    return float(s.replace(",", ""))


def _decimals(s: str) -> int:
    return len(s.split(".", 1)[1]) if "." in s else 0


def _unit_class(unit: str | None) -> str | None:
    if not unit:
        return None
    return _UNIT_CLASS.get(unit, "count:" + unit)


def extract(text: str, *, strict: bool = True, col_mult: int = 1) -> list[Num]:
    """문장에서 숫자를 뽑는다. strict=True(초안 쪽)는 단위가 없고 쉼표·소수점도 없는 작은 숫자(표 번호·순번)를 뺀다.
    col_mult: 표 머리에 (천원)·(만원)이 있을 때 그 열의 숫자에 곱하는 값."""
    text = unicodedata.normalize("NFC", text or "")
    out: list[Num] = []
    mask = list(text)

    def _blank(a: int, b: int) -> None:
        for i in range(a, b):
            mask[i] = " "

    for m in _DATE_RE.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), m.group(3)
        if not 1 <= mo <= 12 or (d and not 1 <= int(d) <= 31):
            continue
        iso = f"{y:04d}-{mo:02d}" + (f"-{int(d):02d}" if d else "")
        out.append(Num(value=float(y * 10000 + mo * 100 + (int(d) if d else 0)), kind="date", unit=None, raw=m.group(0).strip(), date=iso, pos=m.start()))
        _blank(*m.span())
    masked = "".join(mask)
    for m in _DURATION_RE.finditer(masked):  # 3년 · 6년 10개월 → 개월 수
        months = int(m.group(1)) * 12 + (int(m.group(2)) if m.group(2) else 0)
        tail = masked[m.end():m.end() + 6]
        qual = next((q for q in ("이상", "이하", "미만", "초과", "이내") if tail.lstrip().startswith(q)), None)
        out.append(Num(value=float(months), kind="num", unit="duration", raw=m.group(0).strip() + (f" {qual}" if qual else ""), qual="이하" if qual == "이내" else qual, pos=m.start()))
        _blank(*m.span())
    masked = "".join(mask)
    for m in _MONEY_COMPOUND_RE.finditer(masked):
        if m.group(2) is None and m.group(3) is None:
            continue  # "1.24억원"은 아래 일반 규칙이 처리
        v = _to_float(m.group(1)) * 1e8 + (_to_float(m.group(2)) * 1e4 if m.group(2) else 0) + (_to_float(m.group(3)) if m.group(3) else 0)
        out.append(Num(value=v, kind="num", unit="money", raw=m.group(0).strip(), pos=m.start()))
        _blank(*m.span())
    masked = "".join(mask)
    for m in _QTY_RE.finditer(masked):
        num, mag, unit = m.group("num"), m.group("mag"), m.group("unit")
        start = m.start("num")
        has_sep = "," in num or "." in num
        if _IDENT_BEFORE.search(masked[max(0, start - 5):start]) and not unit and not has_sep:
            continue
        if start and masked[start - 1] in "~" and not unit and strict:
            continue
        if strict and not unit and not mag and not has_sep:
            continue
        if strict and not unit and not mag and re.fullmatch(r"\d\.\d", num) and re.search(r"[vV]\s*$", masked[max(0, start - 2):start]):
            continue
        v = _to_float(num)
        if mag:
            v *= _MAG[mag]
        mult = _UNIT_MULT.get(unit or "", 1)
        if unit is None or _unit_class(unit) == "money":
            mult *= col_mult if (unit in (None, "원")) else 1
        v *= mult
        qual = None
        if m.group("pre"):
            qual = "약"
        if m.group("yeo"):
            qual = "여"
        if m.group("post"):
            qual = m.group("post").strip()
        unit_cls = _unit_class(unit) or ("money" if col_mult > 1 else None)
        out.append(Num(value=v, kind="num", unit=unit_cls, raw=m.group(0).strip(), decimals=_decimals(num) if not mag else 0, qual=qual, mult_applied=mult, pos=start))
    return out


def header_mult(header: str) -> int:
    h = unicodedata.normalize("NFC", str(header or ""))
    if re.search(r"\(\s*천\s*원\s*\)|단위\s*[:：]?\s*천\s*원", h):
        return 1_000
    if re.search(r"\(\s*만\s*원\s*\)|단위\s*[:：]?\s*만\s*원", h):
        return 10_000
    if re.search(r"\(\s*백만\s*원\s*\)", h):
        return 1_000_000
    return 1


# ── ③ 원본 읽기 ─────────────────────────────────────────────

@dataclass
class Segment:
    loc: str | None  # "s0:p13" · "시트!B4" · "p.2" · "행 3"
    nums: list[Num]
    text: str = ""  # 원문 줄(엑셀·시트는 '열 머리 | 그 행의 글자')


@dataclass
class Source:
    name: str
    path: str | None = None  # 원본 폴더 기준 상대 경로, 시트면 None
    segments: list[Segment] = field(default_factory=list)
    status: str = "ok"  # ok | unreadable | restricted | missing | ambiguous
    reason: str = ""


_CACHE: dict[tuple[str, float, int], list[Segment]] = {}


def _segments_from_lines(lines: Iterable[tuple[str | None, str]]) -> list[Segment]:
    return [Segment(loc, extract(t, strict=False), unicodedata.normalize("NFC", t)) for loc, t in lines if t and t.strip()]


def _read_hwp_like(path: Path) -> list[Segment]:
    from . import read_hwp as rh

    with open(path, "rb") as f:
        sig = f.read(8)
    lines = rh.read_hwpx(str(path)) if sig.startswith(b"PK") else rh.read_hwp(str(path))
    segs = []
    for sec, p, t in lines:
        segs.append(Segment(f"s{sec}:p{p}", extract(t, strict=False), unicodedata.normalize("NFC", t)))
    return segs


def _read_xlsx(path: Path) -> list[Segment]:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    segs: list[Segment] = []
    try:
        for ws in wb.worksheets:
            rows = []
            for r_idx, row in enumerate(ws.iter_rows(), start=1):
                rows.append([(c_idx, cell.value, getattr(cell, "number_format", "") or "") for c_idx, cell in enumerate(row, start=1) if cell.value is not None])
            segs += _table_segments(ws.title, rows)
    finally:
        wb.close()
    return segs


def _table_segments(title: str, rows: list[list[tuple[int, Any, str]]]) -> list[Segment]:
    """표(엑셀 시트·구글 시트)를 칸마다 Segment로. 칸의 text = '열 머리 | 그 행의 글자들'(항목 확인용)."""
    segs: list[Segment] = []
    mults: dict[int, int] = {}
    headers: dict[int, str] = {}
    for r_idx, cells in enumerate(rows, start=1):
        strs = [(c, unicodedata.normalize("NFC", str(v))) for c, v, _ in cells if isinstance(v, str) and v.strip()]
        if not headers and len(strs) >= 2 and len(strs) >= len(cells) - 1:
            headers = dict(strs)
        row_text = " ".join(t for _, t in strs)
        row_id = " ".join(str(v) for c, v, _ in cells[:3])
        for c_idx, v, fmt in cells:
            loc = f"{title}!{_col_letter(c_idx)}{r_idx}|{row_id}"
            ctx = f"{headers.get(c_idx, '')} | {row_text}"
            if isinstance(v, str):
                hm = header_mult(v)
                if hm > 1 and r_idx <= 5:
                    mults[c_idx] = hm
                nums = extract(v, strict=False, col_mult=mults.get(c_idx, 1))
            elif isinstance(v, (_dt.datetime, _dt.date)):
                nums = [_date_num(v)]
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                nums = _cell_nums(float(v), mults.get(c_idx, 1), fmt)
            else:
                continue
            for n in nums:
                n.pos = -1  # 칸은 행 전체를 맥락으로 봄
            segs.append(Segment(loc, nums, ctx))
    return segs


def _cell_nums(v: float, mult: int, fmt: str) -> list[Num]:
    out = [Num(value=v * mult, kind="num", unit="money" if mult > 1 else None, raw=_fmt(v) + ("(천원)" if mult == 1_000 else "(만원)" if mult == 10_000 else ""), decimals=_decimals(repr(v)) if v != int(v) else 0, mult_applied=mult)]
    if "%" in fmt or (0 < abs(v) <= 1 and v != int(v)):
        out.append(Num(value=v * 100, kind="num", unit="percent", raw=f"{v * 100:g}%", decimals=max(0, _decimals(repr(v)) - 2)))
    if mult > 1:
        out.append(Num(value=v, kind="num", unit=None, raw=_fmt(v), aux=True))
    return out


def _fmt(v: float) -> str:
    return f"{int(v):,}" if v == int(v) else f"{v:,}"


def _date_num(v: _dt.date) -> Num:
    iso = v.strftime("%Y-%m-%d")
    return Num(value=float(v.year * 10000 + v.month * 100 + v.day), kind="date", unit=None, raw=iso, date=iso)


def _col_letter(i: int) -> str:
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _read_pdf(path: Path) -> list[Segment]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    lines = []
    for i, page in enumerate(reader.pages, start=1):
        t = page.extract_text() or ""
        for ln in t.splitlines():
            lines.append((f"p.{i}", ln))
    return _segments_from_lines(lines)


def _read_docx(path: Path) -> list[Segment]:
    from lxml import etree

    with zipfile.ZipFile(path) as z:
        root = etree.fromstring(z.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines = []
    for i, p in enumerate(root.iter("{%s}p" % ns["w"])):
        t = "".join(x.text or "" for x in p.iter("{%s}t" % ns["w"]))
        lines.append((f"문단 {i}", t))
    return _segments_from_lines(lines)


def _read_text(path: Path) -> list[Segment]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", "replace")
    return _segments_from_lines((f"행 {i + 1}", ln) for i, ln in enumerate(text.splitlines()))


_READERS = {
    ".hwp": _read_hwp_like, ".hwpx": _read_hwp_like,
    ".xlsx": _read_xlsx, ".xlsm": _read_xlsx,
    ".pdf": _read_pdf, ".docx": _read_docx,
    ".txt": _read_text, ".md": _read_text, ".csv": _read_text,
}


def read_file(path: Path) -> list[Segment]:
    st = path.stat()
    key = (str(path), st.st_mtime, st.st_size)
    if key not in _CACHE:
        reader = _READERS.get(path.suffix.lower())
        if reader is None:
            raise ValueError(f"읽을 수 없는 형식({path.suffix})")
        _CACHE[key] = reader(path)
    return _CACHE[key]


def is_restricted(rel: str) -> bool:
    parts = [unicodedata.normalize("NFC", p) for p in Path(rel).parts]
    for p in parts:
        if re.match(r"^T1(?:[_\s\-]|$)", p) or re.search(r"[_\s\-]T1(?:[_\s\-.]|$)", p):
            return True
        if "투자계약" in p:
            return True
    return False


def name_key(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower()
    s = re.sub(r"\.(hwpx?|xlsx|xlsm|pdf|docx|txt|md|csv)$", "", s)
    return re.sub(r"[^0-9a-z가-힣]", "", s)


class SourceIndex:
    """원본 폴더의 파일 목록(이름 → 상대 경로). 숨김 파일·임시 파일·한글 백업 파일은 뺀다."""

    def __init__(self, root: Path | None):
        self.root = root.resolve() if root is not None else None
        root = self.root
        self.files: list[tuple[str, str]] = []  # (상대 경로, name_key)
        if root is None:
            return
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                if fn.startswith((".", "~$")) or Path(fn).suffix.lower() not in _READERS:
                    continue
                rel = os.path.relpath(os.path.join(dirpath, fn), root)
                self.files.append((unicodedata.normalize("NFC", rel), name_key(Path(fn).stem)))

    def safe(self, rel: str) -> Path | None:
        if self.root is None:
            return None
        p = (self.root / unicodedata.normalize("NFC", rel)).resolve()
        if self.root not in p.parents or not p.is_file():
            # NFD로 저장된 이름(맥)도 찾아 본다
            want = unicodedata.normalize("NFC", rel)
            for r, _ in self.files:
                if r == want:
                    q = (self.root / r).resolve()
                    if q.is_file() and self.root in q.parents:
                        return q
                    break
            alt = None
            for dirpath, _, filenames in os.walk(self.root):
                for fn in filenames:
                    full = os.path.join(dirpath, fn)
                    if unicodedata.normalize("NFC", os.path.relpath(full, self.root)) == want:
                        alt = Path(full).resolve()
                        break
                if alt:
                    break
            return alt if alt and self.root in alt.parents else None
        return p

    _ALIASES = {"rfp": ("제안요청서", "과업지시서", "과업내용서"), "공고문": ("입찰공고문", "공고문"), "입찰공고문": ("입찰공고문", "공고문")}

    def find(self, name: str) -> list[str]:
        k = name_key(name)
        if k in self._ALIASES:
            for alias in self._ALIASES[k]:
                hits = [r for r, fk in self.files if name_key(alias) in fk]
                if hits:
                    return hits
        if len(k) < 2:
            return []
        exact = [r for r, fk in self.files if fk == k]
        if exact:
            return exact
        return [r for r, fk in self.files if (len(k) >= 4 and k in fk) or (len(fk) >= 4 and fk in k)]


# ── 출처 메모 읽기 ───────────────────────────────────────────

_LOC_RE = re.compile(r"s(\d+)\s*:\s*p(\d+)(?:\s*[~\-]\s*p?(\d+))?")


@dataclass
class CitePart:
    name: str
    locs: list[str]  # s0:p13 꼴(범위는 펼침)
    keys: list[str]  # 시트 행을 고르는 key·ID(employees · G01 · CO-032)


def parse_cite(memo: str) -> list[CitePart]:
    text = unicodedata.normalize("NFC", memo or "").strip()
    text = re.sub(r"^\s*출처\s*[:：]\s*", "", text)
    text = re.split(r"\s*계산\s*[:：]", text)[0]
    parts = [p.strip() for p in re.split(r"\s+·\s+|\s*;\s*|\s*\n\s*", text) if p.strip()]
    out = []
    for part in parts:
        name, rest = part, ""
        m = re.split(r"\s+[—–]\s+|\s+-\s+", part, maxsplit=1)
        if len(m) == 2:
            name, rest = m[0].strip(), m[1].strip()
        else:
            lm = _LOC_RE.search(part)
            if lm:
                name, rest = part[: lm.start()].strip(" ,"), part[lm.start():]
        locs = []
        for lm in _LOC_RE.finditer(rest):
            s, a, b = int(lm.group(1)), int(lm.group(2)), lm.group(3)
            if b and int(b) >= a and int(b) - a <= 50:
                locs += [f"s{s}:p{i}" for i in range(a, int(b) + 1)]
            else:
                locs.append(f"s{s}:p{a}")
        keys = [k for k in re.split(r"[\s,()（）]+", _LOC_RE.sub(" ", rest)) if k and k not in ("근거", "증명서", "값")]
        out.append(CitePart(name=name, locs=locs, keys=keys))
    return out


# ── ④ 대조 ─────────────────────────────────────────────────

BLOCKING = ("단위·세금 차이", "원본에 없음", "규칙 위반")
VERDICTS = ("일치", "위치 밖 일치", "항목 확인", "단위·세금 차이", "원본에 없음", "규칙 위반", "판정 불가")


def _unit_ok(d: Num, s: Num) -> bool:
    if s.unit is None or d.unit is None:
        return True
    if d.unit == s.unit:
        return True
    # 회·회차, 명·인처럼 같은 뜻
    same = [{"count:회", "count:회차"}, {"count:명", "count:인"}, {"count:개", "count:개사", "count:곳"}, {"time"}]
    return any(d.unit in g and s.unit in g for g in same)


def _num_match(d: Num, s: Num) -> bool:
    if d.unit == "year" and s.kind == "date":
        return s.date.startswith(f"{int(d.value):04d}")
    if d.kind == "date" or s.kind == "date":
        if d.kind != "date" or s.kind != "date":
            return False
        return s.date == d.date or (len(d.date) == 7 and s.date.startswith(d.date))
    if not _unit_ok(d, s):
        return False
    if s.value == d.value:
        return True
    if d.decimals and round(s.value, d.decimals) == round(d.value, d.decimals):
        return True
    if d.decimals == 0 and d.unit == "percent" and round(s.value) == d.value:
        return True
    q = d.qual
    if q in ("약", "내외", "가량", "정도"):
        return abs(s.value - d.value) <= abs(d.value) * 0.1
    if q == "이상":
        return s.value >= d.value
    if q == "초과":
        return s.value > d.value
    if q == "이하":
        return s.value <= d.value
    if q == "미만":
        return s.value < d.value
    if q in ("여", "남짓"):
        step = 10 ** max(len(str(int(d.value))) - 1, 0)
        return d.value <= s.value < d.value + step
    return False


def _unit_tax_diff(d: Num, s: Num, context: str) -> str | None:
    if d.kind != "num" or s.kind != "num" or d.value == 0:
        return None
    if d.unit not in ("money", None) or s.unit not in ("money", None):
        return None
    if d.unit is None and s.unit is None:
        return None
    vat_in = re.search(r"(부가세|부가가치세|VAT)\s*(포함|포)", context, re.I)
    vat_out = re.search(r"(부가세|부가가치세|VAT)\s*(별도|제외|미포함)", context, re.I)
    if abs(s.value * 1.1 - d.value) < 1:
        return "OK" if vat_in else f"원본 {s.raw}의 부가세 포함 금액(×1.1)입니다 — 문장에 '부가세 포함'을 밝히거나 원본 값으로"
    if abs(s.value / 1.1 - d.value) < 1:
        return "OK" if vat_out else f"원본 {s.raw}의 부가세 별도 금액(÷1.1)입니다 — 문장에 '부가세 별도'를 밝히거나 원본 값으로"
    for f, label in ((1_000, "천"), (10_000, "만")):
        if abs(s.value * f - d.value) < 1 or abs(s.value - d.value * f) < 1:
            return f"원본 {s.raw}과 {label} 단위만큼 다릅니다(천원·만원 단위 확인)"
    return None


# ── ⑤ 항목 확인 — 문장의 핵심 낱말이 원본 숫자 곁에 있는가 ─────────

_PARTICLES = re.compile(r"(?:으로|에서|까지|부터|이며|이고|은|는|이|가|을|를|의|에|로|와|과|도|만)$")
_STOP = {"기준", "이상", "이하", "미만", "초과", "이내", "총", "전체", "약", "및", "등", "대상", "규모", "현재", "최근", "합계", "연간", "누계", "각각", "예정"}
# 낱말이 너무 일반적이면 그 앞 낱말을 함께 본다
_GENERIC = {"인원", "수", "규모", "금액", "시간", "기간", "횟수", "건수", "비율", "점수", "평균"}
# 숫자 바로 앞이 사업·과정 이름이면(… 활용 교육 24,000,000원) 항목 낱말이 없는 것 — 대조하지 않음
_ACTIVITY = {"교육", "운영", "과정", "사업", "실적", "결과", "프로그램", "용역", "과제", "프로젝트", "위탁", "연수", "특강", "해커톤", "컨설팅"}
_SYNONYMS = [{"수강생", "교육생", "학습자", "참여자", "교육인원", "수강인원"}, {"임직원", "직원", "정규직", "인력"}, {"사업비", "계약금액", "용역비", "사업금액"}]


def _tokens(text: str) -> list[str]:
    out = []
    for t in re.findall(r"[가-힣]{2,}|[A-Za-z]{2,}", text):
        t = _PARTICLES.sub("", t) if re.fullmatch(r"[가-힣]+", t) else t
        if len(t) >= 2 and t not in _STOP:
            out.append(t)
    return out


def head_words(text: str, pos: int) -> list[str]:
    """숫자 앞 같은 마디(쉼표·괄호·쌍점 앞까지)에서 숫자를 꾸미는 낱말. 일반 낱말(인원·금액…)이면 앞 낱말도."""
    if pos < 0:
        return []
    clause = re.split(r"[,(（:：·/;，「」→\[\]]", text[:pos])[-1]
    toks = _tokens(clause)
    if not toks:
        return []
    if toks[-1] in _ACTIVITY:
        return []
    heads = [toks[-1]]
    if toks[-1] in _GENERIC and len(toks) >= 2:
        heads.append(toks[-2])
    return heads


def _word_in(word: str, window: str) -> bool:
    if re.fullmatch(r"[A-Za-z]+", word):
        return word.lower() in window.lower()
    for group in _SYNONYMS:
        if word in group and any(w in window for w in group):
            return True
    grams = {word[i:i + 2] for i in range(len(word) - 1)}
    return any(g in window for g in grams)


def _window(seg: Segment, sn: Num, width: int = 30) -> str:
    if sn.pos < 0 or not seg.text:
        return seg.text
    return seg.text[max(0, sn.pos - width): sn.pos + len(sn.raw) + width]


# ── ⑥ 날짜 · 자격 규칙 ──────────────────────────────────────

_RANGE_RE = re.compile(
    r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*(?:[.\-/월]\s*(?:\d{1,2}\s*(?:\.|일)?)?)?\s*[~∼\-–]\s*(현재|재직\s*중|진행\s*중)|"
    r"((?:19|20)\d{2})\s*[.\-/년]\s*(\d{1,2})\s*(?:[.\-/월]\s*(?:\d{1,2}\s*(?:\.|일)?)?)?\s*[~∼\-–]\s*"
    r"(?:((?:19|20)\d{2})\s*[.\-/년]\s*)?(\d{1,2})?\s*(?:[.\-/월])?"
)


def _ym(y: int, m: int) -> int:
    return y * 12 + (m - 1)


def date_ranges(text: str, as_of: _dt.date) -> list[tuple[int, int]]:
    """'2019. 3. ~ 2025. 12.' · '2025. 4. ~ 10.' · '2021-03 ~ 현재' → (시작, 끝) 월 번호."""
    out = []
    for m in _RANGE_RE.finditer(unicodedata.normalize("NFC", text or "")):
        if m.group(3):  # ~ 현재
            y, mo = int(m.group(1)), int(m.group(2))
            if 1 <= mo <= 12:
                out.append((_ym(y, mo), _ym(as_of.year, as_of.month)))
            continue
        y1, m1 = int(m.group(4)), int(m.group(5))
        if not m.group(7) or not 1 <= m1 <= 12:
            continue
        m2 = int(m.group(7))
        y2 = int(m.group(6)) if m.group(6) else (y1 if m2 >= m1 else y1 + 1)
        if 1 <= m2 <= 12 and _ym(y2, m2) >= _ym(y1, m1):
            out.append((_ym(y1, m1), _ym(y2, m2)))
    return out


def merged_months(ranges: list[tuple[int, int]]) -> int:
    total, cur = 0, None
    for a, b in sorted(ranges):
        if cur and a <= cur[1] + 1:
            cur = (cur[0], max(cur[1], b))
        else:
            if cur:
                total += cur[1] - cur[0] + 1
            cur = (a, b)
    if cur:
        total += cur[1] - cur[0] + 1
    return total


def _date_of(iso: str, end: bool = False) -> _dt.date:
    y, m = int(iso[:4]), int(iso[5:7])
    if len(iso) >= 10:
        return _dt.date(y, m, int(iso[8:10]))
    if end:
        nxt = _dt.date(y + (m == 12), m % 12 + 1, 1)
        return nxt - _dt.timedelta(days=1)
    return _dt.date(y, m, 1)


def _fmt_months(n: int) -> str:
    return f"{n // 12}년 {n % 12}개월" if n % 12 else f"{n // 12}년"


# ── 계산식 ──────────────────────────────────────────────────

def calc_expr(cite: str) -> tuple[str, float] | None:
    m = re.search(r"계산\s*[:：]\s*([^·\n]+)", cite or "")
    if not m:
        return None
    expr = m.group(1).strip()
    norm = expr.replace(",", "").replace("×", "*").replace("x", "*").replace("X", "*").replace("÷", "/").replace("−", "-")
    norm = re.split(r"\s*=", norm)[0]
    if not re.fullmatch(r"[\d.\s+\-*/()]+", norm):
        return None
    import ast
    import operator as op

    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.USub: op.neg}

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](ev(node.operand))
        raise ValueError("식이 아님")

    try:
        return expr, ev(ast.parse(norm, mode="eval"))
    except Exception:
        return None


def _calc_hit(d: Num, r: float) -> bool:
    cands = [r]
    if d.unit == "percent" and abs(r) <= 1.5:
        cands.append(r * 100)
    for c in cands:
        if d.decimals:
            if round(c, d.decimals) == round(d.value, d.decimals):
                return True
        elif round(c) == d.value or abs(c - d.value) < 1e-9:
            return True
    return False


@dataclass
class Item:
    n: int
    where: str
    text: str
    number: str
    cite: str
    verdict: str
    reason: str = ""
    found_in: str = ""
    nearby: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = {"n": self.n, "where": self.where, "text": self.text, "number": self.number, "cite": self.cite, "verdict": self.verdict}
        if self.reason:
            d["reason"] = self.reason
        if self.found_in:
            d["found_in"] = self.found_in
        if self.nearby:
            d["원본의 비슷한 값"] = self.nearby
        return d


class Checker:
    def __init__(self, source_root: Path | None, sheet_rows: dict[str, list[list[Any]]] | None = None, source_map: dict[str, str] | None = None, as_of: _dt.date | None = None):
        self.as_of = as_of or _dt.date.today()
        self.index = SourceIndex(source_root)
        self.sheets = {name_key(k): (k, v) for k, v in (sheet_rows or {}).items()}
        self.source_map = {name_key(k): v for k, v in (source_map or {}).items()}
        self._src_cache: dict[str, list[Source]] = {}
        self.sources_used: dict[str, str] = {}

    # 출처 이름 → 원본(여러 개일 수 있음: 같은 자료명이 시트와 파일 모두에 있을 때는 시트 우선)
    def resolve(self, part: CitePart) -> list[Source]:
        k = name_key(part.name)
        if k in self._src_cache:
            return self._src_cache[k]
        out: list[Source] = []
        sheet = self.sheets.get(k) or next((v for sk, v in self.sheets.items() if sk and (sk in k or k in sk) and min(len(sk), len(k)) >= 4), None)
        if sheet:
            out.append(self._sheet_source(*sheet))
        else:
            rels: list[str] = []
            if k in self.source_map:
                rels = [self.source_map[k]]
            elif self.index.root is not None:
                rels = self.index.find(part.name)
            if self.index.root is None and not rels:
                out.append(Source(part.name, status="missing", reason="원본 폴더(PROPOSAL_SOURCE_ROOT)가 설정되지 않아 파일을 열 수 없음"))
            elif not rels:
                out.append(Source(part.name, status="missing", reason="원본 폴더에서 이 자료명의 파일을 찾지 못함"))
            elif len(rels) > 1:
                out.append(Source(part.name, status="ambiguous", reason="자료명에 맞는 파일이 여러 개: " + ", ".join(rels[:5])))
            else:
                out.append(self._file_source(part.name, rels[0]))
        self._src_cache[k] = out
        return out

    def _file_source(self, name: str, rel: str) -> Source:
        if is_restricted(rel):
            return Source(name, rel, status="restricted", reason="T1·투자계약 원본은 열지 않음 — 회사 현황 값으로 확인")
        path = self.index.safe(rel)
        if path is None:
            return Source(name, rel, status="missing", reason="원본 폴더 안에 이 파일이 없음")
        try:
            segs = read_file(path)
        except Exception as exc:  # 암호·배포용·손상 파일
            return Source(name, rel, status="unreadable", reason=f"파일을 읽지 못함: {str(exc)[:80]}")
        if not any(s.nums for s in segs) and path.suffix.lower() == ".pdf":
            return Source(name, rel, status="unreadable", reason="글자를 뽑을 수 없는 PDF(스캔본일 수 있음)")
        self.sources_used[rel] = "읽음"
        return Source(name, rel, segs)

    def _sheet_source(self, title: str, rows: list[list[Any]]) -> Source:
        table = [[(c, v, "") for c, v in enumerate(list(row or []), start=1) if v not in (None, "")] for row in rows or []]
        segs = _table_segments(title, table)
        self.sources_used[title] = "시트 행"
        return Source(title, None, segs)

    def check_number(self, d: Num, parts: list[CitePart], context: str, heads: list[str] | None = None) -> tuple[str, str, str, list[str]]:
        sources = [(p, s) for p in parts for s in self.resolve(p)]
        readable = [(p, s) for p, s in sources if s.status == "ok"]
        bad = [s for _, s in sources if s.status != "ok"]
        located_any = any(self._located(p, s) is not None for p, s in readable)
        hits_in, hits_out = [], []
        for p, s in readable:
            segs = self._located(p, s)
            if segs is not None:
                hits_in += [(s, g, sn) for g, sn in self._find_all(d, segs)]
            inside = {id(g) for g in segs} if segs is not None else set()
            hits_out += [(s, g, sn) for g, sn in self._find_all(d, s.segments) if id(g) not in inside]
        for hits, verdict in ((hits_in, "일치"), (hits_out, "위치 밖 일치" if located_any else "일치")):
            if not hits:
                continue
            reason = "값은 원본에 있지만 메모의 위치에는 없음 — 위치를 고쳐 주세요" if verdict == "위치 밖 일치" else ""
            s, g, sn = self._pick(d, hits, heads)
            if s is None:  # ⑤ 값은 있지만 곁에 문장의 핵심 낱말이 없음
                s, g, sn = hits[0]
                return "항목 확인", f"값은 원본에 있지만 그 곁에 '{'·'.join(heads or [])}'이(가) 없음 — 다른 항목의 숫자일 수 있음(원본: {_window(g, sn, 20).strip()[:60]})", f"{s.path or s.name} {self._loc_label(g)}", []
            return verdict, reason, f"{s.path or s.name} {self._loc_label(g)}", []
        # ⑥ 경력 연수 — 이력서 기간 합계와 비교
        if d.unit == "duration" and re.search(r"경력|경험|강의|근무|재직|이력|종사", context):
            ranges = [r for _, s in readable if s.path for g in s.segments for r in date_ranges(g.text, self.as_of)]
            if ranges:
                total = merged_months(ranges)
                claim = int(d.value)
                if d.qual in ("이하", "미만") or claim <= total:
                    return "일치", "", f"원본 기간 합계 {_fmt_months(total)}(기준일 {self.as_of}) ≥ {d.raw}", []
                return "규칙 위반", f"원본(이력서)의 기간을 모두 더해도 {_fmt_months(total)}(기준일 {self.as_of}) — {d.raw}보다 짧음", "", []
        # 단위·세금 차이
        for p, s in readable:
            pool = self._located(p, s) or s.segments
            for seg in pool:
                for sn in seg.nums:
                    why = _unit_tax_diff(d, sn, context)
                    if why == "OK":
                        return "일치", "", f"{s.path or s.name} {self._loc_label(seg)} (부가세 기준을 문장에 밝힘, 원본 {sn.raw})", []
                    if why:
                        return "단위·세금 차이", why, f"{s.path or s.name} {self._loc_label(seg)}", []
        if bad and not readable:
            return "판정 불가", "; ".join(dict.fromkeys(s.reason for s in bad)), "", []
        if bad:
            return "판정 불가", "읽은 원본에는 없고, 못 읽은 출처가 있음: " + "; ".join(dict.fromkeys(s.reason for s in bad)), "", []
        return "원본에 없음", "출처 원본 어디에도 이 값이 없음 — 값을 고치거나 [미확보]로", "", self._nearby(d, readable, parts)

    def _pick(self, d: Num, hits: list, heads: list[str] | None):
        """맞는 값 가운데 곁에 핵심 낱말이 있는 것을 고른다. 낱말 대조를 할 수 없는 경우는 첫 번째를 그대로."""
        if not heads or d.kind != "num" or d.unit in ("year", "duration") or d.qual in ("이상", "이하", "미만", "초과"):
            return hits[0]
        checkable = [(s, g, sn) for s, g, sn in hits if re.search(r"[가-힣]{2,}", _window(g, sn))]
        if not checkable:
            return hits[0]
        for s, g, sn in checkable:
            window = _window(g, sn)
            if any(_word_in(h, window) for h in heads):
                return s, g, sn
        return None, None, None

    def source_texts(self, parts: list[CitePart]):
        for p in parts:
            for s in self.resolve(p):
                if s.status == "ok":
                    yield s, s.segments

    @staticmethod
    def _loc_label(seg: Segment) -> str:
        return (seg.loc or "").split("|", 1)[0]

    def _located(self, p: CitePart, s: Source) -> list[Segment] | None:
        if p.locs and s.path and Path(s.path).suffix.lower() in (".hwp", ".hwpx"):
            want = set(p.locs)
            return [g for g in s.segments if g.loc in want]
        if p.keys and s.path is None:
            keys = {name_key(k) for k in p.keys if len(name_key(k)) >= 2}
            rows = set()
            for g in s.segments:
                loc, _, row_id = (g.loc or "").partition("|")
                if keys & {name_key(x) for x in row_id.split()}:
                    rows.add(loc.split("!")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
            if rows:
                return [g for g in s.segments if (g.loc or "").split("|")[0].split("!")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ") in rows]
        return None

    def _find_all(self, d: Num, segs: list[Segment]) -> list[tuple[Segment, Num]]:
        return [(g, sn) for g in segs for sn in g.nums if not sn.aux and _num_match(d, sn)]

    def _nearby(self, d: Num, readable: list[tuple[CitePart, Source]], parts: list[CitePart]) -> list[str]:
        cands: list[tuple[float, str]] = []
        for p, s in readable:
            located = self._located(p, s)
            pool = located or s.segments
            for g in pool:
                for sn in g.nums:
                    if sn.aux or sn.kind != d.kind or (d.unit and sn.unit and not _unit_ok(d, sn)):
                        continue
                    if d.kind == "num" and (d.unit is None or sn.unit is None) and not located:
                        continue
                    if d.value and sn.value:
                        ratio = max(d.value, sn.value) / max(min(d.value, sn.value), 1e-9)
                        cands.append((ratio, sn.raw))
        seen, out = set(), []
        for _, raw in sorted(cands):
            if raw not in seen:
                seen.add(raw)
                out.append(raw)
            if len(out) == 3:
                break
        return out


# ── 초안 읽기 · 실행 ────────────────────────────────────────

_SKIP_PREFIX = ("※", "【", "□", "[미확보]", "[건너뜀]", "↳")


def _cite_for_table(paras: list, memos: dict[int, list[Any]], n: int) -> str:
    if memos.get(n):
        return " · ".join(m.text for m in memos[n])
    if n + 1 < len(paras):
        nxt = (paras[n + 1].text or "").strip()
        m = re.fullmatch(r"\(출처\s*[:：]\s*(.+)\)", nxt)
        if m:
            return m.group(1)
    for k in (n - 1, n - 2):
        if k >= 0 and memos.get(k) and re.match(r"^(?:ㅇ\s*)?[<〈\[]?표\s*\d", (paras[k].text or "").strip()):
            return " · ".join(m.text for m in memos[k])
    return ""


def _inline_cite(text: str) -> tuple[str, str]:
    m = re.search(r"\s*\(출처\s*[:：]\s*([^)]+)\)\s*$", text)
    return (text[: m.start()], m.group(1)) if m else (text, "")


def _parse_as_of(as_of: str | _dt.date | None) -> _dt.date:
    if isinstance(as_of, _dt.date):
        return as_of
    if as_of:
        nums = extract(str(as_of), strict=False)
        d = next((n for n in nums if n.kind == "date"), None)
        if d:
            return _date_of(d.date, end=False)
    return _dt.date.today()


_VALID_WORDS = re.compile(r"보유|유효|취득|인증|등록|확인서")
_EXPIRED_OK = re.compile(r"만료|갱신\s*(?:예정|중|필요)|재발급\s*(?:예정|중)")


def check(draft: Path, source_root: Path | None, sheet_rows=None, source_map=None, only: list[int] | None = None, as_of: str | _dt.date | None = None) -> dict[str, Any]:
    from hwpx import HwpxDocument

    from .editor import _memos_by_paragraph

    t0 = time.perf_counter()
    base = _parse_as_of(as_of)
    doc = HwpxDocument.open(str(draft))
    paras = list(doc.paragraphs)
    memos = _memos_by_paragraph(doc, paras)
    ck = Checker(source_root, sheet_rows, source_map, as_of=base)
    items: list[Item] = []
    want = set(only) if only else None

    def rules(n: int, where: str, text: str, cite: str, parts: list[CitePart], extra_ctx: str = "") -> None:
        """⑥ 문장·표 행 단위 규칙 — 만료 인증, '최근 N년'."""
        short = text.strip()[:80]
        nums = extract(text, strict=False)
        # 만료 인증을 유효로 씀 — 문장에 적힌 '… 까지' 날짜
        if _VALID_WORDS.search(text) and not _EXPIRED_OK.search(text):
            for d in nums:
                if d.kind == "date" and d.pos >= 0 and re.match(r"\s*(?:까지|만료)", text[d.pos + len(d.raw):d.pos + len(d.raw) + 4]):
                    if _date_of(d.date, end=True) < base:
                        items.append(Item(n, where, short, d.raw, cite, "규칙 위반", f"유효기간 {d.date}이 기준일 {base}보다 앞 — 만료된 것을 유효로 씀(갱신 여부 확인 후 '만료'·'갱신 예정'으로)"))
            # 출처 원본의 유효기간
            if parts and re.search(r"보유|유효", text):
                for s_, segs in ck.source_texts(parts):
                    ends = [x.date for g in segs if re.search(r"유효|만료", g.text) for x in g.nums if x.kind == "date"]
                    if ends:
                        last = max(ends)
                        if _date_of(last, end=True) < base and not any(x.kind == "date" and x.date == last for x in nums):
                            items.append(Item(n, where, short, "유효기간", cite, "규칙 위반", f"출처 원본의 유효기간 {last}이 기준일 {base}보다 앞 — 만료된 것을 보유·유효로 씀", f"{s_.path or s_.name}"))
        # '최근 N년' 실적 — 끝난 달이 기준일에서 N년 안인지
        m = re.search(r"최근\s*(\d{1,2})\s*년", extra_ctx + " " + text)
        if m:
            years = int(m.group(1))
            cutoff = _dt.date(base.year - years, base.month, min(base.day, 28))
            ranges = date_ranges(text, base)
            if ranges:
                end_ym = max(b for _, b in ranges)
                end = _date_of(f"{end_ym // 12:04d}-{end_ym % 12 + 1:02d}", end=True)
            else:
                dates = [x.date for x in nums if x.kind == "date"]
                end = _date_of(max(dates), end=True) if dates else None
            if end and end < cutoff:
                items.append(Item(n, where, short, f"{end:%Y-%m}", cite, "규칙 위반", f"끝난 때 {end:%Y-%m}이 기준일 {base}의 최근 {years}년({cutoff} 이후) 밖 — 요건 실적으로 쓸 수 없음"))

    def run(n: int, where: str, text: str, cite: str, context: str, col_mult: int = 1, strict: bool = True, heads_hint: list[str] | None = None, extra_ctx: str = "", do_rules: bool = True) -> None:
        nums = extract(text, strict=strict, col_mult=col_mult)
        short = text.strip()[:80]
        parts = parse_cite(cite) if cite.strip() else []
        if do_rules:
            rules(n, where, text, cite, parts, extra_ctx)
        if not nums:
            return
        if not cite.strip():
            for d in nums:
                items.append(Item(n, where, short, d.raw, "", "판정 불가", "출처 메모가 없는 숫자"))
            return
        calc = calc_expr(cite)
        calc_failed = bool(re.search(r"계산\s*[:：]", cite)) and calc is None
        confirmed = bool(re.search(r"확인\s*(?:\d|완료)", cite)) and "확인 전" not in cite
        calc_used = False
        for d in nums:
            if calc and d.kind == "num" and _calc_hit(d, calc[1]):
                calc_used = True
                items.append(Item(n, where, short, d.raw, cite, "일치", "", f"계산 {calc[0]} = {calc[1]:g}"))
                continue
            heads = heads_hint if heads_hint is not None else head_words(text, d.pos)
            verdict, reason, found, near = ck.check_number(d, parts, context, heads)
            if calc_failed and verdict == "원본에 없음":
                verdict, reason = "판정 불가", "계산식을 읽지 못함 — '계산: 595/620'처럼 숫자와 + − × ÷ ( )만 써 주세요"
            elif confirmed and verdict in BLOCKING:
                verdict, reason = "판정 불가", "원본과 다르지만 담당자가 확인한 값 — 회사 현황에 확정값으로 올리면 다음부터 일치로 나옴"
            items.append(Item(n, where, short, d.raw, cite, verdict, reason, found, near))
        if calc:
            if not calc_used:
                items.append(Item(n, where, short, f"계산: {calc[0]}", cite, "규칙 위반", f"메모의 계산 결과 {calc[1]:,.4g}" + (f"(={calc[1] * 100:.2f}%)" if abs(calc[1]) <= 1.5 else "") + "가 문장의 숫자와 다름 — 식이나 숫자를 고쳐 주세요"))
            # 식의 숫자도 원본과 대조(작은 정수는 어디에나 있어 2자리 이상만)
            for x in dict.fromkeys(re.findall(r"\d[\d,]*(?:\.\d+)?", calc[0])):
                v = _to_float(x)
                if v < 10 and "." not in x:
                    continue
                op_num = Num(value=v, kind="num", unit=None, raw=x, decimals=_decimals(x))
                verdict, reason, found, near = ck.check_number(op_num, parts, context, [])
                if verdict != "일치":
                    items.append(Item(n, where, short, f"{x}(계산식)", cite, verdict, reason or "계산식의 숫자", found, near))

    for n, p in enumerate(paras):
        if want is not None and n not in want:
            continue
        if p.tables:
            cite = _cite_for_table(paras, memos, n)
            caption = next(((paras[k].text or "") for k in (n - 1, n - 2) if k >= 0 and re.match(r"^(?:ㅇ\s*)?[<〈\[]?표\s*\d", (paras[k].text or "").strip())), "")
            for ti, tbl in enumerate(p.tables):
                header = [tbl.cell(0, c).text or "" for c in range(tbl.column_count)]
                mults = [header_mult(h) for h in header]
                id_cols = {c for c, h in enumerate(header) if re.fullmatch(r"\s*(?:번호|No\.?|순번|연번|NO|#|구분|항목)\s*", h or "")}
                for r in range(1, tbl.row_count):
                    row_cells = [tbl.cell(r, c).text or "" for c in range(tbl.column_count)]
                    row_head = row_cells[0]
                    # 행 단위 규칙(최근 N년 · 만료)은 행 전체 글자로 한 번
                    rules(n, f"표 {r + 1}행", " | ".join(row_cells), cite, parse_cite(cite) if cite else [], caption + " " + " ".join(header))
                    for c in range(tbl.column_count):
                        if c in id_cols:
                            continue
                        cell = row_cells[c]
                        ctx = f"{header[c]} {row_head} {cell}"
                        # 표 칸은 단위가 머리글에 있어 숫자만 적는 일이 많으므로 단위 없는 정수도 본다
                        heads = _tokens(re.split(r"[(（]", header[c])[0])[-1:] or None
                        run(n, f"표 {r + 1}행 {c + 1}열", cell, cite, ctx, mults[c], strict=False, heads_hint=heads, do_rules=False)
            continue
        text = (p.text or "").strip()
        if n == 0 and not memos.get(n):
            continue  # 문서 제목
        if not text or text.startswith(_SKIP_PREFIX) or re.fullmatch(r"\(출처\s*[:：].+\)", text):
            continue
        cite = " · ".join(m.text for m in memos.get(n, []))
        body, inline = _inline_cite(text)
        cite = cite or inline
        run(n, "문단", body, cite, body)

    counts = {v: 0 for v in VERDICTS}
    for it in items:
        counts[it.verdict] += 1
    blocked = sum(counts[v] for v in BLOCKING)
    order = {"원본에 없음": 0, "규칙 위반": 1, "단위·세금 차이": 2, "판정 불가": 3, "항목 확인": 4, "위치 밖 일치": 5}
    listed = sorted((it for it in items if it.verdict != "일치"), key=lambda it: (order[it.verdict], it.n))
    return {
        "checked_numbers": len(items),
        "counts": counts,
        "blocked": blocked,
        "ok_to_upload": blocked == 0,
        "as_of": str(base),
        "items": [it.as_dict() for it in listed],
        "sources": ck.sources_used,
        "source_folder_set": source_root is not None,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }
