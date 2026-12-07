"""Format dispatch + starter templates for every format."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Optional

from ..config import settings
from . import convert
from .docx_engine import generate_docx, inspect_docx
from .pdf_engine import generate_pdf, inspect_pdf
from .pptx_engine import build_sections, build_starter_template, generate_pptx, inspect_pptx
from .xlsx_engine import generate_xlsx, inspect_xlsx

SUPPORTED = {"pptx", "docx", "xlsx", "pdf"}


def inspect(path: str, fmt: str) -> dict:
    return {"pptx": inspect_pptx, "docx": inspect_docx, "xlsx": inspect_xlsx, "pdf": inspect_pdf}[fmt](path)


def preview_images(path: str, key: str) -> list[str]:
    """Render page/slide thumbnails (LibreOffice) for the template gallery."""
    out_dir = settings.STORAGE_DIR / "uploads" / f"preview_{key}"
    if out_dir.exists():
        return sorted(str(p) for p in out_dir.glob("page_*.png"))
    pdf = path if path.endswith(".pdf") else convert.to_pdf(path, str(settings.STORAGE_DIR / "uploads"))
    if not pdf:
        return []
    return convert.thumbnails(pdf, str(out_dir), width=480, max_pages=24)


def generate(template_path: str, fmt: str, ctx: dict, *, purpose: str = "STATUS_REPORT", mode: str = "auto",
             mapping: Optional[dict] = None, output_format: Optional[str] = None, brand: str = "#1F3B57",
             filename_stem: str = "document") -> tuple[str, dict]:
    out_dir = settings.STORAGE_DIR / "generated"
    stem = f"{filename_stem}_{uuid.uuid4().hex[:8]}"
    out = str(out_dir / f"{stem}.{fmt}")
    sections = build_sections(ctx, purpose)
    if fmt == "pptx":
        report = generate_pptx(template_path, ctx, out, purpose=purpose, mode=mode, mapping=mapping)
    elif fmt == "docx":
        report = generate_docx(template_path, ctx, out, sections=sections, mode=mode)
    elif fmt == "xlsx":
        report = generate_xlsx(template_path, ctx, out, sections=sections, mode=mode)
    elif fmt == "pdf":
        report = generate_pdf(template_path, ctx, out, sections=sections, brand=brand, mode=mode)
    else:
        raise ValueError(f"Unsupported format {fmt}")
    if output_format == "pdf" and fmt != "pdf":
        pdf = convert.to_pdf(out, str(out_dir))
        if pdf:
            report["converted_from"] = fmt
            out = pdf
        else:
            report["warning"] = "PDF conversion unavailable (LibreOffice not installed); returned the Office file."
    return out, report


# ------------------------------------------------------------------ starters
def build_starters(dest: Path) -> dict[str, str]:
    """Create tokenised starter templates (one per format) that users can download and restyle."""
    from docx import Document
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    p = dest / "starter_status_report.pptx"
    build_starter_template(str(p))
    out["pptx"] = str(p)

    d = Document()
    d.add_heading("{{project.name}} – Weekly Status Report", 0)
    d.add_paragraph("{{report_period}}  |  PMO: {{pmo.name}}  |  Prepared by {{prepared_by}}")
    d.add_heading("Executive summary", 1)
    d.add_paragraph("{{exec_summary}}")
    t = d.add_table(rows=2, cols=2)
    t.style = "Light Grid Accent 1"
    t.cell(0, 0).text, t.cell(0, 1).text = "Overall RAG", "{{project.rag|rag}}"
    t.cell(1, 0).text, t.cell(1, 1).text = "Complete", "{{project.percent_complete|pct}}"
    d.add_heading("Accomplishments", 1)
    d.add_paragraph("{{status.accomplishments}}", style="List Bullet")
    d.add_heading("Milestones", 1)
    t = d.add_table(rows=2, cols=4)
    t.style = "Light Grid Accent 1"
    for i, (h, v) in enumerate([("Milestone", "{{milestones[].name}}"), ("Baseline", "{{milestones[].baseline_date|date}}"),
                                ("Forecast", "{{milestones[].forecast_date|date}}"), ("Status", "{{milestones[].status}}")]):
        t.cell(0, i).text, t.cell(1, i).text = h, v
    d.add_heading("Risks & issues", 1)
    t = d.add_table(rows=2, cols=4)
    t.style = "Light Grid Accent 1"
    for i, (h, v) in enumerate([("Item", "{{raid[].title}}"), ("Severity", "{{raid[].severity}}"),
                                ("Owner", "{{raid[].owner}}"), ("Mitigation", "{{raid[].mitigation}}")]):
        t.cell(0, i).text, t.cell(1, i).text = h, v
    d.add_heading("Next steps", 1)
    d.add_paragraph("{{status.next_steps}}", style="List Bullet")
    p = dest / "starter_status_report.docx"
    d.save(p)
    out["docx"] = str(p)

    wb = Workbook()
    ws = wb.active
    ws.title = "RAID Log"
    ws["A1"] = "{{pmo.name}} – RAID log ({{report_period}})"
    ws["A1"].font = Font(bold=True, size=14)
    hdr = ["Type", "Project", "Title", "Severity", "Score", "Owner", "Mitigation", "Due", "Status"]
    for i, h in enumerate(hdr, start=1):
        c = ws.cell(3, i, h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B57")
    row = ["{{raid[].kind}}", "{{raid[].project}}", "{{raid[].title}}", "{{raid[].severity}}", "{{raid[].score}}",
           "{{raid[].owner}}", "{{raid[].mitigation}}", "{{raid[].due_date}}", "{{raid[].status}}"]
    for i, v in enumerate(row, start=1):
        ws.cell(4, i, v)
    ws.cell(6, 1, "Open items")
    ws.cell(6, 2, "=COUNTA(C4:C5)")
    for col, w in zip("ABCDEFGHI", (10, 22, 40, 10, 8, 16, 40, 12, 10)):
        ws.column_dimensions[col].width = w
    ws2 = wb.create_sheet("Portfolio")
    for i, h in enumerate(["Code", "Project", "PMO", "Manager", "RAG", "% Complete", "Budget", "Actual", "Burn %"], start=1):
        c = ws2.cell(1, i, h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B57")
    for i, v in enumerate(["{{projects[].code}}", "{{projects[].name}}", "{{projects[].pmo}}", "{{projects[].manager}}",
                           "{{projects[].rag|rag}}", "{{projects[].percent_complete}}", "{{projects[].budget}}",
                           "{{projects[].actual_spend}}", "{{projects[].burn_rate}}"], start=1):
        ws2.cell(2, i, v)
    p = dest / "starter_trackers.xlsx"
    wb.save(p)
    out["xlsx"] = str(p)

    p = dest / "starter_letterhead.pdf"
    c = canvas.Canvas(str(p), pagesize=A4)
    W, H = A4
    for page in range(2):
        c.setFillColorRGB(0.12, 0.23, 0.34)
        c.rect(0, H - 60, W, 60, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(40, H - 38, "ENTERPRISE PMO" if page == 0 else "Enterprise PMO – continued")
        c.setFillColorRGB(0.18, 0.5, 0.75)
        c.rect(0, 0, W, 18, fill=1, stroke=0)
        c.setFillColorRGB(0.4, 0.45, 0.5)
        c.setFont("Helvetica", 8)
        c.drawString(40, 26, "Confidential – generated by E-PMO Assistant")
        c.showPage()
    c.save()
    out["pdf"] = str(p)
    return out


def copy_into_storage(src: str, fmt: str) -> str:
    dst = settings.STORAGE_DIR / "templates" / f"{uuid.uuid4().hex}.{fmt}"
    shutil.copy(src, dst)
    return str(dst)
