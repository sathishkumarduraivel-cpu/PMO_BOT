"""Portfolio / project metrics shared by dashboards, the bot and document generation."""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RRF, Defect, Milestone, PMO, Project, RaidItem, Resource, Sprint
from .rbac import descendants

RAG_ORDER = {"R": 0, "A": 1, "G": 2}


def today() -> dt.date:
    return dt.date.today()


# ------------------------------------------------------------------ RAG engine
def computed_rag(p: Project) -> str:
    """Overall RAG = override if set, else worst of the four dimensions,
    with automatic downgrades for budget burn and schedule slippage."""
    if p.rag_override:
        return p.rag_override
    dims = [p.rag_schedule, p.rag_budget, p.rag_scope, p.rag_resource]
    budget = (p.budget_capex or 0) + (p.budget_opex or 0)
    if budget:
        burn = (p.forecast_spend or p.actual_spend or 0) / budget
        dims.append("R" if burn > 1.10 else "A" if burn > 1.0 else "G")
    if p.start_date and p.end_date and p.end_date > p.start_date:
        elapsed = (min(today(), p.end_date) - p.start_date).days / (p.end_date - p.start_date).days
        gap = elapsed * 100 - (p.percent_complete or 0)
        dims.append("R" if gap > 25 else "A" if gap > 10 else "G")
    return min(dims, key=lambda r: RAG_ORDER.get(r, 2))


def budget_total(p: Project) -> float:
    return (p.budget_capex or 0) + (p.budget_opex or 0)


def burn_rate(p: Project) -> float:
    b = budget_total(p)
    return round(100 * (p.actual_spend or 0) / b, 1) if b else 0.0


# ------------------------------------------------------------------ serializers
def project_row(p: Project) -> dict:
    return {
        "id": p.id, "code": p.code, "name": p.name, "pmo_id": p.pmo_id, "pmo": p.pmo.name if p.pmo else "",
        "type": p.project_type, "business_unit": p.business_unit, "sponsor": p.sponsor,
        "manager": p.manager.full_name if p.manager else "", "phase": p.phase, "status": p.status,
        "rag": computed_rag(p), "rag_schedule": p.rag_schedule, "rag_budget": p.rag_budget,
        "rag_scope": p.rag_scope, "rag_resource": p.rag_resource, "percent_complete": p.percent_complete,
        "start_date": p.start_date.isoformat() if p.start_date else None,
        "end_date": p.end_date.isoformat() if p.end_date else None,
        "budget": budget_total(p), "budget_capex": p.budget_capex, "budget_opex": p.budget_opex,
        "actual_spend": p.actual_spend, "forecast_spend": p.forecast_spend, "burn_rate": burn_rate(p),
        "expected_benefit": p.expected_benefit, "realized_benefit": p.realized_benefit,
        "strategic_score": p.strategic_score, "priority": p.priority, "summary": p.summary,
        "external_refs": p.external_refs or {},
    }


def raid_row(r: RaidItem) -> dict:
    return {"id": r.id, "project_id": r.project_id, "project": r.project.name if r.project else "", "kind": r.kind,
            "title": r.title, "description": r.description, "probability": r.probability, "impact": r.impact,
            "score": r.probability * r.impact, "severity": r.severity, "owner": r.owner, "mitigation": r.mitigation,
            "due_date": r.due_date.isoformat() if r.due_date else "", "status": r.status, "escalated": r.escalated}


def milestone_row(m: Milestone) -> dict:
    slip = (m.forecast_date - m.baseline_date).days if m.forecast_date and m.baseline_date else 0
    return {"id": m.id, "name": m.name, "baseline_date": m.baseline_date.isoformat() if m.baseline_date else "",
            "forecast_date": m.forecast_date.isoformat() if m.forecast_date else "",
            "actual_date": m.actual_date.isoformat() if m.actual_date else "", "status": m.status,
            "owner": m.owner, "slip_days": slip}


# ------------------------------------------------------------------ scopes
def projects_in(db: Session, pmo_ids: Iterable[int], include_closed: bool = False) -> list[Project]:
    q = select(Project).where(Project.pmo_id.in_(list(pmo_ids)))
    if not include_closed:
        q = q.where(Project.status.in_(["ACTIVE", "ON_HOLD", "PROPOSED"]))
    return list(db.scalars(q.order_by(Project.name)))


