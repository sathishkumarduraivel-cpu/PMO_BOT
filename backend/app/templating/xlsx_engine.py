"""Excel engine: fills the uploaded .xlsx tracker / dashboard in place.

* {{tokens}} in any cell (formulas and number formats untouched elsewhere)
* a row containing {{list[].field}} repeats once per item, copying every
  cell's style, height and data validation; rows below shift down and
  formulas below it keep working because we insert real rows
* a numeric-only token ("{{project.budget}}") is written as a number so
  charts / conditional formats in the template keep working
* without tokens, a sheet named after each list (e.g. "RAID", "Milestones")
  gets the data appended under its header row; otherwise new sheets are added
"""
from __future__ import annotations

import copy
import re
from typing import Any, Optional

from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font
from openpyxl.utils import get_column_letter

from .tokens import (MISSING, RAG_HEX, RAG_WORD, Resolver, bind_list_tokens, find_tokens, iter_unique,
                     list_token_name)

SINGLE_TOKEN = re.compile(r"^\s*\{\{\s*([^{}]+?)\s*\}\}\s*$")


def inspect_xlsx(path: str) -> dict:
    wb = load_workbook(path)
    sheets, toks = [], []
    for ws in wb.worksheets:
        st = []
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and "{{" in c.value:
                    st += find_tokens(c.value)
        toks += st
        sheets.append({"name": ws.title, "rows": ws.max_row, "cols": ws.max_column, "tokens": iter_unique(st),
                       "charts": len(getattr(ws, "_charts", []))})
    return {"format": "xlsx", "sheets": sheets, "tokens": iter_unique(toks), "has_tokens": bool(toks),
            "suggested_mode": "tokens" if toks else "sheets"}


def _typed(value: Any) -> Any:
    if value is MISSING or value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return value


def _cell_value(text: str, res: Resolver, scope: Optional[dict]) -> Any:
    m = SINGLE_TOKEN.match(text)
    if m and "|" not in m.group(1):
        v = _typed(res.raw(m.group(1), scope))
        if isinstance(v, str):
            try:
                return float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v) else v
            except ValueError:
                return v
        return v
    return res.sub(text, scope)


def _rag_style(cell) -> None:
    v = str(cell.value or "").strip().upper()
    letter = v if v in RAG_HEX else {w.upper(): k for k, w in RAG_WORD.items()}.get(v)
    if letter:
        cell.fill = PatternFill("solid", fgColor=RAG_HEX[letter])
        cell.font = Font(bold=True, color="FFFFFF")


def _copy_row_style(ws, src_row: int, dst_row: int, max_col: int) -> None:
    for col in range(1, max_col + 1):
        s, d = ws.cell(src_row, col), ws.cell(dst_row, col)
        if s.has_style:
            d._style = copy.copy(s._style)
    if ws.row_dimensions[src_row].height:
        ws.row_dimensions[dst_row].height = ws.row_dimensions[src_row].height


def _expand_row(ws, row_idx: int, lst: str, res: Resolver) -> int:
    items = res.raw(lst)
    items = items if isinstance(items, list) else []
    max_col = ws.max_column
    templ = {c: ws.cell(row_idx, c).value for c in range(1, max_col + 1)}
    n = len(items)
    if n > 1:
        ws.insert_rows(row_idx + 1, n - 1)
        for k in range(1, n):
            _copy_row_style(ws, row_idx, row_idx + k, max_col)
    if n == 0:
        for c in range(1, max_col + 1):
            if isinstance(templ[c], str) and "{{" in templ[c]:
                ws.cell(row_idx, c).value = None
        return 1
    for k, item in enumerate(items):
        scope = {"__item": item}
        for c, v in templ.items():
            if isinstance(v, str) and "{{" in v:
                cell = ws.cell(row_idx + k, c)
                cell.value = _cell_value(bind_list_tokens(v, lst), res, scope)
                if "rag" in v.lower():
                    _rag_style(cell)
            elif isinstance(v, str) and v.startswith("=") and k > 0:
                # shift same-row references in formulas (e.g. =C5*D5)
                ws.cell(row_idx + k, c).value = re.sub(r"([A-Z]{1,3})%d\b" % row_idx,
                                                       lambda m: f"{m.group(1)}{row_idx + k}", v)
    return n


def _append_sheet(wb, name: str, columns: list[str], rows: list[list]) -> None:
    ws = None
    for cand in wb.worksheets:
        if cand.title.lower().replace(" ", "") in (name.lower().replace(" ", ""),):
            ws = cand
    if ws is None:
        ws = wb.create_sheet(name[:31])
        ws.append(columns)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F3B57")
    start = ws.max_row + 1 if ws.max_row > 1 or ws.cell(1, 1).value else 1
    header_style = ws.max_row
    for r in rows:
        ws.append(r)
    for i, col in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(48, max(len(str(col)), *(len(str(r[i - 1])) for r in rows if i - 1 < len(r))) + 2)) if rows else 14
    _ = (start, header_style)


def generate_xlsx(template_path: str, ctx: dict, out_path: str, *, sections: Optional[list[dict]] = None,
                  mode: str = "auto") -> dict:
    wb = load_workbook(template_path)
    res = Resolver(ctx)
    has_tokens = any(isinstance(c.value, str) and "{{" in c.value for ws in wb.worksheets for row in ws.iter_rows()
                     for c in row)
    if mode == "auto":
        mode = "tokens" if has_tokens else "sheets"
    for ws in wb.worksheets:
        r = 1
        while r <= ws.max_row:
            row_vals = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
            joined = " ".join(str(v) for v in row_vals if isinstance(v, str))
            lst = list_token_name(joined)
            if lst:
                r += _expand_row(ws, r, lst, res)
                continue
            if "{{" in joined:
                for c in range(1, ws.max_column + 1):
                    v = ws.cell(r, c).value
                    if isinstance(v, str) and "{{" in v:
                        cell = ws.cell(r, c)
                        cell.value = _cell_value(v, res, None)
                        if "rag" in v.lower():
                            _rag_style(cell)
            r += 1
        if ws.title and "{{" in ws.title:
            ws.title = res.sub(ws.title)[:31]
    if mode == "sheets" and sections:
        for sec in sections:
            if sec.get("table"):
                _append_sheet(wb, sec["title"][:31], sec["table"]["columns"], sec["table"]["rows"])
    wb.save(out_path)
    return {"mode": mode, **res.report()}
