"""Specialised sub-agents: Resource Allocation, Meeting (MoM), Reporting, Compliance."""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import RRF, Allocation, Project, Resource
from . import llm

GRADES = ["Junior", "Associate", "Mid", "Senior", "Lead", "Principal", "Architect"]
SYNONYMS = {"react": {"react", "reactjs", "react.js", "frontend"}, "qa": {"qa", "testing", "selenium", "test automation"},
            "devops": {"devops", "kubernetes", "terraform", "ci/cd"}, "python": {"python", "django", "fastapi"},
            "network": {"network", "cisco", "ccnp", "sd-wan"}, "cloud": {"aws", "azure", "gcp", "cloud"}}


# ======================================================================= Resource Allocation Agent
def _norm(skills) -> set[str]:
    out = set()
    for s in skills or []:
        s = s.lower().strip()
        out.add(s)
        for key, syn in SYNONYMS.items():
            if s in syn:
                out |= syn | {key}
    return out


def availability(res: Resource, start: dt.date, end: dt.date) -> int:
    """Minimum free % across the window (sampled weekly)."""
    free = res.capacity_pct
    d = start
    while d <= end:
        used = sum(a.percent for a in res.allocations if a.status != "RELEASED" and a.start_date <= d <= a.end_date)
        free = min(free, res.capacity_pct - used)
        d += dt.timedelta(days=7)
    return max(free, 0)


def match_resources(db: Session, *, skills: list[str], role_title: str = "", percent: int = 100,
                    start: Optional[dt.date] = None, end: Optional[dt.date] = None, grade: str = "",
                    limit: int = 5) -> list[dict]:
    start = start or dt.date.today()
    end = end or start + dt.timedelta(days=90)
    want = _norm(skills) | _norm([w for w in re.findall(r"[a-zA-Z\.\+#]+", role_title.lower()) if len(w) > 2])
    out = []
    for r in db.scalars(select(Resource)):
        have = _norm(r.skills)
        overlap = len(want & have)
        skill_score = overlap / max(len(_norm(skills)) or 1, 1)
        free = availability(r, start, end)
        if overlap == 0 and role_title and role_title.lower().split()[-1] not in r.role_title.lower():
            continue
        avail_score = min(free / max(percent, 1), 1.0)
        grade_score = 1.0
        if grade and grade in GRADES and r.grade in GRADES:
            grade_score = max(0, 1 - abs(GRADES.index(grade) - GRADES.index(r.grade)) * 0.3)
        bench = 1.0 if free == r.capacity_pct else 0.0
        score = round(100 * (0.5 * min(skill_score, 1) + 0.3 * avail_score + 0.1 * grade_score + 0.1 * bench), 1)
        out.append({"resource_id": r.id, "name": r.name, "role": r.role_title, "grade": r.grade, "skills": r.skills,
                    "location": r.location, "free_pct": free, "on_bench": bench == 1.0, "score": score,
                    "fits": free >= percent, "employment_type": r.employment_type,
                    "why": f"{overlap} matching skills, {free}% free from {start:%d %b} to {end:%d %b}"
                           + (", currently on bench" if bench else "")})
    out.sort(key=lambda x: (-x["fits"], -x["score"]))
    return out[:limit]


def process_rrf(db: Session, rrf: RRF) -> dict:
    """RRF workflow step 2-3: match, then propose or trigger hiring."""
    cands = match_resources(db, skills=rrf.skills, role_title=rrf.role_title, percent=rrf.percent,
                            start=rrf.start_date, end=rrf.end_date, grade=rrf.grade)
    fit = [c for c in cands if c["fits"]]
    if fit:
        rrf.status = "PROPOSED"
        rrf.proposed_resource_id = fit[0]["resource_id"]
        rrf.decision_notes = f"Best match {fit[0]['name']} ({fit[0]['score']}): {fit[0]['why']}"
    else:
        # look for someone on a lower-priority project who could be re-prioritised
        rrf.status = "HIRING" if not cands else "MATCHING"
        rrf.decision_notes = ("No internal capacity. Recommend contractor / hiring request." if not cands else
                              "Partial matches only. Consider re-prioritising: " +
                              ", ".join(f"{c['name']} ({c['free_pct']}% free)" for c in cands[:3]))
    return {"candidates": cands, "status": rrf.status, "notes": rrf.decision_notes}


