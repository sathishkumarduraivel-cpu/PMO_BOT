"""Auth, PMO hierarchy, projects (new-project wizard), members, transfers, catalogue."""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import compliance as C
from .. import metrics as M
from ..auth import audit, create_token, get_access, get_current_user, verify_password
from ..compliance_catalog import PROJECT_TYPES, project_type
from ..db import get_db
from ..models import (PMO, ComplianceFramework, Milestone, PMOMembership, Project, ProjectTransfer, RaidItem, RoleDef,
                      StatusUpdate, User)
from ..rbac import AccessContext, descendants, require

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------ auth
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == body.email.lower().strip())).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    audit(db, user, "login")
    db.commit()
    return {"token": create_token(user), "user": user_out(user)}


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "global_role": u.global_role,
            "preferred_language": u.preferred_language}


@router.get("/me")
def me(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    u = access.user
    return {**user_out(u), "permissions": access.all_permissions(),
            "memberships": [{"pmo_id": m.pmo_id, "pmo": m.pmo.name, "role": m.role} for m in u.memberships]}


class PrefIn(BaseModel):
    preferred_language: str


@router.patch("/me")
def update_me(body: PrefIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.preferred_language = body.preferred_language
    db.commit()
    return user_out(user)


# ------------------------------------------------------------------ catalogue
@router.get("/catalog/project-types")
def project_types(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    by_code = {f.code: f for f in db.scalars(select(ComplianceFramework))}
    out = []
    for t in PROJECT_TYPES:
        out.append({**t, "required_frameworks": [_fw_brief(by_code[c]) for c in t["required"] if c in by_code],
                    "recommended_frameworks": [_fw_brief(by_code[c]) for c in t["recommended"] if c in by_code]})
    return out


def _fw_brief(f: ComplianceFramework) -> dict:
    return {"id": f.id, "code": f.code, "name": f.name, "category": f.category, "controls": len(f.controls),
            "is_builtin": f.is_builtin}


@router.get("/catalog/roles")
def roles(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"name": r.name, "label": r.label, "scope": r.scope, "description": r.description}
            for r in db.scalars(select(RoleDef).order_by(RoleDef.scope, RoleDef.id))]


# ------------------------------------------------------------------ PMOs
def pmo_out(db: Session, p: PMO, access: AccessContext, with_stats: bool = True) -> dict:
    d = {"id": p.id, "name": p.name, "code": p.code, "pmo_type": p.pmo_type, "parent_id": p.parent_id,
         "business_unit": p.business_unit, "account_name": p.account_name, "description": p.description,
         "methodology": p.methodology, "reporting_cadence": p.reporting_cadence, "status": p.status,
         "brand_color": p.brand_color,
         "lead": next((m.user.full_name for m in p.memberships if m.role == "PMO_LEAD"), ""),
         "my_permissions": sorted(access.perms_at(p.id))}
    if with_stats:
        allowed = access.accessible_pmo_ids("project.view")
        projects = M.subtree_projects(db, p.id, allowed)
        s = M.portfolio_summary(projects)
        d["stats"] = {"projects": s["project_count"], "rag": s["rag"], "health_index": s["health_index"]}
    return d


@router.get("/pmos")
def list_pmos(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    ids = access.accessible_pmo_ids()
    pmos = list(db.scalars(select(PMO).where(PMO.id.in_(ids)).order_by(PMO.id)))
    return [pmo_out(db, p, access) for p in pmos]


@router.get("/pmos/tree")
def pmo_tree(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    ids = access.accessible_pmo_ids()
    pmos = {p.id: pmo_out(db, p, access) for p in db.scalars(select(PMO).where(PMO.id.in_(ids)))}
    for p in pmos.values():
        p["children"] = []
    roots = []
    for p in sorted(pmos.values(), key=lambda x: x["id"]):
        if p["parent_id"] in pmos:
            pmos[p["parent_id"]]["children"].append(p)
        else:
            roots.append(p)
    return roots


class PMOIn(BaseModel):
    name: str
    pmo_type: str = Field(pattern="^(INFRA|DEV|ACCOUNT|PROJECT|TEAM)$")
    parent_id: int
    business_unit: str = ""
    account_name: str = ""
    description: str = ""
    methodology: str = "Hybrid"
    reporting_cadence: str = "Weekly"
    brand_color: str = "#1F3B57"
    lead_user_id: Optional[int] = None
    copy_templates_from_parent: bool = False


def _code(name: str, db: Session) -> str:
    base = re.sub(r"[^A-Z0-9]", "", "".join(w[0] for w in name.upper().split()))[:6] or "PMO"
    code, n = base, 1
    while db.scalars(select(PMO).where(PMO.code == code)).first():
        n += 1
        code = f"{base}{n}"
    return code


def create_pmo_record(db: Session, access: AccessContext, body: PMOIn) -> PMO:
    require(access, "pmo.create", body.parent_id)
    p = PMO(name=body.name, code=_code(body.name, db), pmo_type=body.pmo_type, parent_id=body.parent_id,
            business_unit=body.business_unit, account_name=body.account_name, description=body.description,
            methodology=body.methodology, reporting_cadence=body.reporting_cadence, brand_color=body.brand_color)
    db.add(p)
    db.flush()
    lead = body.lead_user_id or access.user.id
    db.add(PMOMembership(user_id=lead, pmo_id=p.id, role="PMO_LEAD"))
    audit(db, access.user, "pmo.create", "pmo", p.id, name=p.name, parent=body.parent_id)
    return p


@router.post("/pmos")
def create_pmo(body: PMOIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = create_pmo_record(db, access, body)
    db.commit()
    return pmo_out(db, p, access)


@router.get("/pmos/{pmo_id}")
def get_pmo(pmo_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "pmo.view", pmo_id)
    p = db.get(PMO, pmo_id) or _404("PMO")
    d = pmo_out(db, p, access)
    d["path"] = []
    cur = p.parent
    while cur:
        d["path"].insert(0, {"id": cur.id, "name": cur.name})
        cur = cur.parent
    d["children"] = [pmo_out(db, c, access, with_stats=True) for c in p.children if access.can("pmo.view", c.id)]
    d["members"] = [{"user_id": m.user_id, "name": m.user.full_name, "email": m.user.email, "role": m.role}
                    for m in p.memberships]
    return d


class PMOUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    methodology: Optional[str] = None
    reporting_cadence: Optional[str] = None
    brand_color: Optional[str] = None
    business_unit: Optional[str] = None
    account_name: Optional[str] = None
    status: Optional[str] = None


@router.patch("/pmos/{pmo_id}")
def update_pmo(pmo_id: int, body: PMOUpdate, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(PMO, pmo_id) or _404("PMO")
    data = body.model_dump(exclude_none=True)
    require(access, "pmo.archive" if data.get("status") == "ARCHIVED" else "pmo.update", pmo_id)
    for k, v in data.items():
        setattr(p, k, v)
    audit(db, access.user, "pmo.update", "pmo", p.id, **data)
    db.commit()
    return pmo_out(db, p, access)


class MemberIn(BaseModel):
    user_id: int
    role: str


@router.post("/pmos/{pmo_id}/members")
def add_member(pmo_id: int, body: MemberIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "member.manage", pmo_id)
    role = db.scalars(select(RoleDef).where(RoleDef.name == body.role, RoleDef.scope == "PMO")).first()
    if not role:
        raise HTTPException(400, "Unknown PMO role")
    if body.role == "PMO_LEAD" and not access.can("pmo.create", pmo_id):
        raise HTTPException(403, "Only parent PMO leads can appoint a PMO lead")
    m = db.scalars(select(PMOMembership).where(PMOMembership.pmo_id == pmo_id, PMOMembership.user_id == body.user_id)).first()
    if m:
        m.role = body.role
    else:
        db.add(PMOMembership(user_id=body.user_id, pmo_id=pmo_id, role=body.role))
    audit(db, access.user, "member.set", "pmo", pmo_id, user_id=body.user_id, role=body.role)
    db.commit()
    return {"ok": True}


@router.delete("/pmos/{pmo_id}/members/{user_id}")
def remove_member(pmo_id: int, user_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "member.manage", pmo_id)
    m = db.scalars(select(PMOMembership).where(PMOMembership.pmo_id == pmo_id, PMOMembership.user_id == user_id)).first()
    if m:
        db.delete(m)
        audit(db, access.user, "member.remove", "pmo", pmo_id, user_id=user_id)
        db.commit()
    return {"ok": True}


@router.get("/users/directory")
def directory(q: str = "", access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    stmt = select(User).where(User.is_active.is_(True))
    users = [u for u in db.scalars(stmt) if q.lower() in (u.full_name + u.email).lower()]
    return [user_out(u) for u in users[:50]]


# ------------------------------------------------------------------ projects
def project_out(db: Session, p: Project, access: AccessContext) -> dict:
    row = M.project_row(p)
    row["category"] = p.category
    row["category_name"] = project_type(p.category)["name"]
    if not access.can("finance.view", p.pmo_id):
        for k in ("budget", "budget_capex", "budget_opex", "actual_spend", "forecast_spend", "expected_benefit",
                  "realized_benefit", "burn_rate"):
            row[k] = None
    row["permissions"] = sorted(access.perms_at(p.pmo_id))
    return row


@router.get("/projects")
def list_projects(pmo_id: Optional[int] = None, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    allowed = access.accessible_pmo_ids("project.view")
    ids = [i for i in descendants(db, pmo_id) if i in allowed] if pmo_id else list(allowed)
    return [project_out(db, p, access) for p in M.projects_in(db, ids, include_closed=True)]


class NewProjectIn(BaseModel):
    """New-project wizard payload."""
    name: str
    category: str = "GENERAL"           # step 1: project type
    pmo_id: Optional[int] = None        # step 2a: existing PMO ...
    new_pmo: Optional[PMOIn] = None     # step 2b: ... or create a dedicated project / account PMO
    framework_ids: list[int] = []       # step 3: compliance (defaults pre-ticked in the UI)
    project_type: Optional[str] = None  # INFRA / DEV / BUSINESS (derived from category if empty)
    business_unit: str = ""
    sponsor: str = ""
    manager_id: Optional[int] = None
    start_date: Optional[dt.date] = None
    end_date: Optional[dt.date] = None
    budget_capex: float = 0
    budget_opex: float = 0
    expected_benefit: float = 0
    strategic_score: int = 3
    priority: str = "P2"
    summary: str = ""
    jira_key: str = ""


@router.post("/projects")
def create_project(body: NewProjectIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = project_type(body.category)
    if body.new_pmo:
        body.new_pmo.methodology = body.new_pmo.methodology or t["methodology"]
        pmo = create_pmo_record(db, access, body.new_pmo)
    elif body.pmo_id:
        pmo = db.get(PMO, body.pmo_id) or _404("PMO")
    else:
        raise HTTPException(400, "Choose an existing PMO or create a new one")
    require(access, "project.create", pmo.id)
    n = db.query(Project).count() + 1
    code = re.sub(r"[^A-Z]", "", body.name.upper())[:3] + f"-{n:03d}"
    p = Project(pmo_id=pmo.id, code=code, name=body.name, category=t["code"], project_type=body.project_type or t["delivery"],
                business_unit=body.business_unit or pmo.business_unit, sponsor=body.sponsor,
                manager_id=body.manager_id or access.user.id, phase="Initiation", status="ACTIVE",
                start_date=body.start_date, end_date=body.end_date, budget_capex=body.budget_capex,
                budget_opex=body.budget_opex, forecast_spend=body.budget_capex + body.budget_opex,
                expected_benefit=body.expected_benefit, strategic_score=body.strategic_score, priority=body.priority,
                summary=body.summary, external_refs={"jira": body.jira_key} if body.jira_key else {})
    db.add(p)
    db.flush()
    fids = body.framework_ids or C.default_framework_ids(db, t["code"])["required"]
    added = C.apply_frameworks(db, p, fids)
    # standard initiation milestones + governance actions from the project type
    for i, (name, frac) in enumerate([("Project charter approved", 0.03), ("Requirements / design baseline", 0.2),
                                      ("Build complete", 0.65), ("UAT sign-off", 0.85), ("Go-live", 0.95)]):
        if p.start_date and p.end_date:
            d = p.start_date + dt.timedelta(days=int((p.end_date - p.start_date).days * frac))
            db.add(Milestone(project_id=p.id, name=name, baseline_date=d, forecast_date=d, owner=access.user.full_name))
    for c in t["ceremonies"]:
        db.add(RaidItem(project_id=p.id, kind="ACTION", title=f"Set up recurring: {c}", owner=access.user.full_name,
                        severity="LOW", due_date=(p.start_date or dt.date.today()) + dt.timedelta(days=7)))
    audit(db, access.user, "project.create", "project", p.id, name=p.name, pmo=pmo.id, frameworks=fids)
    db.commit()
    out = project_out(db, p, access)
    out["controls_created"] = added
    return out


@router.get("/projects/{project_id}")
def get_project(project_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.view", p.pmo_id)
    out = project_out(db, p, access)
    out["milestones"] = [M.milestone_row(m) for m in sorted(p.milestones, key=lambda m: m.baseline_date or dt.date.max)]
    out["raid"] = [M.raid_row(r) for r in sorted(p.raid_items, key=lambda r: -(r.probability * r.impact))]
    out["delivery"] = M.delivery_metrics(db, [p.id])
    out["changes"] = [{"id": c.id, "key": c.key, "title": c.title, "type": c.change_type, "risk": c.risk_level,
                       "cab_status": c.cab_status, "window_start": c.window_start.isoformat() if c.window_start else None}
                      for c in p.changes]
    out["procurement"] = [{"po": x.po_number, "vendor": x.vendor, "item": x.item, "amount": x.amount, "status": x.status,
                           "expected_date": x.expected_date.isoformat() if x.expected_date else None,
                           "sla_breached": x.sla_breached} for x in p.procurements]
    out["defects"] = [{"key": d.key, "title": d.title, "priority": d.priority, "status": d.status, "assignee": d.assignee}
                      for d in p.defects if d.status not in ("CLOSED",)]
    latest = max(p.status_updates, key=lambda s: s.period_end) if p.status_updates else None
    out["latest_status"] = {"period_end": latest.period_end.isoformat(), "overall_rag": latest.overall_rag,
                            "accomplishments": latest.accomplishments, "next_steps": latest.next_steps,
                            "escalations": latest.escalations} if latest else None
    out["team"] = [r for r in M.resource_load(db) if any(a["project_id"] == p.id for a in r["assignments"])]
    out["pmo_path"] = []
    cur = p.pmo
    while cur:
        out["pmo_path"].insert(0, {"id": cur.id, "name": cur.name})
        cur = cur.parent
    return out


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    phase: Optional[str] = None
    status: Optional[str] = None
    rag_schedule: Optional[str] = None
    rag_budget: Optional[str] = None
    rag_scope: Optional[str] = None
    rag_resource: Optional[str] = None
    rag_override: Optional[str] = None
    percent_complete: Optional[float] = None
    actual_spend: Optional[float] = None
    forecast_spend: Optional[float] = None
    realized_benefit: Optional[float] = None
    end_date: Optional[dt.date] = None
    summary: Optional[str] = None


@router.patch("/projects/{project_id}")
def update_project(project_id: int, body: ProjectUpdate, access: AccessContext = Depends(get_access),
                   db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.update", p.pmo_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(p, k, v)
    audit(db, access.user, "project.update", "project", p.id, **{k: str(v) for k, v in data.items()})
    db.commit()
    return project_out(db, p, access)


class StatusIn(BaseModel):
    overall_rag: str
    accomplishments: str = ""
    next_steps: str = ""
    escalations: str = ""


@router.post("/projects/{project_id}/status")
def add_status(project_id: int, body: StatusIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.update", p.pmo_id)
    db.add(StatusUpdate(project_id=p.id, period_end=dt.date.today(), author=access.user.full_name, **body.model_dump()))
    db.commit()
    return {"ok": True}


class RaidIn(BaseModel):
    kind: str
    title: str
    description: str = ""
    probability: int = 3
    impact: int = 3
    owner: str = ""
    mitigation: str = ""
    due_date: Optional[dt.date] = None
    status: str = "OPEN"


def _severity(prob: int, impact: int) -> str:
    s = prob * impact
    return "CRITICAL" if s >= 20 else "HIGH" if s >= 12 else "MEDIUM" if s >= 6 else "LOW"


@router.post("/projects/{project_id}/raid")
def add_raid(project_id: int, body: RaidIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.update", p.pmo_id)
    r = RaidItem(project_id=p.id, severity=_severity(body.probability, body.impact), **body.model_dump())
    db.add(r)
    db.commit()
    return M.raid_row(r)


@router.patch("/raid/{item_id}")
def update_raid(item_id: int, body: dict, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    r = db.get(RaidItem, item_id) or _404("RAID item")
    require(access, "project.update", r.project.pmo_id)
    for k in ("status", "owner", "mitigation", "escalated", "title", "probability", "impact"):
        if k in body:
            setattr(r, k, body[k])
    r.severity = _severity(r.probability, r.impact)
    db.commit()
    return M.raid_row(r)


class TransferIn(BaseModel):
    to_pmo_id: Optional[int] = None
    new_pmo: Optional[PMOIn] = None
    reason: str = ""
    move_team_home: bool = False


@router.post("/projects/{project_id}/transfer")
def transfer_project(project_id: int, body: TransferIn, access: AccessContext = Depends(get_access),
                     db: Session = Depends(get_db)):
    """Move a running project to another business unit / account: optionally spin up a dedicated PMO for it."""
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.transfer", p.pmo_id)
    target = create_pmo_record(db, access, body.new_pmo) if body.new_pmo else (db.get(PMO, body.to_pmo_id) or _404("PMO"))
    require(access, "project.create", target.id)
    old = p.pmo_id
    p.pmo_id = target.id
    if target.business_unit:
        p.business_unit = target.business_unit
    db.add(ProjectTransfer(project_id=p.id, from_pmo_id=old, to_pmo_id=target.id, reason=body.reason,
                           transferred_by=access.user.id))
    audit(db, access.user, "project.transfer", "project", p.id, frm=old, to=target.id, reason=body.reason)
    db.commit()
    return {"ok": True, "project_id": p.id, "pmo_id": target.id, "pmo": target.name}


@router.get("/projects/{project_id}/transfers")
def transfers(project_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404("Project")
    require(access, "project.view", p.pmo_id)
    rows = db.scalars(select(ProjectTransfer).where(ProjectTransfer.project_id == p.id).order_by(ProjectTransfer.at.desc()))
    return [{"from": db.get(PMO, t.from_pmo_id).name, "to": db.get(PMO, t.to_pmo_id).name, "reason": t.reason,
             "at": t.at.isoformat()} for t in rows]


def _404(what: str):
    raise HTTPException(404, f"{what} not found")
