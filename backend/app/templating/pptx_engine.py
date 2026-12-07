"""PowerPoint engine: generates decks FROM the uploaded template file itself.

Why earlier attempts fail: most generators open a blank Presentation() and try
to "re-create" the corporate look with colours and fonts. That never matches.
This engine never rebuilds the look. It opens the uploaded .pptx and:

1. TOKENS   – replaces {{tokens}} in place, across split runs, so every font,
              colour, bullet and position from the template survives.  Tables
              with {{list[].field}} rows grow, slides with `repeat:` notes are
              cloned, charts named chart:<key> get new data, image:<key>
              shapes become pictures, rag:<path> shapes get RAG colours.
2. MAPPED   – for templates that are plain sample decks (no tokens), each
              sample slide is given a role (title, raid, milestones, …).  The
              engine CLONES the designed sample slide (shapes, images, charts,
              notes-free) and swaps in the data: title text, bullets, table rows,
              chart series, keeping the sample's own formatting.
3. LAYOUTS  – if there are no usable sample slides, new slides are built from
              the template's own slide layouts (master, theme, logo, footer).

All three can run in one pass (mode="auto").
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Optional

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.oxml.ns import qn
from pptx.parts.chart import ChartPart
from pptx.parts.embeddedpackage import EmbeddedXlsxPart
from pptx.util import Emu

from .tokens import (MISSING, RAG_HEX, _fmt_date, RAG_WORD, TOKEN_RE, Resolver, bind_list_tokens, find_tokens, iter_unique,
                     list_token_name, replace_in_runs)

R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RT_SLIDE_LAYOUT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
RT_NOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"
RT_CHART = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart"
RT_PACKAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/package"

TITLE_TYPES = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE}
BODY_TYPES = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.VERTICAL_BODY,
              PP_PLACEHOLDER.VERTICAL_OBJECT, PP_PLACEHOLDER.TABLE, PP_PLACEHOLDER.CHART}
SKIP_TYPES = {PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER, PP_PLACEHOLDER.HEADER}

ROLES = ["title", "agenda", "section", "exec_summary", "rag_overview", "portfolio", "milestones", "raid",
         "financials", "delivery", "changes", "procurement", "resources", "next_steps", "generic", "closing"]

ROLE_KEYWORDS = [
    ("closing", ["thank you", "thanks", "questions", "q&a", "appendix"]),
    ("agenda", ["agenda", "contents"]),
    ("financials", ["budget", "financial", "spend", "cost", "burn"]),
    ("raid", ["risk", "issue", "raid", "escalation"]),
    ("milestones", ["milestone", "timeline", "roadmap", "schedule"]),
    ("exec_summary", ["executive summary", "summary", "highlights", "overview"]),
    ("rag_overview", ["rag", "health", "status"]),
    ("portfolio", ["portfolio", "projects"]),
    ("delivery", ["sprint", "velocity", "defect", "release"]),
    ("changes", ["cab", "change", "cutover", "migration"]),
    ("resources", ["resource", "team", "capacity", "staffing"]),
    ("next_steps", ["next step", "next week", "upcoming", "actions", "ask"]),
]


# =========================================================================== text helpers
def _shape_type(shape):
    try:
        return shape.shape_type
    except NotImplementedError:
        return None


def iter_shapes(shapes):
    for shp in shapes:
        if _shape_type(shp) == MSO_SHAPE_TYPE.GROUP:
            yield from iter_shapes(shp.shapes)
        else:
            yield shp


def ph_type(shape):
    try:
        return shape.placeholder_format.type if shape.is_placeholder else None
    except (ValueError, AttributeError):
        return None


def shape_text(shape) -> str:
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        return shape.text_frame.text
    if getattr(shape, "has_table", False) and shape.has_table:
        return "\n".join(c.text for r in shape.table.rows for c in r.cells)
    return ""


def slide_text(slide) -> str:
    return "\n".join(shape_text(s) for s in iter_shapes(slide.shapes))


def notes_text(slide) -> str:
    if not slide.has_notes_slide:
        return ""
    tf = slide.notes_slide.notes_text_frame
    return tf.text if tf is not None else ""


def directives(slide) -> dict:
    out = {}
    for line in notes_text(slide).splitlines():
        m = re.match(r"\s*(repeat|if|role|unless)\s*:\s*(.+)$", line, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2).strip()
    return out


def _copy_rpr_from_end(paragraph, run) -> None:
    end = paragraph._p.find(qn("a:endParaRPr"))
    if end is not None:
        rpr = run._r.get_or_add_rPr()
        for k, v in end.attrib.items():
            rpr.set(k, v)
        for child in end:
            rpr.append(copy.deepcopy(child))


def set_text_keep_format(text_frame, text: str) -> None:
    """Replace a text frame's text, keeping the first run's formatting."""
    paras = list(text_frame.paragraphs)
    first = paras[0]
    for p in paras[1:]:
        p._p.getparent().remove(p._p)
    runs = list(first.runs)
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
    else:
        run = first.add_run()
        _copy_rpr_from_end(first, run)
        run.text = text


def set_bullets_keep_format(text_frame, items: list, level_key: str = "level") -> None:
    """Write bullets using the existing paragraphs as formatting prototypes.

    items may be strings or {"text":..., "level": n}.  Paragraph n of the
    template provides the style for level n, so sub-bullets look right.
    """
    paras = list(text_frame.paragraphs)
    protos: dict[int, Any] = {}
    for p in paras:
        lvl = p.level
        if lvl not in protos and (p.runs or not protos):
            protos[lvl] = copy.deepcopy(p._p)
    if not protos:
        protos[0] = copy.deepcopy(paras[0]._p)
    txBody = paras[0]._p.getparent()
    for p in paras:
        txBody.remove(p._p)
    if not items:
        items = [""]
    for it in items:
        text = it.get("text", "") if isinstance(it, dict) else str(it)
        lvl = int(it.get(level_key, 0)) if isinstance(it, dict) else 0
        proto = protos.get(lvl)
        if proto is None:
            proto = protos.get(0) if protos.get(0) is not None else next(iter(protos.values()))
        new_p = copy.deepcopy(proto)
        runs = new_p.findall(qn("a:r"))
        for extra in runs[1:]:
            new_p.remove(extra)
        for br in new_p.findall(qn("a:br")):
            new_p.remove(br)
        for fld in new_p.findall(qn("a:fld")):
            new_p.remove(fld)
        if runs:
            runs[0].find(qn("a:t")).text = text
        else:
            r = etree.SubElement(new_p, qn("a:r"))
            end = new_p.find(qn("a:endParaRPr"))
            if end is not None:
                rpr = copy.deepcopy(end)
                rpr.tag = qn("a:rPr")
                r.append(rpr)
                new_p.remove(end)
                new_p.append(r)
                new_p.append(end)
            t = etree.SubElement(r, qn("a:t"))
            t.text = text
        if lvl and new_p.find(qn("a:pPr")) is not None:
            new_p.find(qn("a:pPr")).set("lvl", str(lvl))
        txBody.append(new_p)


# =========================================================================== token filling
def _fill_text_frame(tf, res: Resolver, scope: Optional[dict]) -> None:
    """Token replacement in a text frame, with list expansion for paragraphs."""
    for p in list(tf.paragraphs):
        text = "".join(r.text for r in p.runs)
        if "{{" not in text:
            continue
        lst = list_token_name(text)
        toks = find_tokens(text)
        # one token resolving to a list (e.g. "• {{status.accomplishments}}") -> one paragraph per item,
        # keeping any prefix / suffix text and the paragraph's bullet formatting
        if not lst and len(toks) == 1:
            val = res.raw(toks[0], scope)
            if isinstance(val, (list, tuple)):
                token_text = TOKEN_RE.search(text).group(0)
                labels = [v if not isinstance(v, dict) else (v.get("title") or v.get("name") or str(v)) for v in val]
                _expand_paragraph(p, labels, lambda i, s, tt=token_text, lb=labels: str(lb[i]), token=token_text)
                continue
        if lst:
            items = res.raw(lst, scope)
            items = items if isinstance(items, list) else []
            bound = bind_list_tokens(text, lst)
            _expand_paragraph(p, items, lambda i, s: res.sub(bound, {**(scope or {}), "__item": items[i]}),
                              run_level=True, res=res, scope=scope, list_name=lst)
            continue
        replace_in_runs(list(p.runs), lambda e: res.text(e, scope))


def _expand_paragraph(p, items, render, run_level=False, res=None, scope=None, list_name=None,
                      token: Optional[str] = None) -> None:
    from pptx.text.text import _Paragraph
    parent = p._p.getparent()
    anchor = p._p
    for i in range(len(items)):
        new_p = copy.deepcopy(p._p)
        anchor.addnext(new_p)
        anchor = new_p
        para = _Paragraph(new_p, p._parent)
        runs = list(para.runs)
        if run_level and res is not None:
            item_scope = {**(scope or {}), "__item": items[i]}
            for r in runs:
                r.text = bind_list_tokens(r.text, list_name)
            replace_in_runs(runs, lambda e: res.text(e, item_scope))
        elif token is not None:
            value = render(i, None)
            replace_in_runs(runs, lambda e, v=value: v)
    parent.remove(p._p)


def _fill_table(table, res: Resolver, scope: Optional[dict]) -> None:
    tbl = table._tbl
    for tr in list(tbl.tr_lst):
        row_text = "".join(t.text or "" for t in tr.iter(qn("a:t")))
        lst = list_token_name(row_text)
        if lst:
            items = res.raw(lst, scope)
            items = items if isinstance(items, list) else []
            anchor = tr
            for item in items:
                new_tr = copy.deepcopy(tr)
                anchor.addnext(new_tr)
                anchor = new_tr
                item_scope = {**(scope or {}), "__item": item}
                _fill_tr(new_tr, table, res, item_scope, list_name=lst)
            tbl.remove(tr)
        elif "{{" in row_text:
            _fill_tr(tr, table, res, scope)


def _fill_tr(tr, table, res: Resolver, scope, list_name: Optional[str] = None) -> None:
    from pptx.table import _Cell
    for tc in tr.findall(qn("a:tc")):
        cell = _Cell(tc, table)
        original = cell.text_frame.text
        for p in cell.text_frame.paragraphs:
            runs = list(p.runs)
            if list_name:
                for r in runs:
                    r.text = bind_list_tokens(r.text, list_name)
            replace_in_runs(runs, lambda e: res.text(e, scope))
        if "rag" in original.lower() and "{{" in original:
            _rag_fill_cell(cell)


def _rag_fill_cell(cell) -> None:
    word_to_letter = {v.upper(): k for k, v in RAG_WORD.items()}
    t = cell.text_frame.text.strip().upper()
    letter = t if t in RAG_HEX else word_to_letter.get(t)
    if letter:
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor.from_string(RAG_HEX[letter])
        for p in cell.text_frame.paragraphs:
            for r in p.runs:
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                r.font.bold = True


def _replace_image(slide, shape, path: str) -> None:
    pic = slide.shapes.add_picture(path, shape.left, shape.top, shape.width, shape.height)
    # keep z-order: move the picture element to where the placeholder shape was
    shape._element.addprevious(pic._element)
    shape._element.getparent().remove(shape._element)


def chart_data_from(spec: dict) -> CategoryChartData:
    cd = CategoryChartData()
    cd.categories = list(spec.get("categories", []))
    for name, values in spec.get("series", {}).items():
        cd.add_series(name, [float(v or 0) for v in values])
    return cd


def _replace_chart(chart, spec: dict) -> None:
    """Swap chart data, keeping chart type, colours, fonts.  If the template chart
    has fewer series than the data, extra series pick up the theme palette."""
    if not spec or not spec.get("categories"):
        return
    colors = []
    try:
        for ser in chart.plots[0].series:
            fill = ser.format.fill
            colors.append(fill.fore_color.rgb if fill.type == 1 else None)  # MSO_FILL.SOLID
    except Exception:  # noqa: BLE001
        colors = []
    try:
        chart.replace_data(chart_data_from(spec))
    except Exception:  # pragma: no cover - exotic chart types (e.g. scatter) keep their sample data
        return
    known = [c for c in colors if c is not None]
    if not known:
        return
    try:
        for i, ser in enumerate(chart.plots[0].series):
            if i < len(colors) and colors[i] is not None:
                continue
            base = known[i % len(known)]
            f = 0.45 + 0.15 * (i // len(known))
            r, g, b = (int(base[k] + (255 - base[k]) * min(f, 0.8)) for k in range(3))
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = RGBColor(r, g, b)
    except Exception:  # noqa: BLE001
        pass


def fill_tokens(prs, slide, res: Resolver, scope: Optional[dict] = None) -> None:
    images = res.ctx.get("images", {}) or {}
    for shape in list(iter_shapes(slide.shapes)):
        name = shape.name or ""
        # image:<key>
        img_key = None
        if name.lower().startswith("image:"):
            img_key = name.split(":", 1)[1].strip()
        elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            m = re.fullmatch(r"\s*\{\{\s*image:([\w.]+)\s*\}\}\s*", shape.text_frame.text)
            if m:
                img_key = m.group(1)
        if img_key:
            path = images.get(img_key)
            if path and Path(path).exists():
                _replace_image(slide, shape, path)
            elif shape.has_text_frame:
                shape.text_frame.text = ""
            continue
        if getattr(shape, "has_chart", False) and shape.has_chart and name.lower().startswith("chart:"):
            _replace_chart(shape.chart, res.ctx.get("charts", {}).get(name.split(":", 1)[1].strip(), {}))
            continue
        if getattr(shape, "has_table", False) and shape.has_table:
            _fill_table(shape.table, res, scope)
            continue
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            _fill_text_frame(shape.text_frame, res, scope)
        if name.lower().startswith("rag:"):
            val = str(res.raw(name.split(":", 1)[1].strip(), scope) or "").upper()[:1]
            if val in RAG_HEX:
                shape.fill.solid()
                shape.fill.fore_color.rgb = RGBColor.from_string(RAG_HEX[val])


# =========================================================================== slide plumbing
def _remap_rids(element, mapping: dict[str, str]) -> None:
    for el in element.iter():
        for attr, val in list(el.attrib.items()):
            if attr.startswith("{%s}" % R_NS) and val in mapping:
                el.set(attr, mapping[val])


def _clone_chart_part(src_part, package):
    partname = package.next_partname(ChartPart.partname_template)
    new_part = ChartPart.load(partname, src_part.content_type, package, src_part.blob)
    mapping = {}
    for rId, rel in src_part.rels.items():
        if rel.is_external:
            mapping[rId] = new_part.relate_to(rel.target_ref, rel.reltype, is_external=True)
        elif rel.reltype == RT_PACKAGE:
            xlsx = EmbeddedXlsxPart.new(rel.target_part.blob, package)
            mapping[rId] = new_part.relate_to(xlsx, rel.reltype)
        else:
            mapping[rId] = new_part.relate_to(rel.target_part, rel.reltype)
    _remap_rids(new_part._element, mapping)
    return new_part


def duplicate_slide(prs, src):
    """Clone a slide (shapes, pictures, charts, hyperlinks, background) onto a new slide
    that uses the same layout. Charts get their own copy so they can hold different data."""
    new = prs.slides.add_slide(src.slide_layout)
    for shp in list(new.shapes):
        shp._element.getparent().remove(shp._element)
    mapping: dict[str, str] = {}
    for rId, rel in src.part.rels.items():
        if rel.reltype in (RT_SLIDE_LAYOUT, RT_NOTES):
            continue
        if rel.is_external:
            mapping[rId] = new.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
        elif rel.reltype == RT_CHART:
            mapping[rId] = new.part.relate_to(_clone_chart_part(rel.target_part, prs.part.package), rel.reltype)
        else:
            mapping[rId] = new.part.relate_to(rel.target_part, rel.reltype)
    src_cSld = src._element.find(qn("p:cSld"))
    new_cSld = new._element.find(qn("p:cSld"))
    # background
    bg = src_cSld.find(qn("p:bg"))
    if bg is not None:
        new_cSld.insert(0, copy.deepcopy(bg))
    new_tree = new_cSld.find(qn("p:spTree"))
    for child in src_cSld.find(qn("p:spTree")):
        if child.tag in (qn("p:nvGrpSpPr"), qn("p:grpSpPr")):
            continue
        new_tree.append(copy.deepcopy(child))
    _remap_rids(new_cSld, mapping)
    # slide-level transition / timing
    for tag in ("p:transition", "p:timing"):
        el = src._element.find(qn(tag))
        if el is not None:
            new._element.append(copy.deepcopy(el))
    return new


def delete_slide(prs, slide) -> None:
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        if prs.part.related_part(sldId.rId) is slide.part:
            prs.part.drop_rel(sldId.rId)
            sldIdLst.remove(sldId)
            return


def move_slide(prs, slide, new_index: int) -> None:
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        if prs.part.related_part(sldId.rId) is slide.part:
            sldIdLst.remove(sldId)
            sldIdLst.insert(new_index, sldId)
            return


def slide_index(prs, slide) -> int:
    for i, s in enumerate(prs.slides):
        if s.part is slide.part:
            return i
    return -1


# =========================================================================== tables
def _set_cell_text(cell, text: str) -> None:
    set_text_keep_format(cell.text_frame, "" if text is None else str(text))


def reshape_table(graphic_frame, ncols: int) -> None:
    """Add / remove columns while keeping the frame's total width and cell styling."""
    tbl = graphic_frame.table._tbl
    grid = tbl.tblGrid
    cols = grid.findall(qn("a:gridCol"))
    total = sum(int(c.get("w")) for c in cols) or graphic_frame.width
    cur = len(cols)
    if ncols == cur or ncols <= 0:
        return
    if ncols < cur:
        for c in cols[ncols:]:
            grid.remove(c)
        for tr in tbl.tr_lst:
            for tc in tr.findall(qn("a:tc"))[ncols:]:
                tr.remove(tc)
    else:
        for _ in range(ncols - cur):
            grid.append(copy.deepcopy(cols[-1]))
            for tr in tbl.tr_lst:
                tr.append(copy.deepcopy(tr.findall(qn("a:tc"))[-1]))
    cols = grid.findall(qn("a:gridCol"))
    for c in cols:
        c.set("w", str(int(total / len(cols))))