def allocate(db: Session, rrf: RRF, resource_id: int, soft: bool = False) -> Allocation:
    a = Allocation(resource_id=resource_id, project_id=rrf.project_id, percent=rrf.percent, start_date=rrf.start_date,
                   end_date=rrf.end_date, billable=rrf.billable, status="SOFT_BLOCK" if soft else "CONFIRMED", rrf_id=rrf.id)
    db.add(a)
    rrf.status = "FULFILLED" if not soft else "APPROVED"
    rrf.proposed_resource_id = resource_id
    return a


# ======================================================================= Meeting / Scrum Agent
MOM_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["summary", "decisions", "actions", "risks"],
    "properties": {
        "summary": {"type": "string"},
        "decisions": {"type": "array", "items": {"type": "string"}},
        "actions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["title", "owner", "due"],
                                                "properties": {"title": {"type": "string"}, "owner": {"type": "string"},
                                                               "due": {"type": "string"}}}},
        "risks": {"type": "array", "items": {"type": "string"}},
    },
}


def extract_minutes(transcript: str, meeting_type: str = "") -> dict:
    ai = llm.structured(
        f"You write Minutes of Meeting for a PMO ({meeting_type or 'project'} meeting). Summarise in 3-5 sentences, "
        "list decisions, action items with owner and due date (YYYY-MM-DD or empty), and new risks.",
        transcript[:120_000], MOM_SCHEMA)
    if ai:
        ai["engine"] = "llm"
        return ai
    lines = [l.strip() for l in transcript.splitlines() if l.strip()]
    actions, decisions, risks = [], [], []
    for l in lines:
        speaker, _, said = l.partition(":") if re.match(r"^[A-Z][\w .'-]{1,40}:", l) else ("", "", l)
        low = said.lower()
        m = re.search(r"\b(?:action|todo|to do)\b[:\-]?\s*(.+)", said, re.I)
        will = re.search(r"\b(I|we|[A-Z][a-z]+)\s+will\s+(.+)", said)
        due = re.search(r"\b(by|before|on)\s+(monday|tuesday|wednesday|thursday|friday|tomorrow|eod|next week|\d{1,2} \w+)", low)
        if m or will:
            owner = speaker.strip() if (will and will.group(1) in ("I", "we")) else (will.group(1) if will else speaker.strip())
            actions.append({"title": (m.group(1) if m else will.group(2)).strip(" ."), "owner": owner,
                            "due": due.group(2) if due else ""})
        if re.search(r"\b(decided|agreed|approved|go ahead|sign(ed)? off)\b", low):
            decisions.append(said.strip())
        if re.search(r"\b(risk|blocker|blocked|delay|concern|issue)\b", low):
            risks.append(said.strip())
    summary = " ".join(lines[:3])[:400]
    return {"engine": "rules", "summary": summary, "decisions": decisions[:15], "actions": actions[:25], "risks": risks[:15]}


# ======================================================================= Reporting Agent
def status_narrative(ctx: dict) -> str:
    """Executive narrative for a project / PMO context."""
    if llm.available():
        out = llm.structured(
            "You are an EPMO reporting analyst. Write a crisp executive status update (max 120 words) and 3 "
            "headline bullets from this data. Be factual; no invented numbers.",
            str({k: ctx[k] for k in ("project", "kpi", "status", "risks", "milestones", "delivery") if k in ctx})[:60_000],
            {"type": "object", "additionalProperties": False, "required": ["narrative", "headlines"],
             "properties": {"narrative": {"type": "string"}, "headlines": {"type": "array", "items": {"type": "string"}}}},
            effort="low")
        if out:
            return out["narrative"] + "\n" + "\n".join(f"• {h}" for h in out["headlines"])
    return ctx.get("exec_summary", "")


# ======================================================================= Compliance / SOW agent
def sow_drift(project: Project, sow_analysis: dict) -> list[str]:
    """Compare a project's plan to its SOW: missing milestones, late deliverables, end-date drift."""
    findings = []
    names = {m.name.lower() for m in project.milestones}
    for ms in sow_analysis.get("milestones", []):
        if ms["name"].lower() not in names:
            findings.append(f"SOW milestone not in plan: {ms['name']} ({ms.get('date') or 'no date'})")
    try:
        sow_end = dt.date.fromisoformat(sow_analysis.get("end_date") or "")
        if project.end_date and project.end_date > sow_end:
            findings.append(f"Plan end {project.end_date:%d %b %Y} is after SOW end {sow_end:%d %b %Y}")
    except ValueError:
        pass
    for d in sow_analysis.get("deliverables", []):
        try:
            due = dt.date.fromisoformat(d.get("due") or "")
            if due < dt.date.today():
                findings.append(f"SOW deliverable due {due:%d %b} – confirm acceptance: {d['name'][:80]}")
        except ValueError:
            continue
    return findings
