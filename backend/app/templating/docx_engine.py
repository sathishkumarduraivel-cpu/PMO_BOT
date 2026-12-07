"""Word engine: fills the uploaded .docx in place (body, tables, headers, footers).

Same token language as PowerPoint.  If the template has no tokens, the
engine appends a standard report into the template body using the
template's own named styles (Heading 1/2, List Bullet, the table style
of the first table it finds), so the output still looks like the template.
"""
from __future__ import annotations

import copy
from typing import Optional

from docx import Document
from docx.oxml.ns import qn
from docx.shared import RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph

from .tokens import (RAG_HEX, RAG_WORD, TOKEN_RE, Resolver, bind_list_tokens, find_tokens, iter_unique,
                     list_token_name, replace_in_runs)


def _all_containers(doc):
    yield doc
    for section in doc.sections:
        for part in (section.header, section.footer, section.first_page_header, section.first_page_footer):
            try:
                yield part
            except Exception:  # pragma: no cover
                continue


def _iter_paragraphs(container):
    for p in container.paragraphs:
        yield p
    for t in container.tables:
        for row in t.rows:
            for cell in row.cells:
                yield from _iter_paragraphs(cell)


def _text_of(container) -> str:
    return "\n".join(p.text for p in _iter_paragraphs(container))


def inspect_docx(path: str) -> dict:
    doc = Document(path)
    text = "\n".join(_text_of(c) for c in _all_containers(doc))
    toks = iter_unique(find_tokens(text))
    styles = [s.name for s in doc.styles if s.type == 1][:60]
    return {"format": "docx", "tokens": toks, "has_tokens": bool(toks), "paragraphs": len(doc.paragraphs),
            "tables": len(doc.tables), "styles": styles, "suggested_mode": "tokens" if toks else "append",
            "preview": text[:600]}


def _rag_shade(cell) -> None:
    t = cell.text.strip().upper()
    letter = t if t in RAG_HEX else {v.upper(): k for k, v in RAG_WORD.items()}.get(t)
    if not letter:
        return
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = tcPr.makeelement(qn("w:shd"), {})
        tcPr.append(shd)
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), RAG_HEX[letter])
    for p in cell.paragraphs:
        for r in p.runs:
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            r.font.bold = True


def _fill_paragraph(p: Paragraph, res: Resolver, scope: Optional[dict]) -> None:
    text = p.text
    if "{{" not in text:
        return
    lst = list_token_name(text)
    toks = find_tokens(text)
    if lst:
        items = res.raw(lst, scope)
        items = items if isinstance(items, list) else []
        anchor = p._p
        for it in items:
            new = copy.deepcopy(p._p)
            anchor.addnext(new)
            anchor = new
            para = Paragraph(new, p._parent)
            for r in para.runs:
                r.text = bind_list_tokens(r.text, lst)
            replace_in_runs(list(para.runs), lambda e, it=it: res.text(e, {**(scope or {}), "__item": it}))
        p._p.getparent().remove(p._p)
        return
    if len(toks) == 1:
        val = res.raw(toks[0], scope)
        if isinstance(val, (list, tuple)):
            anchor = p._p
            for v in val:
                label = v if not isinstance(v, dict) else (v.get("title") or v.get("name") or str(v))
                new = copy.deepcopy(p._p)
                anchor.addnext(new)
                anchor = new
                replace_in_runs(list(Paragraph(new, p._parent).runs), lambda e, lb=label: str(lb))
            p._p.getparent().remove(p._p)
            return
    replace_in_runs(list(p.runs), lambda e: res.text(e, scope))


def _fill_table(t: Table, res: Resolver, scope: Optional[dict]) -> None:
    for row in list(t.rows):
        row_text = " ".join(c.text for c in row.cells)
        lst = list_token_name(row_text)
        if lst:
            items = res.raw(lst, scope)
            items = items if isinstance(items, list) else []
            anchor = row._tr
            for it in items:
                new_tr = copy.deepcopy(row._tr)
                anchor.addnext(new_tr)
                anchor = new_tr
                from docx.table import _Row
                new_row = _Row(new_tr, t)
                item_scope = {**(scope or {}), "__item": it}
                for cell in new_row.cells:
                    had_rag = "rag" in cell.text.lower()
                    for p in cell.paragraphs:
                        for r in p.runs:
                            r.text = bind_list_tokens(r.text, lst)
                        replace_in_runs(list(p.runs), lambda e: res.text(e, item_scope))
                    if had_rag:
                        _rag_shade(cell)
            row._tr.getparent().remove(row._tr)
        elif "{{" in row_text:
            for cell in row.cells:
                had_rag = "rag" in cell.text.lower()
                for p in list(cell.paragraphs):
                    _fill_paragraph(p, res, scope)
                for inner in cell.tables:
                    _fill_table(inner, res, scope)
                if had_rag:
                    _rag_shade(cell)


def fill_container(container, res: Resolver) -> None:
    for t in list(container.tables):
        _fill_table(t, res, None)
    for p in list(container.paragraphs):
        _fill_paragraph(p, res, None)


def _style_or(doc, name: str, fallback: Optional[str] = None):
    try:
        return doc.styles[name]
    except KeyError:
        return doc.styles[fallback] if fallback else None


def append_report(doc, sections: list[dict]) -> None:
    """Template has no tokens: write the standard storyline with the template's own styles."""
    table_style = doc.tables[0].style if doc.tables else _style_or(doc, "Table Grid")
    for sec in sections:
        if sec["role"] == "title":
            doc.add_paragraph(sec["title"], style=_style_or(doc, "Title", "Heading 1"))
            if sec.get("subtitle"):
                doc.add_paragraph(sec["subtitle"], style=_style_or(doc, "Subtitle", "Normal"))
            continue
        doc.add_paragraph(sec["title"], style=_style_or(doc, "Heading 1"))
        for b in sec.get("body") or []:
            doc.add_paragraph(str(b), style=_style_or(doc, "List Bullet", "Normal"))
        T = sec.get("table")
        if T:
            t = doc.add_table(rows=1, cols=len(T["columns"]))
            if table_style is not None:
                t.style = table_style
            for i, c in enumerate(T["columns"]):
                t.rows[0].cells[i].text = str(c)
            for r in T["rows"]:
                cells = t.add_row().cells
                for i in range(len(T["columns"])):
                    cells[i].text = "" if i >= len(r) else str(r[i])
                for ci in T.get("rag_cols", ()):
                    _rag_shade(cells[ci])
            doc.add_paragraph()


def generate_docx(template_path: str, ctx: dict, out_path: str, *, sections: Optional[list[dict]] = None,
                  mode: str = "auto") -> dict:
    doc = Document(template_path)
    res = Resolver(ctx)
    has_tokens = any(TOKEN_RE.search(_text_of(c)) for c in _all_containers(doc))
    if mode == "auto":
        mode = "tokens" if has_tokens else "append"
    for c in _all_containers(doc):
        fill_container(c, res)
    if mode == "append" and sections:
        append_report(doc, sections)
    doc.save(out_path)
    return {"mode": mode, **res.report()}