def fill_table_rows(graphic_frame, columns: list[str], rows: list[list], *, widths: Optional[list[float]] = None,
                    rag_cols: tuple = ()) -> None:
    """Header row keeps its style; row 1 is the prototype for data rows."""
    reshape_table(graphic_frame, len(columns))
    table = graphic_frame.table
    tbl = table._tbl
    trs = list(tbl.tr_lst)
    header = trs[0]
    proto = copy.deepcopy(trs[1] if len(trs) > 1 else trs[0])
    for tr in trs[1:]:
        tbl.remove(tr)
    for i, col in enumerate(columns):
        _set_cell_text(table.cell(0, i), col)
    anchor = header
    for r in rows:
        new_tr = copy.deepcopy(proto)
        anchor.addnext(new_tr)
        anchor = new_tr
    for ri, r in enumerate(rows, start=1):
        for ci in range(len(columns)):
            cell = table.cell(ri, ci)
            _set_cell_text(cell, r[ci] if ci < len(r) else "")
            if ci in rag_cols:
                _rag_fill_cell(cell)
    if widths:
        total = sum(int(c.get("w")) for c in tbl.tblGrid.findall(qn("a:gridCol")))
        s = sum(widths)
        for c, w in zip(tbl.tblGrid.findall(qn("a:gridCol")), widths):
            c.set("w", str(int(total * w / s)))
    # rows shrink to content height of the prototype
    proto_h = int(proto.get("h", "0") or 0)
    if proto_h:
        for tr in list(tbl.tr_lst)[1:]:
            tr.set("h", str(proto_h))