def subtree_projects(db: Session, pmo_id: int, allowed: Optional[set[int]] = None) -> list[Project]:
    ids = descendants(db, pmo_id)
    if allowed is not None:
        ids = [i for i in ids if i in allowed]
    return projects_in(db, ids)


# ------------------------------------------------------------------ aggregates
def portfolio_summary(projects: list[Project]) -> dict:
    rags = Counter(computed_rag(p) for p in projects)
    budget = sum(budget_total(p) for p in projects)
    capex = sum(p.budget_capex or 0 for p in projects)
    opex = sum(p.budget_opex or 0 for p in projects)
    actual = sum(p.actual_spend or 0 for p in projects)
    forecast = sum(p.forecast_spend or 0 for p in projects)
    exp_ben = sum(p.expected_benefit or 0 for p in projects)
    real_ben = sum(p.realized_benefit or 0 for p in projects)
    return {
        "project_count": len(projects),
        "rag": {"G": rags.get("G", 0), "A": rags.get("A", 0), "R": rags.get("R", 0)},
        "health_index": round(100 * (rags.get("G", 0) + 0.5 * rags.get("A", 0)) / len(projects), 1) if projects else 0,
        "budget": budget, "capex": capex, "opex": opex, "actual_spend": actual, "forecast_spend": forecast,
        "variance": budget - forecast, "burn_rate": round(100 * actual / budget, 1) if budget else 0,
        "expected_benefit": exp_ben, "realized_benefit": real_ben,
        "benefit_realization": round(100 * real_ben / exp_ben, 1) if exp_ben else 0,
        "avg_completion": round(sum(p.percent_complete or 0 for p in projects) / len(projects), 1) if projects else 0,
    }


def raid_for(db: Session, project_ids: list[int], kinds=("RISK", "ISSUE"), open_only=True) -> list[RaidItem]:
    if not project_ids:
        return []
    q = select(RaidItem).where(RaidItem.project_id.in_(project_ids), RaidItem.kind.in_(kinds))
    if open_only:
        q = q.where(RaidItem.status != "CLOSED")
    items = list(db.scalars(q))
    items.sort(key=lambda r: -(r.probability * r.impact))
    return items


def delivery_metrics(db: Session, project_ids: list[int]) -> dict:
    if not project_ids:
        return {"velocity": [], "say_do": 0, "defects": {}, "open_defects": 0, "mttr_days": 0}
    sprints = list(db.scalars(select(Sprint).where(Sprint.project_id.in_(project_ids)).order_by(Sprint.start_date)))
    by_name: dict[str, dict] = defaultdict(lambda: {"committed": 0, "completed": 0})
    for s in sprints:
        by_name[s.name]["committed"] += s.committed_points
        by_name[s.name]["completed"] += s.completed_points
    velocity = [{"sprint": k, **v} for k, v in by_name.items()][-8:]
    committed = sum(v["committed"] for v in velocity)
    completed = sum(v["completed"] for v in velocity)
    defects = list(db.scalars(select(Defect).where(Defect.project_id.in_(project_ids))))
    open_d = [d for d in defects if d.status not in ("CLOSED", "RESOLVED")]
    resolved = [d for d in defects if d.resolved_on and d.opened_on]
    mttr = round(sum((d.resolved_on - d.opened_on).days for d in resolved) / len(resolved), 1) if resolved else 0
    current = next((s for s in reversed(sprints) if s.status == "ACTIVE"), sprints[-1] if sprints else None)
    return {
        "velocity": velocity,
        "say_do": round(100 * completed / committed, 1) if committed else 0,
        "defects": dict(Counter(d.priority for d in open_d)),
        "open_defects": len(open_d),
        "mttr_days": mttr,
        "current_sprint": {"name": current.name, "committed": current.committed_points,
                           "completed": current.completed_points, "burndown": current.burndown or []} if current else None,
    }


