"""PDF table extraction, kept free of Apify so it can be tested on its own."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field

import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

STRATEGIES = {
    # ruled tables: cells drawn with lines
    "lines": {"vertical_strategy": "lines", "horizontal_strategy": "lines"},
    # tables without borders: columns found from aligned text
    "text": {"vertical_strategy": "text", "horizontal_strategy": "text", "snap_tolerance": 3, "join_tolerance": 3,
             "min_words_vertical": 2, "min_words_horizontal": 1},
}


@dataclass
class Table:
    page: int
    index: int
    rows: list[list[str]]
    strategy: str

    @property
    def n_rows(self) -> int:
        return len(self.rows)

    @property
    def n_cols(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass
class Result:
    pages: int
    tables: list[Table] = field(default_factory=list)


def parse_pages(spec: str | None, total: int) -> list[int]:
    """'1-3,5' -> [1, 2, 3, 5] (1-based), limited to the document; empty or None means every page."""
    if not spec or not spec.strip():
        return list(range(1, total + 1))
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            pages.update(range(min(a, b), max(a, b) + 1))
        elif part.isdigit():
            pages.add(int(part))
        else:
            raise ValueError(f"cannot read page range {part!r}; use e.g. 1-3,5")
    return [p for p in sorted(pages) if 1 <= p <= total]


def clean(cell) -> str:
    if cell is None:
        return ""
    return re.sub(r"[ \t]*\n[ \t]*", " ", str(cell)).strip()


def tidy(rows: list[list]) -> list[list[str]]:
    """Clean cells, pad rows to equal width, drop empty rows and columns."""
    rows = [[clean(c) for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [j for j in range(width) if any(r[j] for r in rows)]
    return [[r[j] for j in keep] for r in rows]


def extract(data: bytes, pages: str | None = None, strategy: str = "auto", min_rows: int = 2,
            password: str | None = None) -> Result:
    """Extracts tables from a PDF. strategy: 'lines', 'text' or 'auto' (lines first, text if a page has none)."""
    with pdfplumber.open(io.BytesIO(data), password=password or None) as pdf:
        total = len(pdf.pages)
        result = Result(pages=0)
        for p in parse_pages(pages, total):
            page = pdf.pages[p - 1]
            result.pages += 1
            tried = ["lines", "text"] if strategy == "auto" else [strategy]
            for s in tried:
                found = [tidy(t) for t in page.extract_tables(STRATEGIES[s])]
                found = [t for t in found if len(t) >= min_rows and max(len(r) for r in t) >= 2]
                if found:
                    for t in found:
                        result.tables.append(Table(page=p, index=len(result.tables) + 1, rows=t, strategy=s))
                    break
        return result


def to_xlsx(tables: list[Table], header_row: bool = True) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1E3A5F")
    for t in tables:
        ws = wb.create_sheet(f"p{t.page}-t{t.index}"[:31])
        for r in t.rows:
            ws.append([number(c) for c in r])
        if header_row and t.rows:
            for c in ws[1]:
                c.font, c.fill = head_font, head_fill
        for j in range(1, t.n_cols + 1):
            width = max((len(str(r[j - 1])) for r in t.rows if j - 1 < len(r)), default=8)
            ws.column_dimensions[get_column_letter(j)].width = min(60, max(8, width + 2))
    if not wb.sheetnames:
        wb.create_sheet("no tables found")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_csv(table: Table) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(table.rows)
    return buf.getvalue()


NUM = re.compile(r"^\(?-?[$€£₹]?\s?\d{1,3}(,\d{3})*(\.\d+)?\)?%?$|^\(?-?[$€£₹]?\s?\d+(\.\d+)?\)?%?$")


def number(cell: str):
    """Turns '1,234.50', '$12', '(45.00)' and '12%' into numbers so Excel can add them; leaves other text alone."""
    s = cell.strip()
    if not s or not NUM.match(s):
        return cell
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
    pct = s.endswith("%")
    digits = re.sub(r"[^\d.]", "", s)
    if not digits or digits.count(".") > 1:
        return cell
    v = float(digits)
    if pct:
        v /= 100
    return -v if neg else (int(v) if v.is_integer() and "." not in digits else v)