def _proto_font_pt(tr, default: float = 12.0) -> float:
    for rpr in tr.iter(qn("a:rPr")):
        if rpr.get("sz"):
            return int(rpr.get("sz")) / 100
    for rpr in tr.iter(qn("a:endParaRPr")):
        if rpr.get("sz"):
            return int(rpr.get("sz")) / 100
    return default


def estimate_row_height(texts: list[str], col_widths: list[int], font_pt: float, min_h: int) -> int:
    """Rough wrapped-text height of one table row in EMU (avg glyph ~0.5em wide)."""
    lines = 1
    for t, w in zip(texts, col_widths):
        usable_pt = max(w / 12700 - 14, 20)
        chars_per_line = max(int(usable_pt / (font_pt * 0.5)), 1)
        n = sum(max(1, -(-len(seg) // chars_per_line)) for seg in str(t).split("\n"))
        lines = max(lines, n)
    return max(min_h, int(lines * font_pt * 1.2 * 12700 + 2 * 45720))


def paginate_rows(prs, graphic_frame, rows_texts: list[list[str]]) -> list[list[int]]:
    """Split row indices into pages that fit below the table's top edge."""
    tbl = graphic_frame.table._tbl
    trs = list(tbl.tr_lst)
    widths = [int(c.get("w")) for c in tbl.tblGrid.findall(qn("a:gridCol"))]
    proto = trs[1] if len(trs) > 1 else trs[0]
    font = _proto_font_pt(proto)
    min_h = int(proto.get("h") or 0)
    header_h = estimate_row_height([c.text for c in graphic_frame.table.rows[0].cells], widths, _proto_font_pt(trs[0]),
                                   int(trs[0].get("h") or 0))
    avail = int(prs.slide_height * 0.86) - graphic_frame.top - header_h
    pages, cur, used = [], [], 0
    for i, texts in enumerate(rows_texts):
        h = estimate_row_height(texts, widths, font, min_h)
        if cur and used + h > avail:
            pages.append(cur)
            cur, used = [], 0
        cur.append(i)
        used += h
    pages.append(cur)
    return pages


def table_capacity(prs, graphic_frame) -> int:
    trs = list(graphic_frame.table._tbl.tr_lst)
    row_h = int(trs[1].get("h")) if len(trs) > 1 else int(trs[0].get("h"))
    row_h = max(row_h, 280000)
    avail = int(prs.slide_height * 0.93) - graphic_frame.top - int(trs[0].get("h"))
    return max(len(trs) - 1, avail // row_h, 3)


# =========================================================================== section model
def build_sections(ctx: dict, purpose: str) -> list[dict]:
    """Standard storyline per purpose. Each section has a role and content."""
    P = ctx.get("project") or {}
    subject = P.get("name") or ctx["pmo"]["name"]
    kpi, st = ctx["kpi"], ctx["status"]
    rag = lambda x: RAG_WORD.get(x, x)
    money = lambda v: f"${(v or 0) / 1000:,.0f}K"
    d = lambda v: _fmt_date(v, "%d %b %Y") if v else "-"

    title = {"STEERCO": "Steering Committee", "EXEC_DASHBOARD": "Executive Portfolio Dashboard",
             "SPRINT_REVIEW": "Sprint Review", "READINESS_REVIEW": "Readiness Review",
             "RCA": "Post-Incident Review (RCA)", "CAPACITY_FORECAST": "Capacity Forecast",
             "RELEASE_NOTES": "Release Notes", "ROADMAP": "Strategic Roadmap"}.get(purpose, "Status Report")
    S: list[dict] = [{"role": "title", "title": f"{subject}", "subtitle": f"{title} | {ctx['report_period']}",
                      "body": [ctx.get("prepared_by") or ctx["pmo"]["name"]]}]
    portfolio_mode = not P

    def raid_rows(items):
        return [[r["kind"].title(), r["title"], r["severity"].title(), r["owner"], r["mitigation"] or "-",
                 d(r["due_date"])] for r in items[:40]]

    summary_bullets = [ctx["exec_summary"]] + st.get("accomplishments", [])[:4]
    S.append({"role": "exec_summary", "title": "Executive Summary", "body": summary_bullets,
              "kpis": [("Overall", rag(P.get("rag", "")) if P else f"{kpi['health_index']}"),
                       ("Complete", f"{P.get('percent_complete', kpi['avg_completion']):.0f}%"),
                       ("Burn", f"{P.get('burn_rate', kpi['burn_rate'])}%")]})
    if portfolio_mode or purpose in ("STEERCO", "EXEC_DASHBOARD"):
        S.append({"role": "portfolio", "title": "Portfolio Health (RAG)",
                  "table": {"columns": ["Project", "PMO", "Manager", "RAG", "% Done", "Budget", "Burn %"],
                            "rows": [[p["name"], p["pmo"], p["manager"], rag(p["rag"]), f"{p['percent_complete']:.0f}%",
                                      money(p["budget"]), f"{p['burn_rate']}%"] for p in ctx["projects"]],
                            "rag_cols": (3,), "widths": [3, 2, 2, 1, 1, 1.3, 1]},
                  "chart": ctx["charts"].get("rag_mix"), "chart_type": "doughnut"})
    if P:
        S.append({"role": "rag_overview", "title": "Status at a Glance",
                  "table": {"columns": ["Dimension", "RAG", "Commentary"],
                            "rows": [["Schedule", rag(P["rag_schedule"]), f"{P['percent_complete']:.0f}% complete, due {d(P['end_date'])}"],
                                     ["Budget", rag(P["rag_budget"]), f"{money(P['actual_spend'])} spent of {money(P['budget'])} ({P['burn_rate']}%)"],
                                     ["Scope", rag(P["rag_scope"]), P.get("phase", "")],
                                     ["Resources", rag(P["rag_resource"]), f"{len(ctx['team'])} people allocated"],
                                     ["Overall", rag(P["rag"]), ctx["exec_summary"][:140]]],
                            "rag_cols": (1,), "widths": [1.2, 0.8, 5]}})
    if ctx["milestones"]:
        S.append({"role": "milestones", "title": "Key Milestones",
                  "table": {"columns": ["Milestone"] + (["Project"] if portfolio_mode else []) +
                            ["Baseline", "Forecast", "Status", "Owner"],
                            "rows": [[m["name"]] + ([m.get("project", "")] if portfolio_mode else []) +
                                     [d(m["baseline_date"]), d(m["forecast_date"]), m["status"].replace("_", " ").title(), m["owner"]]
                                     for m in ctx["milestones"]]},
                  "chart": ctx["charts"].get("milestones")})
    if purpose in ("READINESS_REVIEW", "STATUS_REPORT", "STEERCO") and ctx["changes"]:
        S.append({"role": "changes", "title": "Change Advisory Board (CAB) Items",
                  "table": {"columns": ["Change", "Title", "Type", "Risk", "Window", "CAB Status"],
                            "rows": [[c["key"], c["title"], c["change_type"].title(), c["risk_level"].title(),
                                      c["window_start"], c["cab_status"].title()] for c in ctx["changes"]]}})
    if ctx["procurement"] and purpose in ("READINESS_REVIEW", "STATUS_REPORT"):
        S.append({"role": "procurement", "title": "Procurement & Vendor Tracker",
                  "table": {"columns": ["PO", "Vendor", "Item", "Amount", "Status", "ETA"],
                            "rows": [[x["po_number"], x["vendor"], x["item"], money(x["amount"]), x["status"].title(),
                                      d(x["expected_date"])] for x in ctx["procurement"]]}})
    if ctx["sprints"] and purpose in ("SPRINT_REVIEW", "STATUS_REPORT", "RELEASE_NOTES"):
        dm = ctx["delivery"]
        S.append({"role": "delivery", "title": "Delivery Metrics",
                  "body": [f"Say/do ratio: {dm['say_do']}%", f"Open defects: {dm['open_defects']} "
                           f"({', '.join(f'{k}: {v}' for k, v in sorted(dm['defects'].items())) or 'none'})",
                           f"Mean time to resolve: {dm['mttr_days']} days"],
                  "chart": ctx["charts"].get("velocity"), "chart_type": "column"})
    risks = ctx["risks"] + ctx["issues"]
    S.append({"role": "raid", "title": "Top Risks & Issues",
              "table": {"columns": ["Type", "Description", "Severity", "Owner", "Mitigation", "Due"],
                        "rows": raid_rows(risks) or [["-", "No open risks or issues", "-", "-", "-", "-"]],
                        "widths": [0.8, 3, 0.9, 1.2, 3, 1]}})
    S.append({"role": "financials", "title": "Financials",
              "table": {"columns": ["Metric", "Value"],
                        "rows": [["Budget (CapEx + OpEx)", money(P.get("budget", kpi["budget"]))],
                                 ["Actual spend", money(P.get("actual_spend", kpi["actual_spend"]))],
                                 ["Forecast at completion", money(P.get("forecast_spend", kpi["forecast_spend"]))],
                                 ["Burn rate", f"{P.get('burn_rate', kpi['burn_rate'])}%"],
                                 ["Benefit realisation", f"{kpi['benefit_realization']}%"]]},
              "chart": ctx["charts"].get("budget"), "chart_type": "column"})
    if ctx["team"] and purpose in ("CAPACITY_FORECAST", "STATUS_REPORT", "STEERCO"):
        S.append({"role": "resources", "title": "Team & Resourcing",
                  "table": {"columns": ["Name", "Role", "Allocation", "Roll-off"],
                            "rows": [[t["name"], t["role"], f"{t['allocated']}%", d(t["rolloff_date"])]
                                     for t in ctx["team"]]}})
    nxt = st.get("next_steps", []) + [f"Escalation: {e}" for e in st.get("escalations", [])]
    if not nxt:
        nxt = [f"{a['title']} ({a['owner']}, {a['due_date']})" for a in ctx["actions"][:6]] or ["No open actions"]
    S.append({"role": "next_steps", "title": "Next Steps & Decisions Required", "body": nxt})
    return S


# =========================================================================== role detection
def detect_role(slide, index: int, total: int) -> str:
    txt = slide_text(slide).lower()
    title = ""
    for shp in slide.shapes:
        if ph_type(shp) in TITLE_TYPES:
            title = shp.text_frame.text.lower()
            break
    d = directives(slide)
    if d.get("role") in ROLES:
        return d["role"]
    if index == 0:
        return "title"
    probe = title or txt[:200]
    for role, words in ROLE_KEYWORDS:
        if any(w in probe for w in words):
            if role == "closing" and index < total - 2:
                continue
            return role
    if index == total - 1 and len(txt) < 80:
        return "closing"
    if len(txt.strip()) < 60 and not any(getattr(s, "has_table", False) and s.has_table for s in slide.shapes):
        return "section"
    return "generic"


# =========================================================================== inspection
def inspect_pptx(path: str) -> dict:
    prs = Presentation(path)
    layouts = []
    for mi, master in enumerate(prs.slide_masters):
        for li, layout in enumerate(master.slide_layouts):
            layouts.append({
                "master": mi, "index": li, "name": layout.name,
                "placeholders": [{"idx": p.placeholder_format.idx, "type": str(p.placeholder_format.type).split(".")[-1].split(" ")[0],
                                  "name": p.name} for p in layout.placeholders],
            })
    slides, all_tokens = [], []
    total = len(prs.slides)
    for i, s in enumerate(prs.slides):
        toks = find_tokens(slide_text(s)) + [f"shape:{sh.name}" for sh in iter_shapes(s.shapes)
                                              if re.match(r"(chart|image|rag):", sh.name or "", re.I)]
        all_tokens += toks
        slides.append({
            "index": i, "layout": s.slide_layout.name,
            "title": next((sh.text_frame.text for sh in s.shapes if ph_type(sh) in TITLE_TYPES), "")[:120],
            "text_preview": slide_text(s)[:240],
            "tables": sum(1 for sh in iter_shapes(s.shapes) if getattr(sh, "has_table", False) and sh.has_table),
            "charts": [sh.chart.chart_type and str(sh.chart.chart_type).split(" ")[0]
                       for sh in iter_shapes(s.shapes) if getattr(sh, "has_chart", False) and sh.has_chart],
            "pictures": sum(1 for sh in iter_shapes(s.shapes) if _shape_type(sh) == MSO_SHAPE_TYPE.PICTURE),
            "tokens": iter_unique(toks), "directives": directives(s),
            "detected_role": detect_role(s, i, total),
        })
    has_tokens = bool(all_tokens)
    return {
        "format": "pptx", "slide_width": prs.slide_width, "slide_height": prs.slide_height,
        "aspect": f"{prs.slide_width / prs.slide_height:.2f}", "layouts": layouts, "slides": slides,
        "tokens": iter_unique(all_tokens), "has_tokens": has_tokens,
        "suggested_mode": "tokens" if has_tokens else ("mapped" if total else "layouts"),
        "default_mapping": {"slides": [{"index": s["index"], "role": s["detected_role"]} for s in slides]},
    }


# =========================================================================== layouts
def _find_layout(prs, kind: str):
    best, best_score = None, -1
    for layout in prs.slide_layouts:
        types = [p.placeholder_format.type for p in layout.placeholders]
        has_title = any(t in TITLE_TYPES for t in types)
        bodies = sum(1 for t in types if t in BODY_TYPES)
        sub = PP_PLACEHOLDER.SUBTITLE in types
        name = layout.name.lower()
        score = 0
        if kind == "title":
            score = (5 if PP_PLACEHOLDER.CENTER_TITLE in types else 0) + (3 if sub else 0) + (2 if "title slide" in name else 0)
        elif kind == "content":
            score = (3 if has_title else 0) + (3 if bodies == 1 else 1 if bodies else 0) + \
                    (2 if "content" in name else 0) - (3 if sub else 0) - (2 if "two" in name or "comparison" in name else 0)
        elif kind == "title_only":
            score = (4 if has_title and bodies == 0 and not sub else 0) + (2 if "title only" in name else 0)
        elif kind == "section":
            score = (4 if "section" in name else 0) + (1 if has_title else 0)
        if score > best_score:
            best, best_score = layout, score
    return best


def _body_area(prs, slide):
    """Geometry for tables / charts: the layout's body placeholder, else a safe default."""
    for shp in slide.placeholders:
        if ph_type(shp) in BODY_TYPES:
            return shp.left, shp.top, shp.width, shp.height
    for shp in slide.slide_layout.placeholders:
        if shp.placeholder_format.type in BODY_TYPES:
            return shp.left, shp.top, shp.width, shp.height
    w, h = prs.slide_width, prs.slide_height
    return int(w * 0.05), int(h * 0.2), int(w * 0.9), int(h * 0.7)


def _add_table(slide, columns, rows, area, widths=None, rag_cols=()):
    left, top, width, height = area
    n = len(rows) + 1
    row_h = min(int(height / max(n, 1)), 370000)
    gf = slide.shapes.add_table(n, len(columns), left, top, width, row_h * n)
    tbl = gf.table
    for i, c in enumerate(columns):
        tbl.cell(0, i).text = str(c)
    for ri, r in enumerate(rows, start=1):
        for ci in range(len(columns)):
            tbl.cell(ri, ci).text = "" if ci >= len(r) or r[ci] is None else str(r[ci])
    size = 1100 if n <= 8 else 1000 if n <= 12 else 900
    for row in tbl.rows:
        row.height = row_h
        for cell in row.cells:
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Emu(size * 127)  # hundredths of pt -> EMU
            cell.margin_top = cell.margin_bottom = Emu(30000)
    if widths:
        s = sum(widths)
        for col, w in zip(tbl.columns, widths):
            col.width = int(width * w / s)
    for ri in range(1, n):
        for ci in rag_cols:
            _rag_fill_cell(tbl.cell(ri, ci))
    return gf


def _add_chart(slide, spec, area, chart_type="column"):
    xl = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "doughnut": XL_CHART_TYPE.DOUGHNUT,
          "line": XL_CHART_TYPE.LINE_MARKERS, "bar": XL_CHART_TYPE.BAR_CLUSTERED}.get(chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)
    gf = slide.shapes.add_chart(xl, *area, chart_data_from(spec))
    ch = gf.chart
    ch.has_legend = len(spec.get("series", {})) > 1 or chart_type == "doughnut"
    if ch.has_legend:
        from pptx.enum.chart import XL_LEGEND_POSITION
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
    if chart_type == "doughnut":
        plot = ch.plots[0]
        plot.has_data_labels = True
        for idx, hexc in enumerate([RAG_HEX["G"], RAG_HEX["A"], RAG_HEX["R"]]):
            if idx < len(plot.series[0].points):
                pt = plot.series[0].points[idx]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = RGBColor.from_string(hexc)
    return gf


def _remove_shape(shape):
    shape._element.getparent().remove(shape._element)


def render_section_on_layout(prs, sec: dict):
    kind = "title" if sec["role"] == "title" else "section" if sec["role"] == "section" else \
        "content" if sec.get("body") and not sec.get("table") else "title_only"
    layout = _find_layout(prs, kind) or prs.slide_layouts[0]
    slide = prs.slides.add_slide(layout)
    body_area = _body_area(prs, slide)
    for shp in list(slide.placeholders):
        t = ph_type(shp)
        if t in TITLE_TYPES:
            shp.text_frame.text = sec.get("title", "")
        elif t == PP_PLACEHOLDER.SUBTITLE:
            shp.text_frame.text = sec.get("subtitle", "")
        elif t in BODY_TYPES and sec.get("body") and not sec.get("table"):
            set_bullets_keep_format(shp.text_frame, sec["body"])
        elif t not in SKIP_TYPES:
            _remove_shape(shp)
    left, top, width, height = body_area
    if sec.get("table"):
        T = sec["table"]
        if sec.get("chart") and len(T["rows"]) <= 6:
            tw = int(width * 0.58)
            _add_table(slide, T["columns"], T["rows"], (left, top, tw, height), T.get("widths"), T.get("rag_cols", ()))
            _add_chart(slide, sec["chart"], (left + tw + int(width * 0.02), top, width - tw - int(width * 0.02), height),
                       sec.get("chart_type", "column"))
        else:
            _add_table(slide, T["columns"], T["rows"], body_area, T.get("widths"), T.get("rag_cols", ()))
    elif sec.get("chart") and sec.get("body") is None:
        _add_chart(slide, sec["chart"], body_area, sec.get("chart_type", "column"))
    return slide


# =========================================================================== mapped (clone samples)
def _title_shape(slide):
    for shp in slide.shapes:
        if ph_type(shp) in TITLE_TYPES:
            return shp
    texts = [s for s in iter_shapes(slide.shapes) if getattr(s, "has_text_frame", False) and s.has_text_frame
             and s.text_frame.text.strip()]
    return min(texts, key=lambda s: (s.top or 0, -(s.width or 0)), default=None)


def _body_shape(slide, exclude):
    cands = [s for s in iter_shapes(slide.shapes) if getattr(s, "has_text_frame", False) and s.has_text_frame
             and (exclude is None or s._element is not exclude._element) and ph_type(s) not in SKIP_TYPES and ph_type(s) != PP_PLACEHOLDER.SUBTITLE
             and s.text_frame.text.strip() and not (s.name or "").lower().startswith(("rag:", "image:"))]
    return max(cands, key=lambda s: (s.width or 0) * (s.height or 0), default=None)


def render_section_on_clone(prs, sample, sec: dict) -> list:
    """Clone the designed sample slide and pour the section's data into it."""
    T = sec.get("table")
    rows = T["rows"] if T else []
    # table overflow -> continuation slides cloned from the same sample
    probe_table = next((s for s in iter_shapes(sample.shapes) if getattr(s, "has_table", False) and s.has_table), None)
    chunks = [rows]
    if T and probe_table is not None:
        # measure on a scratch copy reshaped to the final column count
        scratch = duplicate_slide(prs, sample)
        st = next(s for s in iter_shapes(scratch.shapes) if getattr(s, "has_table", False) and s.has_table)
        reshape_table(st, len(T["columns"]))
        if T.get("widths"):
            total = sum(int(c.get("w")) for c in st.table._tbl.tblGrid.findall(qn("a:gridCol")))
            for c, w in zip(st.table._tbl.tblGrid.findall(qn("a:gridCol")), T["widths"]):
                c.set("w", str(int(total * w / sum(T["widths"]))))
        pages = paginate_rows(prs, st, [[str(x) for x in r] for r in rows]) if rows else [[]]
        delete_slide(prs, scratch)
        chunks = [[rows[i] for i in pg] for pg in pages]
    out = []
    for ci, chunk in enumerate(chunks):
        slide = duplicate_slide(prs, sample)
        title = _title_shape(slide)
        if title is not None and sec.get("title"):
            set_text_keep_format(title.text_frame, sec["title"] + (" (cont.)" if ci else ""))
        if sec["role"] == "title":
            sub = next((s for s in slide.placeholders if ph_type(s) == PP_PLACEHOLDER.SUBTITLE), None) or \
                _body_shape(slide, title)
            if sub is not None:
                set_text_keep_format(sub.text_frame, sec.get("subtitle", ""))
        gtable = next((s for s in iter_shapes(slide.shapes) if getattr(s, "has_table", False) and s.has_table), None)
        gchart = next((s for s in iter_shapes(slide.shapes) if getattr(s, "has_chart", False) and s.has_chart
                       and not (s.name or "").lower().startswith("chart:")), None)
        if T and gtable is None and gchart is not None and sec.get("chart"):
            pass  # chart-designed sample: keep the designed chart, skip the table
        elif T:
            if gtable is not None:
                fill_table_rows(gtable, T["columns"], chunk, widths=T.get("widths"), rag_cols=T.get("rag_cols", ()))
            else:
                body = _body_shape(slide, title)
                area = (body.left, body.top, body.width, body.height) if body is not None else _body_area(prs, slide)
                if body is not None:
                    _remove_shape(body)
                _add_table(slide, T["columns"], chunk, area, T.get("widths"), T.get("rag_cols", ()))
        if sec.get("body") and sec["role"] != "title":
            body = _body_shape(slide, title)
            if body is not None:
                set_bullets_keep_format(body.text_frame, sec["body"])
        if sec.get("chart") and gchart is not None:
            _replace_chart(gchart.chart, sec["chart"])
        out.append(slide)
    return out


# =========================================================================== orchestration
def _expand_repeats(prs, res: Resolver) -> None:
    for slide in list(prs.slides):
        d = directives(slide)
        if "repeat" not in d:
            continue
        m = re.match(r"([\w.]+)(?:\s+as\s+(\w+))?", d["repeat"])
        if not m:
            continue
        items = res.raw(m.group(1))
        alias = m.group(2) or "item"
        items = items if isinstance(items, list) else []
        idx = slide_index(prs, slide)
        for k, item in enumerate(items):
            clone = duplicate_slide(prs, slide)
            move_slide(prs, clone, idx + 1 + k)
            fill_tokens(prs, clone, res, scope={alias: item})
        delete_slide(prs, slide)


def _paginate_list_tables(prs, res: Resolver) -> set:
    """A {{list[].x}} table row that would overflow the slide continues on cloned slides."""
    done = set()
    for slide in list(prs.slides):
        for shape in iter_shapes(slide.shapes):
            if not (getattr(shape, "has_table", False) and shape.has_table):
                continue
            row_text = " ".join(c.text for r in shape.table.rows for c in r.cells)
            lst = list_token_name(row_text)
            if not lst:
                continue
            items = res.raw(lst)
            if not isinstance(items, list):
                continue
            trs = list(shape.table._tbl.tr_lst)
            tmpl_tr = next(tr for tr in trs if list_token_name("".join(t.text or "" for t in tr.iter(qn("a:t")))))
            cell_tmpl = ["".join(t.text or "" for t in tc.iter(qn("a:t"))) for tc in tmpl_tr.findall(qn("a:tc"))]
            rows_texts = [[res.sub(bind_list_tokens(c, lst), {"__item": it}) for c in cell_tmpl] for it in items]
            pages = paginate_rows(prs, shape, rows_texts)
            if len(pages) <= 1:
                break
            chunks = [[items[i] for i in pg] for pg in pages]
            idx = slide_index(prs, slide)
            for k, chunk in enumerate(chunks[1:], start=1):
                clone = duplicate_slide(prs, slide)
                move_slide(prs, clone, idx + k)
                fill_tokens(prs, clone, res, scope={lst: chunk})
                done.add(clone.part)
            fill_tokens(prs, slide, res, scope={lst: chunks[0]})
            done.add(slide.part)
            break
    return done


def _apply_conditions(prs, res: Resolver) -> None:
    for slide in list(prs.slides):
        d = directives(slide)
        if "if" in d:
            v = res.raw(d["if"])
            if v is MISSING or not v:
                delete_slide(prs, slide)
        elif "unless" in d:
            v = res.raw(d["unless"])
            if v is not MISSING and v:
                delete_slide(prs, slide)


def _strip_directive_notes(prs) -> None:
    for slide in prs.slides:
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            tf = slide.notes_slide.notes_text_frame
            kept = [ln for ln in tf.text.splitlines() if not re.match(r"\s*(repeat|if|role|unless)\s*:", ln, re.I)]
            if len(kept) != len(tf.text.splitlines()):
                tf.text = "\n".join(kept)


def _renumber_slide_parts(prs) -> None:
    """Deleting + adding slides can leave two parts named slideN.xml; renumber before save."""
    from pptx.opc.packuri import PackURI
    for i, slide in enumerate(prs.slides, start=1):
        slide.part.partname = PackURI(f"/ppt/slides/slide{i}.xml")


def generate_pptx(template_path: str, ctx: dict, out_path: str, *, purpose: str = "STATUS_REPORT",
                  mode: str = "auto", mapping: Optional[dict] = None, keep_unmapped: bool = False) -> dict:
    prs = Presentation(template_path)
    res = Resolver(ctx)
    manifest = inspect_pptx(template_path)
    if mode == "auto":
        mode = manifest["suggested_mode"]
    report: dict = {"mode": mode, "slides_in": len(prs.slides)}

    if mode == "tokens":
        _apply_conditions(prs, res)
        _expand_repeats(prs, res)
        done = _paginate_list_tables(prs, res)
        for slide in prs.slides:
            if slide.part not in done:
                fill_tokens(prs, slide, res)
    else:
        sections = build_sections(ctx, purpose)
        originals = list(prs.slides)
        produced = []
        if mode == "mapped" and originals:
            roles = {m["index"]: m["role"] for m in (mapping or manifest["default_mapping"]).get("slides", [])}
            by_role: dict[str, Any] = {}
            for i, s in enumerate(originals):
                by_role.setdefault(roles.get(i, "generic"), s)
            # generic fallbacks: any table slide can host table sections, any text slide bullets
            table_sample = next((s for i, s in enumerate(originals) if roles.get(i) not in ("title", "closing", "section")
                                 and any(getattr(x, "has_table", False) and x.has_table for x in iter_shapes(s.shapes))), None)
            text_sample = by_role.get("exec_summary") or by_role.get("generic") or by_role.get("next_steps") or \
                next((s for i, s in enumerate(originals) if roles.get(i) not in ("title", "closing", "section")), None)
            used_layout = 0
            for sec in sections:
                sample = by_role.get(sec["role"])
                if sample is None:
                    sample = table_sample if sec.get("table") else text_sample
                if sample is not None:
                    produced += render_section_on_clone(prs, sample, sec)
                else:
                    produced.append(render_section_on_layout(prs, sec))
                    used_layout += 1
            if "closing" in by_role:
                produced.append(duplicate_slide(prs, by_role["closing"]))
            report["layout_fallbacks"] = used_layout
        else:
            for sec in sections:
                produced.append(render_section_on_layout(prs, sec))
        if not keep_unmapped:
            for s in originals:
                delete_slide(prs, s)
        for slide in prs.slides:
            fill_tokens(prs, slide, res)

    _strip_directive_notes(prs)
    _renumber_slide_parts(prs)
    prs.save(out_path)
    report.update(res.report())
    report["slides_out"] = len(Presentation(out_path).slides)
    return report


# =========================================================================== starter template
def build_starter_template(out_path: str, *, brand_hex: str = "1F3B57", accent_hex: str = "2F80C0",
                           org: str = "Enterprise PMO") -> None:
    """A tokenised example deck users can download, restyle in PowerPoint and re-upload."""
    from pptx.util import Inches, Pt
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    W, H = prs.slide_width, prs.slide_height
    brand, accent = RGBColor.from_string(brand_hex), RGBColor.from_string(accent_hex)
    blank = prs.slide_layouts[6]

    def bar(slide, title):
        b = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.95))
        b.fill.solid(); b.fill.fore_color.rgb = brand; b.line.fill.background()
        tf = b.text_frame; tf.margin_left = Inches(0.5)
        tf.text = title
        r = tf.paragraphs[0].runs[0]; r.font.size = Pt(26); r.font.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
        tf.paragraphs[0].alignment = PP_ALIGN.LEFT
        f = slide.shapes.add_textbox(Inches(0.5), H - Inches(0.45), W - Inches(1), Inches(0.3))
        f.text_frame.text = "{{pmo.name}}  |  {{report_period}}  |  Confidential"
        f.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
        f.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x6B, 0x77, 0x85)

    def table(slide, cols, row, top=Inches(1.3), height=Inches(0.4)):
        gf = slide.shapes.add_table(2, len(cols), Inches(0.5), top, W - Inches(1), height * 2)
        for i, c in enumerate(cols):
            gf.table.cell(0, i).text = c
            gf.table.cell(1, i).text = row[i]
            for rr in (0, 1):
                for p in gf.table.cell(rr, i).text_frame.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(12)
        return gf

    # 1 title
    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = brand; bg.line.fill.background()
    acc = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(3.55), Inches(1.4), Inches(0.08))
    acc.fill.solid(); acc.fill.fore_color.rgb = accent; acc.line.fill.background()
    tb = s.shapes.add_textbox(Inches(0.6), Inches(2.0), Inches(11), Inches(1.4))
    tb.text_frame.word_wrap = True
    tb.text_frame.text = "{{project.name|default:" + org + "}}"
    tb.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    tb.text_frame.paragraphs[0].runs[0].font.size = Pt(40); tb.text_frame.paragraphs[0].runs[0].font.bold = True
    tb.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
    sb = s.shapes.add_textbox(Inches(0.6), Inches(3.8), Inches(11), Inches(1))
    sb.text_frame.word_wrap = True
    sb.text_frame.text = "Weekly Status Report  |  {{report_period}}"
    p2 = sb.text_frame.add_paragraph(); p2.text = "Prepared by {{prepared_by}} for {{pmo.name}}"
    for p in sb.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(18); r.font.color.rgb = RGBColor(0xD6, 0xE2, 0xEE)

    # 2 exec summary with RAG lamp
    s = prs.slides.add_slide(blank); bar(s, "Executive Summary")
    lamp = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.4), Inches(1.25), Inches(1.3), Inches(1.3))
    lamp.name = "rag:project.rag"; lamp.line.fill.background()
    lamp.text_frame.text = "{{project.rag|rag}}"
    lamp.text_frame.paragraphs[0].runs[0].font.size = Pt(16); lamp.text_frame.paragraphs[0].runs[0].font.bold = True
    body = s.shapes.add_textbox(Inches(0.5), Inches(1.25), Inches(10.5), Inches(1.2))
    body.text_frame.word_wrap = True
    body.text_frame.text = "{{exec_summary}}"
    body.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
    h = s.shapes.add_textbox(Inches(0.5), Inches(2.7), Inches(6), Inches(0.4)); h.text_frame.text = "Accomplishments"
    h.text_frame.paragraphs[0].runs[0].font.bold = True; h.text_frame.paragraphs[0].runs[0].font.color.rgb = brand
    acc_box = s.shapes.add_textbox(Inches(0.5), Inches(3.1), Inches(6), Inches(3.5)); acc_box.text_frame.word_wrap = True
    acc_box.text_frame.text = "• {{status.accomplishments}}"
    h2 = s.shapes.add_textbox(Inches(6.9), Inches(2.7), Inches(6), Inches(0.4)); h2.text_frame.text = "Next Steps"
    h2.text_frame.paragraphs[0].runs[0].font.bold = True; h2.text_frame.paragraphs[0].runs[0].font.color.rgb = brand
    nx = s.shapes.add_textbox(Inches(6.9), Inches(3.1), Inches(6), Inches(3.5)); nx.text_frame.word_wrap = True
    nx.text_frame.text = "• {{status.next_steps}}"
    for box in (acc_box, nx):
        for r in box.text_frame.paragraphs[0].runs:
            r.font.size = Pt(14)

    # 3 RAG dimensions
    s = prs.slides.add_slide(blank); bar(s, "Status at a Glance")
    gf = s.shapes.add_table(5, 3, Inches(0.5), Inches(1.3), Inches(7.4), Inches(2.6))
    rows = [("Dimension", "RAG", "Detail"), ("Schedule", "{{project.rag_schedule|rag}}", "{{project.percent_complete|pct}} complete, due {{project.end_date|date}}"),
            ("Budget", "{{project.rag_budget|rag}}", "{{project.actual_spend|currency}} of {{project.budget|currency}}"),
            ("Scope", "{{project.rag_scope|rag}}", "Phase: {{project.phase}}"),
            ("Resources", "{{project.rag_resource|rag}}", "Sponsor: {{project.sponsor}}")]
    for r, vals in enumerate(rows):
        for c, v in enumerate(vals):
            gf.table.cell(r, c).text = v
    gf.table.columns[0].width = Inches(1.6); gf.table.columns[1].width = Inches(1.2); gf.table.columns[2].width = Inches(4.6)
    cd = CategoryChartData(); cd.categories = ["Green", "Amber", "Red"]; cd.add_series("Projects", (1, 1, 1))
    ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(8.2), Inches(1.3), Inches(4.6), Inches(3.4), cd)
    ch.name = "chart:budget"
    ch.chart.has_legend = True

    # 4 milestones (row repeat)
    s = prs.slides.add_slide(blank); bar(s, "Key Milestones")
    table(s, ["Milestone", "Baseline", "Forecast", "Status", "Owner"],
          ["{{milestones[].name}}", "{{milestones[].baseline_date|date}}", "{{milestones[].forecast_date|date}}",
           "{{milestones[].status}}", "{{milestones[].owner}}"])

    # 5 RAID (row repeat)
    s = prs.slides.add_slide(blank); bar(s, "Top Risks & Issues")
    table(s, ["Type", "Description", "Severity", "Owner", "Mitigation"],
          ["{{raid[].kind|title}}", "{{raid[].title}}", "{{raid[].severity|title}}", "{{raid[].owner}}", "{{raid[].mitigation}}"])
    # 6 per-project repeat (portfolio decks)
    s = prs.slides.add_slide(blank); bar(s, "{{p.name}} ({{p.code}})")
    tb = s.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(12), Inches(3)); tb.text_frame.word_wrap = True
    tb.text_frame.text = "RAG: {{p.rag|rag}}   Complete: {{p.percent_complete|pct}}   Burn: {{p.burn_rate}}%"
    p = tb.text_frame.add_paragraph(); p.text = "Manager: {{p.manager}}   Sponsor: {{p.sponsor}}"
    p = tb.text_frame.add_paragraph(); p.text = "{{p.summary}}"
    s.notes_slide.notes_text_frame.text = "repeat: projects as p\nif: projects"
    prs.save(out_path)
