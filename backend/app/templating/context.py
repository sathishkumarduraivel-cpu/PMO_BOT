"""Builds the data context that every template is filled from.

The same dictionary feeds PPTX, DOCX, XLSX and PDF, so one set of tokens
works in every format.  `TOKEN_CATALOG` is shown in the UI as help text.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import metrics as M
from ..models import RRF, ChangeRequest, Meeting, PMO, ProcurementItem, Project
from ..rbac import descendants
from .tokens import RAG_WORD

TOKEN_CATALOG: dict[str, list[tuple[str, str]]] = {
    "General": [
        ("today", "Generation date (use |date)"), ("report_period", "e.g. Week ending 04 Dec 2026"),
        ("org.name", "Organisation name"), ("prepared_by", "User who generated the document"),
    ],
    "PMO": [
        ("pmo.name", "PMO name"), ("pmo.type", "EPMO / INFRA / DEV / ACCOUNT / PROJECT / TEAM"),
        ("pmo.account", "Account / client"), ("pmo.business_unit", "Business unit"),
        ("pmo.lead", "PMO lead"), ("pmo.methodology", "Agile / ITIL / ..."),
    ],
    "Project": [
        ("project.name", ""), ("project.code", ""), ("project.manager", ""), ("project.sponsor", ""),
        ("project.phase", ""), ("project.rag", "Overall RAG letter (use |rag for word)"),
        ("project.rag_schedule", ""), ("project.rag_budget", ""), ("project.rag_scope", ""),
        ("project.rag_resource", ""), ("project.percent_complete", "use |pct"),
        ("project.start_date", "use |date"), ("project.end_date", "use |date"),
        ("project.budget", "use |currency"), ("project.actual_spend", "use |currency"),
        ("project.forecast_spend", "use |currency"), ("project.burn_rate", "% of budget spent"),
        ("project.summary", "Executive summary"),
    ],
    "Status": [
        ("status.accomplishments", "List -> one bullet each"), ("status.next_steps", "List -> bullets"),
        ("status.escalations", "List -> bullets"), ("exec_summary", "Generated executive summary"),
    ],
    "Lists (use in a table row or paragraph)": [
        ("milestones[].name", "also baseline_date, forecast_date, status, owner, slip_days"),
        ("risks[].title", "also severity, owner, mitigation, score, due_date, status"),
        ("issues[].title", "same fields as risks"), ("actions[].title", "owner, due_date, status"),
        ("decisions[].title", ""), ("dependencies[].title", ""),
        ("changes[].key", "title, change_type, risk_level, cab_status, window_start"),
        ("procurement[].po_number", "vendor, item, amount, status, expected_date"),
        ("defects[].key", "title, priority, status, assignee"),
        ("sprints[].name", "committed, completed"), ("team[].name", "role, allocated, rolloff_date"),
        ("rrfs[].code", "role_title, status, start_date, percent"),
        ("projects[].name", "Portfolio decks: code, rag, manager, percent_complete, budget, burn_rate"),
    ],
    "Portfolio / KPIs": [
        ("kpi.project_count", ""), ("kpi.rag.G", ""), ("kpi.rag.A", ""), ("kpi.rag.R", ""),
        ("kpi.health_index", ""), ("kpi.budget", "|currency"), ("kpi.actual_spend", "|currency"),
        ("kpi.burn_rate", ""), ("kpi.benefit_realization", ""), ("delivery.say_do", "Say/do ratio %"),
        ("delivery.open_defects", ""), ("delivery.mttr_days", ""),
    ],
    "Charts (name a chart shape chart:<key>)": [
        ("chart:rag_mix", "RAG distribution"), ("chart:budget", "Budget vs actual vs forecast"),
        ("chart:velocity", "Committed vs completed points"), ("chart:burndown", "Current sprint burndown"),
        ("chart:milestones", "Slip days per milestone"), ("chart:risk_severity", "Open risks by severity"),
    ],
    "Images (shape text or name image:<key>)": [("image:org_logo", "Organisation logo"), ("image:pmo_logo", "")],
}


def _bullets(text: str) -> list[str]:
    return [ln.strip(" -•*\t") for ln in (text or "").splitlines() if ln.strip(" -•*\t")]


def _pmo_block(db: Session, pmo: PMO) -> dict:
    lead = next((m.user.full_name for m in pmo.memberships if m.role == "PMO_LEAD"), "")
    return {"id": pmo.id, "name": pmo.name, "code": pmo.code, "type": pmo.pmo_type, "account": pmo.account_name,
            "business_unit": pmo.business_unit, "lead": lead, "methodology": pmo.methodology,
            "cadence": pmo.reporting_cadence, "parent": pmo.parent.name if pmo.parent else "",
            "description": pmo.description}


def _charts(projects: list[Project], raid: list, delivery: dict, milestones: list[dict]) -> dict:
    summ = M.portfolio_summary(projects)
    sev = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for r in raid:
        if r["kind"] == "RISK":
            sev[r["severity"]] = sev.get(r["severity"], 0) + 1
    charts = {
        "rag_mix": {"categories": ["Green", "Amber", "Red"],
                    "series": {"Projects": [summ["rag"]["G"], summ["rag"]["A"], summ["rag"]["R"]]}},
        "budget": {"categories": [p.code for p in projects][:12],
                   "series": {"Budget": [M.budget_total(p) / 1000 for p in projects][:12],
                              "Actual": [(p.actual_spend or 0) / 1000 for p in projects][:12],
                              "Forecast": [(p.forecast_spend or 0) / 1000 for p in projects][:12]}},
        "risk_severity": {"categories": list(sev), "series": {"Open risks": list(sev.values())}},
        "milestones": {"categories": [m["name"][:24] for m in milestones][:10],
                       "series": {"Slip (days)": [m["slip_days"] for m in milestones][:10]}},
    }
    if delivery.get("velocity"):
        charts["velocity"] = {"categories": [v["sprint"] for v in delivery["velocity"]],
                              "series": {"Committed": [v["committed"] for v in delivery["velocity"]],
                                         "Completed": [v["completed"] for v in delivery["velocity"]]}}
    cur = delivery.get("current_sprint")
    if cur and cur.get("burndown"):
        n = len(cur["burndown"])
        charts["burndown"] = {"categories": [f"D{i + 1}" for i in range(n)],
                              "series": {"Remaining": cur["burndown"],
                                         "Ideal": [round(cur["committed"] * (1 - i / max(1, n - 1)), 1) for i in range(n)]}}
    return charts


def exec_summary(project_rows: list[dict], risks: list[dict], summ: dict) -> str:
    if len(project_rows) == 1:
        p = project_rows[0]
        top = risks[0]["title"] if risks else "no critical risks"
        return (f"{p['name']} is {RAG_WORD.get(p['rag'], p['rag'])} at {p['percent_complete']:.0f}% complete in "
                f"{p['phase']}. Spend is {p['burn_rate']:.0f}% of budget. Top risk: {top}.")
    return (f"{summ['project_count']} active projects: {summ['rag']['G']} green, {summ['rag']['A']} amber, "
            f"{summ['rag']['R']} red (health index {summ['health_index']}). Portfolio burn is "
            f"{summ['burn_rate']}% of budget with {len([r for r in risks if r['severity'] in ('HIGH', 'CRITICAL')])} "
            f"high or critical open risks.")


def build_context(db: Session, *, pmo: Optional[PMO] = None, project: Optional[Project] = None,
                  prepared_by: str = "", extra: Optional[dict] = None, allowed_pmo_ids: Optional[set[int]] = None) -> dict:
    """Context for a single project (project=...) or a whole PMO subtree (pmo=...)."""
    if project is not None:
        pmo = project.pmo
        projects = [project]
    elif pmo is not None:
        projects = M.subtree_projects(db, pmo.id, allowed_pmo_ids)
    else:
        raise ValueError("pmo or project required")

    pids = [p.id for p in projects]
    rows = [M.project_row(p) for p in projects]
    raid_all = [M.raid_row(r) for r in M.raid_for(db, pids, kinds=("RISK", "ISSUE", "ACTION", "DECISION",
                                                                     "DEPENDENCY", "ASSUMPTION"))]
    delivery = M.delivery_metrics(db, pids)
    milestones = [dict(M.milestone_row(m), project=p.name) for p in projects for m in
                  sorted(p.milestones, key=lambda m: m.forecast_date or m.baseline_date or dt.date.max)]
    summ = M.portfolio_summary(projects)

    latest = None
    if project is not None and project.status_updates:
        latest = max(project.status_updates, key=lambda s: s.period_end)
    status = {
        "overall_rag": latest.overall_rag if latest else (rows[0]["rag"] if rows else "G"),
        "accomplishments": _bullets(latest.accomplishments) if latest else [],
        "next_steps": _bullets(latest.next_steps) if latest else [],
        "escalations": _bullets(latest.escalations) if latest else [],
    }
    changes = list(db.scalars(select(ChangeRequest).where(ChangeRequest.project_id.in_(pids)))) if pids else []
    procurement = list(db.scalars(select(ProcurementItem).where(ProcurementItem.project_id.in_(pids)))) if pids else []
    from ..models import Defect, Sprint  # local import avoids cycle at module import
    defects = list(db.scalars(select(Defect).where(Defect.project_id.in_(pids)))) if pids else []
    sprints = list(db.scalars(select(Sprint).where(Sprint.project_id.in_(pids)).order_by(Sprint.start_date))) if pids else []
    rrfs = list(db.scalars(select(RRF).where(RRF.project_id.in_(pids)))) if pids else []
    team = [r for r in M.resource_load(db) if any(a["project_id"] in pids for a in r["assignments"])]
    meetings = list(db.scalars(select(Meeting).where(Meeting.pmo_id.in_(descendants(db, pmo.id)))
                               .order_by(Meeting.start.desc()).limit(10)))

    t = dt.date.today()
    ctx = {
        "today": t.isoformat(),
        "report_period": f"Week ending {(t + dt.timedelta(days=(4 - t.weekday()) % 7)).strftime('%d %b %Y')}",
        "org": {"name": "Enterprise PMO"},
        "prepared_by": prepared_by,
        "pmo": _pmo_block(db, pmo),
        "project": rows[0] if project is not None else {},
        "projects": rows,
        "kpi": summ,
        "delivery": delivery,
        "status": status,
        "milestones": milestones,
        "raid": raid_all,
        "risks": [r for r in raid_all if r["kind"] == "RISK"],
        "issues": [r for r in raid_all if r["kind"] == "ISSUE"],
        "actions": [r for r in raid_all if r["kind"] == "ACTION"],
        "decisions": [r for r in raid_all if r["kind"] == "DECISION"],
        "dependencies": [r for r in raid_all if r["kind"] == "DEPENDENCY"],
        "changes": [{"key": c.key, "title": c.title, "change_type": c.change_type, "risk_level": c.risk_level,
                     "cab_status": c.cab_status, "rollback_plan": c.rollback_plan, "business_impact": c.business_impact,
                     "window_start": c.window_start.strftime("%d %b %Y %H:%M") if c.window_start else "",
                     "window_end": c.window_end.strftime("%d %b %Y %H:%M") if c.window_end else ""} for c in changes],
        "procurement": [{"po_number": x.po_number, "vendor": x.vendor, "item": x.item, "amount": x.amount,
                         "status": x.status, "expected_date": x.expected_date.isoformat() if x.expected_date else "",
                         "sla_breached": x.sla_breached} for x in procurement],
        "defects": [{"key": d.key, "title": d.title, "priority": d.priority, "status": d.status,
                     "assignee": d.assignee} for d in defects if d.status not in ("CLOSED",)],
        "sprints": [{"name": s.name, "committed": s.committed_points, "completed": s.completed_points,
                     "say_do": round(100 * s.completed_points / s.committed_points) if s.committed_points else 0}
                    for s in sprints],
        "team": [{"name": r["name"], "role": r["role"], "allocated": r["allocated"],
                  "rolloff_date": r["rolloff_date"] or ""} for r in team],
        "rrfs": [{"code": r.code, "role_title": r.role_title, "status": r.status, "percent": r.percent,
                  "start_date": r.start_date.isoformat(), "end_date": r.end_date.isoformat(),
                  "skills": ", ".join(r.skills or [])} for r in rrfs],
        "meetings": [{"title": m.title, "type": m.meeting_type, "start": m.start.strftime("%d %b %Y %H:%M"),
                      "summary": (m.minutes or {}).get("summary", "")} for m in meetings],
        "images": {},
    }
    ctx["exec_summary"] = exec_summary(rows, ctx["risks"], summ)
    ctx["charts"] = _charts(projects, raid_all, delivery, milestones)
    if extra:
        _deep_merge(ctx, extra)
    return ctx


def _deep_merge(base: dict, extra: dict) -> None:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