# ------------------------------------------------------------------ resources
def resource_load(db: Session, on: Optional[dt.date] = None) -> list[dict]:
    on = on or today()
    rows = []
    for r in db.scalars(select(Resource).order_by(Resource.name)):
        active = [a for a in r.allocations if a.status != "RELEASED" and a.start_date <= on <= a.end_date]
        alloc = sum(a.percent for a in active)
        upcoming_rolloff = min((a.end_date for a in active), default=None)
        rows.append({
            "id": r.id, "name": r.name, "role": r.role_title, "grade": r.grade, "department": r.department,
            "skills": r.skills or [], "location": r.location, "home_pmo_id": r.home_pmo_id,
            "capacity": r.capacity_pct, "allocated": alloc, "available": max(0, r.capacity_pct - alloc),
            "billable_pct": sum(a.percent for a in active if a.billable),
            "on_bench": alloc == 0, "over_allocated": alloc > r.capacity_pct,
            "rolloff_date": upcoming_rolloff.isoformat() if upcoming_rolloff else None,
            "employment_type": r.employment_type, "cost_rate": r.cost_rate,
            "assignments": [{"project_id": a.project_id, "project": a.project.name, "percent": a.percent,
                             "end_date": a.end_date.isoformat(), "status": a.status, "billable": a.billable}
                            for a in active],
        })
    return rows


def capacity_heatmap(db: Session, months: int = 6) -> dict:
    """Demand vs supply per role family for the next N months (allocations + open RRFs)."""
    start = today().replace(day=1)
    labels, points = [], []
    for i in range(months):
        y, m = start.year + (start.month - 1 + i) // 12, (start.month - 1 + i) % 12 + 1
        d = dt.date(y, m, 15)
        labels.append(d.strftime("%b %Y"))
        points.append(d)
    resources = list(db.scalars(select(Resource)))
    rrfs = list(db.scalars(select(RRF).where(RRF.status.in_(["SUBMITTED", "MATCHING", "PROPOSED", "HIRING", "APPROVED"]))))
    families = sorted({_family(r.role_title) for r in resources} | {_family(x.role_title) for x in rrfs})
    grid = []
    for fam in families:
        row = {"role": fam, "cells": []}
        for d in points:
            supply = sum(r.capacity_pct for r in resources if _family(r.role_title) == fam) / 100
            demand = sum(a.percent for r in resources if _family(r.role_title) == fam
                         for a in r.allocations if a.status != "RELEASED" and a.start_date <= d <= a.end_date) / 100
            demand += sum(x.percent * x.count for x in rrfs if _family(x.role_title) == fam
                          and x.start_date <= d <= x.end_date and x.status != "APPROVED") / 100
            row["cells"].append({"supply": round(supply, 1), "demand": round(demand, 1),
                                 "gap": round(supply - demand, 1)})
        grid.append(row)
    return {"months": labels, "rows": grid}


def _family(title: str) -> str:
    t = title.lower()
    for key, fam in (("qa", "QA / Test"), ("test", "QA / Test"), ("react", "Frontend"), ("frontend", "Frontend"),
                     ("ui", "UX / UI"), ("ux", "UX / UI"), ("backend", "Backend"), ("java", "Backend"),
                     ("python", "Backend"), ("devops", "DevOps / SRE"), ("sre", "DevOps / SRE"),
                     ("network", "Network"), ("cloud", "Cloud / Infra"), ("infra", "Cloud / Infra"),
                     ("system", "Cloud / Infra"), ("security", "Security"), ("data", "Data"),
                     ("scrum", "Delivery"), ("project", "Delivery"), ("business analyst", "Business Analysis")):
        if key in t:
            return fam
    return "Other"


def team_view(db: Session, pmo: PMO) -> dict:
    """Team dashboard: everyone allocated to projects in this PMO subtree."""
    project_ids = {p.id for p in subtree_projects(db, pmo.id)}
    loads = [r for r in resource_load(db) if any(a["project_id"] in project_ids for a in r["assignments"])
             or r["home_pmo_id"] == pmo.id]
    return {
        "members": loads,
        "headcount": len(loads),
        "avg_utilization": round(sum(min(r["allocated"], 100) for r in loads) / len(loads), 1) if loads else 0,
        "over_allocated": [r["name"] for r in loads if r["over_allocated"]],
        "rolling_off_30d": [r for r in loads if r["rolloff_date"] and
                            dt.date.fromisoformat(r["rolloff_date"]) <= today() + dt.timedelta(days=30)],
    }
