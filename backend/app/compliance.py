"""Compliance engine: built-in packs, applying frameworks to projects, scoring and gaps."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .compliance_catalog import FRAMEWORKS, project_type
from .models import ComplianceControl, ComplianceFramework, Project, ProjectControl, ProjectFramework

PHASE_OFFSET = {"Initiation": 0.05, "Planning": 0.2, "Execution": 0.6, "Closure": 0.95, "Continuous": 0.5}
STATUS_WEIGHT = {"COMPLIANT": 1.0, "NA": None, "IN_PROGRESS": 0.5, "NOT_STARTED": 0.0, "NON_COMPLIANT": 0.0}
SEV_WEIGHT = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}


def seed_builtin(db: Session) -> None:
    existing = {f.code for f in db.scalars(select(ComplianceFramework))}
    for code, spec in FRAMEWORKS.items():
        if code in existing:
            continue
        fw = ComplianceFramework(code=code, name=spec["name"], category=spec["category"], version=spec["version"],
                                 description=spec["description"], is_builtin=True)
        for ref, title, domain, phase, evidence, sev in spec["controls"]:
            fw.controls.append(ComplianceControl(ref=ref, title=title, domain=domain, phase=phase, evidence=evidence,
                                                 severity=sev))
        db.add(fw)
    db.flush()


def framework_text(fw: ComplianceFramework) -> str:
    return f"{fw.name} ({fw.code}) {fw.description}\n" + "\n".join(
        f"{c.ref}: {c.title}. Evidence: {c.evidence}. Phase: {c.phase}. Severity: {c.severity}." for c in fw.controls)


def _due(project: Project, phase: str) -> Optional[dt.date]:
    if not (project.start_date and project.end_date):
        return None
    span = (project.end_date - project.start_date).days
    return project.start_date + dt.timedelta(days=int(span * PHASE_OFFSET.get(phase, 0.6)))


def apply_frameworks(db: Session, project: Project, framework_ids: Iterable[int], mandatory: bool = True) -> int:
    """Attach frameworks and create one tracked control per requirement (idempotent)."""
    added = 0
    have = {pf.framework_id for pf in db.scalars(select(ProjectFramework).where(ProjectFramework.project_id == project.id))}
    have_ctrl = {pc.control_id for pc in db.scalars(select(ProjectControl).where(ProjectControl.project_id == project.id))}
    for fid in framework_ids:
        fw = db.get(ComplianceFramework, fid)
        if fw is None:
            continue
        if fid not in have:
            db.add(ProjectFramework(project_id=project.id, framework_id=fid, mandatory=mandatory))
        for c in fw.controls:
            if c.id not in have_ctrl:
                db.add(ProjectControl(project_id=project.id, control_id=c.id, due_date=_due(project, c.phase)))
                added += 1
    db.flush()
    return added


def default_framework_ids(db: Session, category: str) -> dict[str, list[int]]:
    t = project_type(category)
    by_code = {f.code: f.id for f in db.scalars(select(ComplianceFramework))}
    return {"required": [by_code[c] for c in t["required"] if c in by_code],
            "recommended": [by_code[c] for c in t["recommended"] if c in by_code]}


def score(items: list[ProjectControl]) -> dict:
    num = den = 0.0
    counts: dict[str, int] = defaultdict(int)
    overdue = 0
    today = dt.date.today()
    for pc in items:
        counts[pc.status] += 1
        w = STATUS_WEIGHT.get(pc.status)
        if w is None:
            continue
        sw = SEV_WEIGHT.get(pc.control.severity, 2)
        num += w * sw
        den += sw
        if pc.status not in ("COMPLIANT", "NA") and pc.due_date and pc.due_date < today:
            overdue += 1
    pct = round(100 * num / den, 1) if den else 100.0
    rag = "G" if pct >= 85 and not counts.get("NON_COMPLIANT") else "A" if pct >= 60 else "R"
    return {"score": pct, "rag": rag, "counts": dict(counts), "overdue": overdue, "total": len(items)}


def project_compliance(db: Session, project_id: int) -> dict:
    pcs = list(db.scalars(select(ProjectControl).where(ProjectControl.project_id == project_id)))
    fws = list(db.scalars(select(ProjectFramework).where(ProjectFramework.project_id == project_id)))
    by_fw: dict[int, list[ProjectControl]] = defaultdict(list)
    for pc in pcs:
        by_fw[pc.control.framework_id].append(pc)
    today = dt.date.today()
    gaps = [pc for pc in pcs if pc.status == "NON_COMPLIANT" or
            (pc.status not in ("COMPLIANT", "NA") and pc.due_date and pc.due_date < today)]
    gaps.sort(key=lambda pc: (-SEV_WEIGHT.get(pc.control.severity, 2), pc.due_date or dt.date.max))
    return {
        "overall": score(pcs),
        "frameworks": [{"id": pf.framework_id, "code": pf.framework.code, "name": pf.framework.name,
                        "category": pf.framework.category, "mandatory": pf.mandatory,
                        "is_builtin": pf.framework.is_builtin, **score(by_fw.get(pf.framework_id, []))} for pf in fws],
        "controls": [control_row(pc) for pc in sorted(pcs, key=lambda p: (p.control.framework.code, p.control.ref))],
        "gaps": [control_row(pc) for pc in gaps[:25]],
    }


def control_row(pc: ProjectControl) -> dict:
    c = pc.control
    return {"id": pc.id, "framework": c.framework.code, "ref": c.ref, "title": c.title, "domain": c.domain,
            "phase": c.phase, "evidence_required": c.evidence, "severity": c.severity, "status": pc.status,
            "owner": pc.owner, "evidence_note": pc.evidence_note, "evidence_file": bool(pc.evidence_file),
            "due_date": pc.due_date.isoformat() if pc.due_date else None}


def portfolio_compliance(db: Session, projects: list[Project]) -> dict:
    """EPMO view: compliance score per project and a framework x project heatmap."""
    rows, frameworks = [], set()
    for p in projects:
        pc = project_compliance(db, p.id)
        cells = {f["code"]: f["score"] for f in pc["frameworks"]}
        frameworks |= set(cells)
        rows.append({"project_id": p.id, "project": p.name, "category": p.category, **pc["overall"], "cells": cells,
                     "critical_gaps": sum(1 for g in pc["gaps"] if g["severity"] == "CRITICAL")})
    scored = [r for r in rows if r["total"]]
    return {"frameworks": sorted(frameworks), "rows": rows,
            "avg_score": round(sum(r["score"] for r in scored) / len(scored), 1) if scored else 100.0,
            "non_compliant_projects": sum(1 for r in scored if r["rag"] == "R")}
