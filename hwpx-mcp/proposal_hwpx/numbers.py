"""check_numbers — 초안 속 숫자를 출처 원본과 규칙으로 대조한다(LLM 판단 없음).

흐름
  ① 숫자 뽑기(정규식)  ② 같은 꼴로 바꾸기(억·만·천원·날짜·%)  ③ 출처 메모로 원본 찾기
  ④ 대조해 다섯 가지로 판정 — 일치 · 위치 밖 일치 · 단위·세금 차이(차단) · 원본에 없음(차단) · 판정 불가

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
        out.append(Num(value=float(y * 10000 + mo * 100 + (int(d) if d else 0)), kind="date", unit=None, raw=m.group(0).strip(), date=iso))
        _blank(*m.span())
    masked = "".join(mask)
    for m in _MONEY_COMPOUND_RE.finditer(masked):
        if m.group(2) is None and m.group(3) is None:
            continue  # "1.24억원"은 아래 일반 규칙이 처리
        v = _to_float(m.group(1)) * 1e8 + (_to_float(m.group(2)) * 1e4 if m.group(2) else 0) + (_to_float(m.group(3)) if m.group(3) else 0)
        out.append(Num(value=v, kind="num", unit="money", raw=m.group(0).strip()))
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
        out.append(Num(value=v, kind="num", unit=unit_cls, raw=m.group(0).strip(), decimals=_decimals(num) if not mag else 0, qual=qual, mult_applied=mult))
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


@dataclass
class Source:
    name: str
    path: str | None = None  # 원본 폴더 기준 상대 경로, 시트면 None
    segments: list[Segment] = field(default_factory=list)
    status: str = "ok"  # ok | unreadable | restricted | missing | ambiguous
    reason: str = ""


_CACHE: dict[tuple[str, float, int], list[Segment]] = {}


def _segments_from_lines(lines: Iterable[tuple[str | None, str]]) -> list[Segment]:
    return [Segment(loc, extract(t, strict=False)) for loc, t in lines if t and t.strip()]


def _read_hwp_like(path: Path) -> list[Segment]:
    from . import read_hwp as rh

    with open(path, "rb") as f:
        sig = f.read(8)
    lines = rh.read_hwpx(str(path)) if sig.startswith(b"PK") else rh.read_hwp(str(path))
    segs = []
    for sec, p, t in lines:
        segs.append(Segment(f"s{sec}:p{p}", extract(t, strict=False)))
    return segs


def _read_xlsx(path: Path) -> list[Segment]:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    segs: list[Segment] = []
    try:
        for ws in wb.worksheets:
            mults: dict[int, int] = {}
            for r_idx, row in enumerate(ws.iter_rows(), start=1):
                for c_idx, cell in enumerate(row, start=1):
                    v = cell.value
                    if v is None:
                        continue
                    loc = f"{ws.title}!{_col_letter(c_idx)}{r_idx}"
                    if isinstance(v, str):
                        hm = header_mult(v)
                        if hm > 1:
                            mults[c_idx] = hm
                        segs.append(Segment(loc, extract(v, strict=False, col_mult=mults.get(c_idx, 1))))
                    elif isinstance(v, (_dt.datetime, _dt.date)):
                        segs.append(Segment(loc, [_date_num(v)]))
                    elif isinstance(v, (int, float)) and not isinstance(v, bool):
                        segs.append(Segment(loc, _cell_nums(float(v), mults.get(c_idx, 1), getattr(cell, "number_format", "") or "")))
    finally:
        wb.close()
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

BLOCKING = ("단위·세금 차이", "원본에 없음")
VERDICTS = ("일치", "위치 밖 일치", "단위·세금 차이", "원본에 없음", "판정 불가")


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
    def __init__(self, source_root: Path | None, sheet_rows: dict[str, list[list[Any]]] | None = None, source_map: dict[str, str] | None = None):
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
        segs: list[Segment] = []
        mults: dict[int, int] = {}
        for r, row in enumerate(rows or [], start=1):
            row = list(row or [])
            row_id = " ".join(str(c) for c in row[:3] if c not in (None, ""))
            for c, v in enumerate(row, start=1):
                if v in (None, ""):
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    nums = _cell_nums(float(v), mults.get(c, 1), "")
                else:
                    sv = str(v)
                    hm = header_mult(sv)
                    if hm > 1 and r <= 5:
                        mults[c] = hm
                    nums = extract(sv, strict=False, col_mult=mults.get(c, 1))
                segs.append(Segment(f"{title}!{_col_letter(c)}{r}|{row_id}", nums))
        self.sources_used[title] = "시트 행"
        return Source(title, None, segs)

    def check_number(self, d: Num, parts: list[CitePart], context: str) -> tuple[str, str, str, list[str]]:
        sources = [(p, s) for p in parts for s in self.resolve(p)]
        readable = [(p, s) for p, s in sources if s.status == "ok"]
        bad = [s for _, s in sources if s.status != "ok"]
        located_any = False
        # 1) 위치 안에서 찾기
        for p, s in readable:
            segs = self._located(p, s)
            if segs is not None:
                located_any = True
                hit = self._find(d, segs)
                if hit:
                    return "일치", "", f"{s.path or s.name} {hit}", []
        # 2) 원본 전체에서 찾기
        for p, s in readable:
            hit = self._find(d, s.segments)
            if hit:
                if located_any or self._located(p, s) is not None:
                    return "위치 밖 일치", "값은 원본에 있지만 메모의 위치에는 없음 — 위치를 고쳐 주세요", f"{s.path or s.name} {hit}", []
                return "일치", "", f"{s.path or s.name} {hit}", []
        # 3) 단위·세금 차이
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

    def _find(self, d: Num, segs: list[Segment]) -> str | None:
        for g in segs:
            for sn in g.nums:
                if not sn.aux and _num_match(d, sn):
                    return self._loc_label(g)
        return None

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


def check(draft: Path, source_root: Path | None, sheet_rows=None, source_map=None, only: list[int] | None = None) -> dict[str, Any]:
    from hwpx import HwpxDocument

    from .editor import _memos_by_paragraph

    t0 = time.perf_counter()
    doc = HwpxDocument.open(str(draft))
    paras = list(doc.paragraphs)
    memos = _memos_by_paragraph(doc, paras)
    ck = Checker(source_root, sheet_rows, source_map)
    items: list[Item] = []
    want = set(only) if only else None

    def run(n: int, where: str, text: str, cite: str, context: str, col_mult: int = 1, strict: bool = True) -> None:
        nums = extract(text, strict=strict, col_mult=col_mult)
        if not nums:
            return
        short = text.strip()[:80]
        if not cite.strip():
            for d in nums:
                items.append(Item(n, where, short, d.raw, "", "판정 불가", "출처 메모가 없는 숫자"))
            return
        parts = parse_cite(cite)
        calc = bool(re.search(r"계산\s*[:：]", cite))
        confirmed = bool(re.search(r"확인\s*(?:\d|완료)", cite)) and "확인 전" not in cite
        for d in nums:
            verdict, reason, found, near = ck.check_number(d, parts, context)
            if calc and verdict == "원본에 없음":
                verdict, reason = "판정 불가", "계산값 — 식 검증은 다음 단계(2차)에서. 식의 숫자는 각각 원본과 대조함"
            elif confirmed and verdict in BLOCKING:
                verdict, reason = "판정 불가", "원본과 다르지만 담당자가 확인한 값 — 회사 현황에 확정값으로 올리면 다음부터 일치로 나옴"
            items.append(Item(n, where, short, d.raw, cite, verdict, reason, found, near))

    for n, p in enumerate(paras):
        if want is not None and n not in want:
            continue
        if p.tables:
            cite = _cite_for_table(paras, memos, n)
            for ti, tbl in enumerate(p.tables):
                header = [tbl.cell(0, c).text or "" for c in range(tbl.column_count)]
                mults = [header_mult(h) for h in header]
                id_cols = {c for c, h in enumerate(header) if re.fullmatch(r"\s*(?:번호|No\.?|순번|연번|NO|#|구분|항목)\s*", h or "")}
                for r in range(1, tbl.row_count):
                    row_head = tbl.cell(r, 0).text or ""
                    for c in range(tbl.column_count):
                        if c in id_cols:
                            continue
                        cell = tbl.cell(r, c).text or ""
                        ctx = f"{header[c]} {row_head} {cell}"
                        # 표 칸은 단위가 머리글에 있어 숫자만 적는 일이 많으므로 단위 없는 정수도 본다
                        run(n, f"표 {r + 1}행 {c + 1}열", cell, cite, ctx, mults[c], strict=False)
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
    order = {"원본에 없음": 0, "단위·세금 차이": 1, "판정 불가": 2, "위치 밖 일치": 3}
    listed = sorted((it for it in items if it.verdict != "일치"), key=lambda it: (order[it.verdict], it.n))
    return {
        "checked_numbers": len(items),
        "counts": counts,
        "blocked": blocked,
        "ok_to_upload": blocked == 0,
        "items": [it.as_dict() for it in listed],
        "sources": ck.sources_used,
        "source_folder_set": source_root is not None,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }
