"""Knowledge documents (SOP / SOW / policies / custom compliance).

* extract_text  – PDF, DOCX, PPTX, XLSX, CSV, TXT/MD
* index / search – lightweight BM25 retrieval scoped to project -> PMO chain
                   (swap for pgvector / Azure AI Search in production)
* analyse_sow   – scope, deliverables, milestones, acceptance, SLAs, payment
* analyse_sop   – obligations (must/shall), cadences, approvals, templates
Both analysers use Claude when available and a rule-based extractor otherwise.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import math
import re
from collections import Counter
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .agents import llm
from .models import KnowledgeChunk

STOP = set("""a an the and or of to in for on at by with from as is are be been was were this that these those it its
shall must should will may can not no all any each per into than then there their our your we you they he she
""".split())


# ------------------------------------------------------------------ extraction
def extract_text(path: str) -> str:
    ext = Path(path).suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        if ext == ".docx":
            from docx import Document
            d = Document(path)
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for r in t.rows:
                    parts.append(" | ".join(c.text for c in r.cells))
            return "\n".join(parts)
        if ext == ".pptx":
            from pptx import Presentation
            out = []
            for s in Presentation(path).slides:
                for sh in s.shapes:
                    if sh.has_text_frame:
                        out.append(sh.text_frame.text)
            return "\n".join(out)
        if ext in (".xlsx", ".xlsm"):
            from openpyxl import load_workbook
            wb = load_workbook(path, data_only=True, read_only=True)
            return "\n".join(" | ".join("" if v is None else str(v) for v in row)
                             for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
        if ext == ".csv":
            return Path(path).read_text(errors="ignore")
        return Path(path).read_text(errors="ignore")
    except Exception as exc:  # noqa: BLE001
        return f"[text extraction failed: {exc}]"


# ------------------------------------------------------------------ retrieval
def _terms(text: str) -> Counter:
    return Counter(w for w in re.findall(r"[a-z0-9][a-z0-9\-\.]{1,}", text.lower()) if w not in STOP)


def chunk(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\s*(?:\d+[\.\)]|[A-Z][A-Z ]{3,}:?$))", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        if len(cur) + len(p) > size and cur:
            out.append(cur)
            cur = cur[-overlap:] + "\n" + p
        else:
            cur = (cur + "\n" + p) if cur else p
    if cur:
        out.append(cur)
    return out


def index_document(db: Session, *, source_type: str, source_id: int, title: str, text: str,
                   pmo_id: Optional[int], project_id: Optional[int]) -> int:
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source_type == source_type,
                                            KnowledgeChunk.source_id == source_id))
    n = 0
    for c in chunk(text):
        db.add(KnowledgeChunk(source_type=source_type, source_id=source_id, pmo_id=pmo_id, project_id=project_id,
                              title=title, text=c, terms=dict(_terms(c))))
        n += 1
    return n


def search(db: Session, query: str, *, pmo_ids: Optional[list[int]] = None, project_id: Optional[int] = None,
           k: int = 5) -> list[dict]:
    q = _terms(query)
    if not q:
        return []
    stmt = select(KnowledgeChunk)
    chunks = list(db.scalars(stmt))
    if pmo_ids is not None or project_id is not None:
        allowed = set(pmo_ids or [])
        chunks = [c for c in chunks if c.pmo_id is None or c.pmo_id in allowed or
                  (project_id is not None and c.project_id == project_id)]
    if not chunks:
        return []
    N = len(chunks)
    avgdl = sum(sum(c.terms.values()) for c in chunks) / N
    df = Counter()
    for c in chunks:
        for t in q:
            if t in c.terms:
                df[t] += 1
    scored = []
    for c in chunks:
        dl = sum(c.terms.values()) or 1
        s = 0.0
        for t in q:
            f = c.terms.get(t, 0)
            if not f:
                continue
            idf = math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * dl / avgdl))
        if project_id is not None and c.project_id == project_id:
            s *= 1.3
        if s > 0:
            scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    return [{"title": c.title, "text": c.text, "score": round(s, 2), "source_type": c.source_type,
             "source_id": c.source_id} for s, c in scored[:k]]


# ------------------------------------------------------------------ analysers
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[ \-/](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[ \-/,]*\d{4}|"
                     r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4}|\d{1,2}/\d{1,2}/\d{4})\b", re.I)
MONEY_RE = re.compile(r"(?:USD|INR|EUR|GBP|\$|₹|€|£)\s?[\d,]+(?:\.\d+)?\s?(?:k|K|M|million|lakh|crore)?")

SOW_SECTIONS = {
    "scope": ["scope of work", "scope of services", "in scope", "scope"],
    "out_of_scope": ["out of scope", "exclusions", "not in scope"],
    "deliverables": ["deliverables", "work products", "outputs"],
    "milestones": ["milestones", "timeline", "schedule", "project plan", "phases"],
    "acceptance": ["acceptance criteria", "acceptance", "sign-off", "sign off"],
    "assumptions": ["assumptions", "dependencies", "client responsibilities", "prerequisites"],
    "slas": ["service levels", "sla", "kpis", "performance standards"],
    "payment": ["payment terms", "fees", "pricing", "commercials", "invoicing", "payment schedule"],
    "governance": ["governance", "reporting", "communication plan", "escalation"],
    "team": ["staffing", "team", "resources", "roles and responsibilities"],
}


def parse_date(s: str) -> Optional[dt.date]:
    s = s.strip().replace(",", "")
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _sectionise(text: str, sections: dict[str, list[str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {k: [] for k in sections}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        low = re.sub(r"^[\d\.\)\s]+", "", line.lower()).rstrip(":")
        hit = None
        if len(low) < 60:
            for key, words in sections.items():
                if any(low == w or low.startswith(w) for w in words):
                    hit = key
                    break
        if hit:
            current = hit
            continue
        if current:
            out[current].append(line.lstrip("-•*·▪ \t"))
    return out


SOW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "client", "contract_value", "start_date", "end_date", "scope", "out_of_scope",
                 "deliverables", "milestones", "acceptance", "assumptions", "slas", "payment", "governance", "risks"],
    "properties": {
        "summary": {"type": "string"}, "client": {"type": "string"}, "contract_value": {"type": "string"},
        "start_date": {"type": "string"}, "end_date": {"type": "string"},
        "scope": {"type": "array", "items": {"type": "string"}},
        "out_of_scope": {"type": "array", "items": {"type": "string"}},
        "deliverables": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                     "required": ["name", "due"], "properties": {"name": {"type": "string"}, "due": {"type": "string"}}}},
        "milestones": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                   "required": ["name", "date"], "properties": {"name": {"type": "string"}, "date": {"type": "string"}}}},
        "acceptance": {"type": "array", "items": {"type": "string"}},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "slas": {"type": "array", "items": {"type": "string"}},
        "payment": {"type": "array", "items": {"type": "string"}},
        "governance": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}},
    },
}


def analyse_sow(text: str) -> dict:
    ai = llm.structured(
        "You are a PMO contracts analyst. Extract the Statement of Work into the schema. Dates as YYYY-MM-DD "
        "when stated, otherwise empty string. Only use facts present in the document; 'risks' are delivery risks "
        "you infer from gaps or tight dates.", text[:150_000], SOW_SCHEMA)
    if ai:
        ai["engine"] = "llm"
        return ai
    sec = _sectionise(text, SOW_SECTIONS)
    milestones = []
    for line in sec["milestones"] + sec["deliverables"]:
        m = DATE_RE.search(line)
        if m:
            name = DATE_RE.sub("", line).strip(" -:|–—()")[:120] or "Milestone"
            milestones.append({"name": name, "date": (parse_date(m.group(0)) or "").__str__()})
    dates = sorted(d for d in (parse_date(m.group(0)) for m in DATE_RE.finditer(text)) if d)
    money = MONEY_RE.findall(text)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    client = re.search(r"(?:between|client|customer)\s*[:\-]?\s*([A-Z][\w&\.\- ]{2,60}?)(?:\s*\(|,|\n| and )", text)
    risks = []
    if not sec["acceptance"]:
        risks.append("No explicit acceptance criteria found; deliverable sign-off may be disputed.")
    if not sec["out_of_scope"]:
        risks.append("No out-of-scope section; high risk of scope creep.")
    if not milestones:
        risks.append("No dated milestones found; baseline schedule must be agreed.")
    return {
        "engine": "rules", "summary": first[:300], "client": client.group(1).strip() if client else "",
        "contract_value": money[0] if money else "",
        "start_date": dates[0].isoformat() if dates else "", "end_date": dates[-1].isoformat() if dates else "",
        "scope": sec["scope"][:40], "out_of_scope": sec["out_of_scope"][:40],
        "deliverables": [{"name": DATE_RE.sub("", d).strip(" -:|")[:160], "due": (lambda m: (parse_date(m.group(0)) or "").__str__() if m else "")(DATE_RE.search(d))}
                         for d in sec["deliverables"][:40]],
        "milestones": milestones[:40], "acceptance": sec["acceptance"][:30], "assumptions": sec["assumptions"][:30],
        "slas": sec["slas"][:30], "payment": sec["payment"][:20], "governance": sec["governance"][:20], "risks": risks,
    }


SOP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "rules", "cadences", "approvals", "templates", "escalation"],
    "properties": {
        "summary": {"type": "string"},
        "rules": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                              "required": ["rule", "category", "mandatory"],
                                              "properties": {"rule": {"type": "string"}, "category": {"type": "string"},
                                                             "mandatory": {"type": "boolean"}}}},
        "cadences": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                 "required": ["activity", "frequency"],
                                                 "properties": {"activity": {"type": "string"}, "frequency": {"type": "string"}}}},
        "approvals": {"type": "array", "items": {"type": "string"}},
        "templates": {"type": "array", "items": {"type": "string"}},
        "escalation": {"type": "array", "items": {"type": "string"}},
    },
}

FREQ = ["daily", "weekly", "fortnightly", "bi-weekly", "biweekly", "monthly", "quarterly", "annually", "per sprint",
        "every sprint", "before go-live", "before release"]


def analyse_sop(text: str) -> dict:
    ai = llm.structured(
        "You are a PMO governance analyst. Turn this Standard Operating Procedure into rules a PMO bot can "
        "enforce: obligations, recurring cadences, approval gates, required templates and escalation paths.",
        text[:150_000], SOP_SCHEMA)
    if ai:
        ai["engine"] = "llm"
        return ai
    sentences = re.split(r"(?<=[\.\n])\s+", text)
    rules, cadences, approvals, templates, escal = [], [], [], [], []
    for s in sentences:
        s1 = " ".join(s.split())
        low = s1.lower()
        if len(s1) < 12 or len(s1) > 400:
            continue
        if re.search(r"\b(must|shall|required|mandatory|is responsible for|will ensure)\b", low):
            cat = ("Reporting" if "report" in low else "Change" if "change" in low or "cab" in low else
                   "Risk" if "risk" in low or "issue" in low else "Resourcing" if "resource" in low or "rrf" in low else
                   "Quality" if "test" in low or "quality" in low else "Governance")
            rules.append({"rule": s1, "category": cat, "mandatory": bool(re.search(r"\b(must|shall|mandatory)\b", low))})
        for f in FREQ:
            if f in low:
                cadences.append({"activity": s1[:160], "frequency": f})
                break
        if re.search(r"\b(approv|sign[- ]?off|authori[sz])", low):
            approvals.append(s1)
        if re.search(r"\b(template|format|deck|form)\b", low):
            templates.append(s1)
        if "escalat" in low:
            escal.append(s1)
    return {"engine": "rules", "summary": " ".join(text.split())[:300], "rules": rules[:80], "cadences": cadences[:30],
            "approvals": approvals[:30], "templates": templates[:20], "escalation": escal[:20]}


CONTROLS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["controls"],
    "properties": {"controls": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["ref", "title", "domain", "phase", "evidence", "severity"],
        "properties": {"ref": {"type": "string"}, "title": {"type": "string"}, "domain": {"type": "string"},
                       "phase": {"type": "string", "enum": ["Initiation", "Planning", "Execution", "Closure", "Continuous"]},
                       "evidence": {"type": "string"},
                       "severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]}}}}},
}


def extract_controls(path: str, text: str) -> list[dict]:
    """Custom compliance upload -> control list.

    Spreadsheets/CSVs with headers (ref/id, title/control/requirement, domain, phase, evidence, severity)
    are read directly; documents are parsed by Claude, else by numbered-clause / must-shall rules."""
    ext = Path(path).suffix.lower()
    rows: list[dict] = []
    if ext in (".xlsx", ".csv"):
        if ext == ".csv":
            reader = csv.DictReader(io.StringIO(Path(path).read_text(errors="ignore")))
            table = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in reader]
        else:
            from openpyxl import load_workbook
            ws = load_workbook(path, data_only=True).worksheets[0]
            it = ws.iter_rows(values_only=True)
            head = [str(h or "").strip().lower() for h in next(it)]
            table = [{head[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(head)} for r in it]

        def pick(r, *names):
            for n in names:
                for k, v in r.items():
                    if n in k and v:
                        return v
            return ""
        for i, r in enumerate(table, start=1):
            title = pick(r, "title", "control", "requirement", "description")
            if not title:
                continue
            rows.append({"ref": pick(r, "ref", "id", "clause", "number") or f"C-{i:03d}", "title": title[:300],
                         "domain": pick(r, "domain", "category", "family"), "phase": pick(r, "phase") or "Execution",
                         "evidence": pick(r, "evidence", "artifact"), "severity": (pick(r, "severity", "priority") or "HIGH").upper()[:10]})
        return rows
    ai = llm.structured("Extract auditable compliance controls a project must evidence from this policy or standard.",
                        text[:150_000], CONTROLS_SCHEMA)
    if ai and ai.get("controls"):
        return ai["controls"]
    for line in text.splitlines():
        s = " ".join(line.split())
        m = re.match(r"^((?:[A-Z]{1,4}[\.\-]?)?\d+(?:\.\d+)*[a-z]?)[\)\.:\s]+(.{12,300})$", s)
        if m and re.search(r"\b(must|shall|required|ensure|should)\b", s.lower()):
            rows.append({"ref": m.group(1), "title": m.group(2), "domain": "", "phase": "Execution",
                         "evidence": "", "severity": "HIGH"})
        elif re.search(r"\b(must|shall)\b", s.lower()) and 20 < len(s) < 300:
            rows.append({"ref": f"C-{len(rows) + 1:03d}", "title": s, "domain": "", "phase": "Execution",
                         "evidence": "", "severity": "MEDIUM"})
    return rows[:200]
