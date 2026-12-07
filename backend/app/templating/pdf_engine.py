"""PDF engine.

PDF templates come in two shapes and both are supported:

* Fillable forms (AcroForm): a field named like a token path
  ("project.name", "kpi.burn_rate") or whose default value is "{{...}}" is filled.
* Branded stationery (letterhead / cover / page frame): the template pages are
  used as the background and the report is typeset on top with reportlab, so
  logos, colours and footers come straight from the uploaded PDF.

For pixel-perfect PDFs of Office templates, generate the PPTX/DOCX/XLSX and
ask for output_format="pdf" (LibreOffice converts it).
"""
from __future__ import annotations

import io
from typing import Optional

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .tokens import RAG_HEX, RAG_WORD, TOKEN_RE, Resolver, find_tokens, iter_unique


def inspect_pdf(path: str) -> dict:
    r = PdfReader(path)
    fields = r.get_fields() or {}
    text = ""
    for p in r.pages[:3]:
        try:
            text += p.extract_text() or ""
        except Exception:  # pragma: no cover
            pass
    toks = iter_unique(find_tokens(text) + [f for f in fields if "." in f])
    w, h = float(r.pages[0].mediabox.width), float(r.pages[0].mediabox.height)
    return {"format": "pdf", "pages": len(r.pages), "page_size": [w, h], "form_fields": list(fields)[:200],
            "tokens": toks, "has_tokens": bool(fields), "suggested_mode": "form" if fields else "stationery",
            "preview": text[:400]}


def _fill_form(template_path: str, res: Resolver, out_path: str) -> None:
    reader = PdfReader(template_path)
    writer = PdfWriter()
    writer.append(reader)
    values = {}
    for name, f in (reader.get_fields() or {}).items():
        default = str(f.get("/V") or "")
        if TOKEN_RE.search(default):
            values[name] = res.sub(default)
        else:
            v = res.text(name)
            if v:
                values[name] = v
    for page in writer.pages:
        writer.update_page_form_field_values(page, values, auto_regenerate=False)
    writer.set_need_appearances_writer(True)
    with open(out_path, "wb") as fh:
        writer.write(fh)


def _story(sections: list[dict], brand: str):
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=colors.HexColor(brand), spaceAfter=8)
    title = ParagraphStyle("t", parent=ss["Title"], textColor=colors.HexColor(brand), alignment=0)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=11)
    story = []
    for sec in sections:
        if sec["role"] == "title":
            story += [Spacer(1, 1.2 * inch), Paragraph(sec["title"], title),
                      Paragraph(sec.get("subtitle", ""), body), PageBreak()]
            continue
        story.append(Paragraph(sec["title"], h1))
        for b in sec.get("body") or []:
            story.append(Paragraph(f"• {b}", body))
        T = sec.get("table")
        if T:
            head = ParagraphStyle("hc", parent=cell, textColor=colors.white)
            data = [[Paragraph(f"<b>{c}</b>", head) for c in T["columns"]]]
            data += [[Paragraph(str(v), cell) for v in r] for r in T["rows"]]
            t = Table(data, repeatRows=1, hAlign="LEFT")
            style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(brand)),
                     ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                     ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C9D2DC")),
                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6F9")]),
                     ("VALIGN", (0, 0), (-1, -1), "TOP")]
            words = {v.upper(): k for k, v in RAG_WORD.items()}
            for ci in T.get("rag_cols", ()):
                for ri, r in enumerate(T["rows"], start=1):
                    k = words.get(str(r[ci]).upper())
                    if k:
                        style.append(("BACKGROUND", (ci, ri), (ci, ri), colors.HexColor("#" + RAG_HEX[k])))
            t.setStyle(TableStyle(style))
            story.append(t)
        story.append(Spacer(1, 0.25 * inch))
    return story


def _stationery(template_path: str, sections: list[dict], out_path: str, brand: str) -> None:
    tpl = PdfReader(template_path)
    w, h = float(tpl.pages[0].mediabox.width), float(tpl.pages[0].mediabox.height)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=(w, h), leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=1.3 * inch, bottomMargin=1.0 * inch)
    doc.build(_story(sections, brand))
    content = PdfReader(io.BytesIO(buf.getvalue()))
    writer = PdfWriter()
    for i, page in enumerate(content.pages):
        idx = 0 if i == 0 or len(tpl.pages) == 1 else 1   # page 1 = cover, page 2 = continuation frame
        bg = writer.add_page(PdfReader(template_path).pages[idx])  # attach to the writer before merging
        bg.merge_page(page)
    with open(out_path, "wb") as fh:
        writer.write(fh)


def generate_pdf(template_path: str, ctx: dict, out_path: str, *, sections: Optional[list[dict]] = None,
                 brand: str = "#1F3B57", mode: str = "auto") -> dict:
    res = Resolver(ctx)
    info = inspect_pdf(template_path)
    if mode == "auto":
        mode = info["suggested_mode"]
    if mode == "form":
        _fill_form(template_path, res, out_path)
    else:
        _stationery(template_path, sections or [], out_path, brand)
    return {"mode": mode, **res.report()}
