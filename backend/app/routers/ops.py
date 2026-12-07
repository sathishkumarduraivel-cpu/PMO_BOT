"""Dashboards, resources & RRFs, meetings, bot, Teams webhook, admin / RBAC."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import compliance as C
from .. import metrics as M
from ..agents import llm, orchestrator
from ..agents.subagents import allocate, extract_minutes, match_resources, process_rrf
from ..auth import audit, get_access, hash_password
from ..config import settings
from ..db import get_db
from ..integrations.adapters import OUTBOX, graph
from ..models import (PMO, RRF, Allocation, AuditLog, ChatMessage, Meeting, PendingAction, Project, RaidItem, Resource,
                      RoleDef, User)
from ..rbac import PERMISSIONS, AccessContext, build_access, descendants, require
from ..templating.convert import soffice_available

router = APIRouter(prefix="/api")


# ===================================================================== dashboards
def _dashboard(db: Session, access: AccessContext, pmo: PMO) -> dict:
    allowed = access.accessible_pmo_ids("project.view")
    projects = M.subtree_projects(db, pmo.id, allowed)
    pids = [p.id for p in projects]
    fin = access.can("finance.view", pmo.id)
    summ = M.portfolio_summary(projects)
    if not fin:
        summ = {k: v for k, v in summ.items() if k in ("project_count", "rag", "health_index", "avg_completion")}
    rows = [M.project_row(p) | {"category": p.category} for p in projects]
    if not fin:
        for r in rows:
            for k in ("budget", "actual_spend", "forecast_spend", "burn_rate", "budget_capex", "budget_opex",
                      "expected_benefit", "realized_benefit"):
                r[k] = None
    risks = [M.raid_row(r) for r in M.raid_for(db, pids)][:12]
    # sub-PMO roll-up
    children = []
    for c in pmo.children:
        if c.id not in access.accessible_pmo_ids():
            continue
        cp = M.subtree_projects(db, c.id, allowed)
        cs = M.portfolio_summary(cp)
        children.append({"id": c.id, "name": c.name, "pmo_type": c.pmo_type, "projects": cs["project_count"],
                         "rag": cs["rag"], "health_index": cs["health_index"],
                         "budget": cs["budget"] if fin else None, "burn_rate": cs["burn_rate"] if fin else None,
                         "account": c.account_name})
    by_bu = defaultdict(lambda: {"projects": 0, "budget": 0.0, "R": 0})
    for p in projects:
        b = by_bu[p.business_unit or "Unassigned"]
        b["projects"] += 1
        b["budget"] += M.budget_total(p) if fin else 0
        b["R"] += M.computed_rag(p) == "R"
    by_cat = Counter(p.category for p in projects)
    upcoming = sorted([dict(M.milestone_row(m), project=p.name, project_id=p.id) for p in projects for m in p.milestones
                       if m.status != "DONE" and m.forecast_date and m.forecast_date <= dt.date.today() + dt.timedelta(days=45)],
                      key=lambda m: m["forecast_date"])[:10]
    meetings = list(db.scalars(select(Meeting).where(Meeting.pmo_id.in_(descendants(db, pmo.id)),
                                                      Meeting.start >= dt.datetime.now() - dt.timedelta(days=1))
                               .order_by(Meeting.start).limit(8)))
    return {
        "pmo": {"id": pmo.id, "name": pmo.name, "pmo_type": pmo.pmo_type, "account_name": pmo.account_name},
        "summary": summ, "projects": rows, "top_risks": risks, "children": children,
        "by_business_unit": [{"business_unit": k, **v} for k, v in by_bu.items()],
        "by_category": [{"category": k, "count": v} for k, v in by_cat.items()],
        "delivery": M.delivery_metrics(db, pids),
        "compliance": C.portfolio_compliance(db, projects),
        "upcoming_milestones": upcoming,
        "meetings": [{"id": m.id, "title": m.title, "type": m.meeting_type, "start": m.start.isoformat(),
                      "join_url": m.join_url} for m in meetings],
        "changes": [{"key": c.key, "title": c.title, "project": c.project.name, "cab_status": c.cab_status,
                     "risk": c.risk_level, "window_start": c.window_start.isoformat() if c.window_start else None}
                    for p in projects for c in p.changes if c.cab_status in ("SUBMITTED", "APPROVED")][:10],
        "finance_visible": fin,
    }


@router.get("/dashboards/epmo")
def epmo_dashboard(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    ids = access.accessible_pmo_ids()
    root = db.scalars(select(PMO).where(PMO.parent_id.is_(None))).first()
    if root and root.id in ids:
        return _dashboard(db, access, root)
    # not entitled to the root: show the highest PMOs the user can see
    tops = [p for p in db.scalars(select(PMO).where(PMO.id.in_(ids))) if p.parent_id not in ids]
    if not tops:
        raise HTTPException(403, "No PMO access")
    return _dashboard(db, access, tops[0])


@router.get("/dashboards/pmo/{pmo_id}")
def pmo_dashboard(pmo_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "pmo.view", pmo_id)
    return _dashboard(db, access, db.get(PMO, pmo_id))


@router.get("/dashboards/team/{pmo_id}")
def team_dashboard(pmo_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "pmo.view", pmo_id)
    return M.team_view(db, db.get(PMO, pmo_id))


@router.get("/dashboards/accounts")
def account_dashboard(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    """One card per account / business unit PMO."""
    allowed = access.accessible_pmo_ids("project.view")
    out = []
    for p in db.scalars(select(PMO).where(PMO.pmo_type == "ACCOUNT", PMO.id.in_(access.accessible_pmo_ids()))):
        projects = M.subtree_projects(db, p.id, allowed)
        s = M.portfolio_summary(projects)
        comp = C.portfolio_compliance(db, projects)
        out.append({"id": p.id, "name": p.name, "account": p.account_name, "business_unit": p.business_unit,
                    "projects": s["project_count"], "rag": s["rag"], "health_index": s["health_index"],
                    "budget": s["budget"] if access.can("finance.view", p.id) else None,
                    "compliance": comp["avg_score"],
                    "headcount": len(M.team_view(db, p)["members"])})
    return out


# ===================================================================== resources & RRF
@router.get("/resources")
def resources(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    if not access.can("resource.view") and not any(access.can("resource.view", i) for i in access.accessible_pmo_ids()):
        raise HTTPException(403, "Missing resource.view")
    rows = M.resource_load(db)
    if not access.can("finance.view"):
        for r in rows:
            r["cost_rate"] = None
    return rows


@router.get("/resources/heatmap")
def heatmap(months: int = 6, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    return M.capacity_heatmap(db, months)


class MatchIn(BaseModel):
    skills: list[str] = []
    role_title: str = ""
    percent: int = 100
    start_date: Optional[dt.date] = None
    end_date: Optional[dt.date] = None
    grade: str = ""


@router.post("/resources/match")
def match(body: MatchIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    return match_resources(db, skills=body.skills, role_title=body.role_title, percent=body.percent,
                           start=body.start_date, end=body.end_date, grade=body.grade, limit=10)


def rrf_out(r: RRF) -> dict:
    return {"id": r.id, "code": r.code, "project_id": r.project_id, "project": r.project.name, "role_title": r.role_title,
            "skills": r.skills, "grade": r.grade, "count": r.count, "percent": r.percent,
            "start_date": r.start_date.isoformat(), "end_date": r.end_date.isoformat(), "billable": r.billable,
            "priority": r.priority, "justification": r.justification, "status": r.status,
            "proposed_resource": r.proposed_resource.name if r.proposed_resource else None,
            "proposed_resource_id": r.proposed_resource_id, "decision_notes": r.decision_notes,
            "created_at": r.created_at.isoformat()}


@router.get("/rrfs")
def list_rrfs(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    allowed = access.accessible_pmo_ids("project.view")
    return [rrf_out(r) for r in db.scalars(select(RRF).order_by(RRF.created_at.desc())) if r.project.pmo_id in allowed
            or access.can("resource.view")]


class RRFIn(BaseModel):
    project_id: int
    role_title: str
    skills: list[str] = []
    grade: str = ""
    count: int = 1
    percent: int = 100
    start_date: dt.date
    end_date: dt.date
    billable: bool = True
    priority: str = "P2"
    justification: str = ""


@router.post("/rrfs")
def create_rrf(body: RRFIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, body.project_id)
    require(access, "rrf.create", p.pmo_id)
    n = db.query(RRF).count() + 1
    r = RRF(code=f"RRF-{dt.date.today():%y}{n:04d}", requested_by=access.user.id, **body.model_dump())
    db.add(r)
    db.flush()
    result = process_rrf(db, r)
    audit(db, access.user, "rrf.create", "rrf", r.id, code=r.code)
    db.commit()
    return {**rrf_out(r), "candidates": result["candidates"]}


@router.post("/rrfs/{rid}/match")
def rematch(rid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    r = db.get(RRF, rid)
    require(access, "resource.view", r.project.pmo_id)
    res = process_rrf(db, r)
    db.commit()
    return {**rrf_out(r), "candidates": res["candidates"]}


class DecisionIn(BaseModel):
    decision: str  # APPROVE / REJECT / HIRE
    resource_id: Optional[int] = None
    notes: str = ""


@router.post("/rrfs/{rid}/decision")
def decide(rid: int, body: DecisionIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    r = db.get(RRF, rid)
    require(access, "rrf.approve", r.project.pmo_id)
    if body.decision == "APPROVE":
        rid_ = body.resource_id or r.proposed_resource_id
        if not rid_:
            raise HTTPException(400, "No resource selected")
        allocate(db, r, rid_)
        res = db.get(Resource, rid_)
        if res.email:
            graph().send_mail([res.email], f"Onboarding: {r.project.name}",
                              f"<p>You are allocated {r.percent}% to {r.project.name} from {r.start_date} to {r.end_date}.</p>")
    elif body.decision == "HIRE":
        r.status = "HIRING"
    else:
        r.status = "REJECTED"
    r.decision_notes = (r.decision_notes + "\n" + body.notes).strip()
    audit(db, access.user, "rrf.decision", "rrf", r.id, decision=body.decision)
    db.commit()
    return rrf_out(r)


@router.post("/allocations/{aid}/release")
def release(aid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    a = db.get(Allocation, aid)
    require(access, "resource.manage", a.project.pmo_id)
    a.status = "RELEASED"
    a.end_date = min(a.end_date, dt.date.today())
    db.commit()
    return {"ok": True}


# ===================================================================== meetings
def meeting_out(m: Meeting) -> dict:
    return {"id": m.id, "title": m.title, "meeting_type": m.meeting_type, "start": m.start.isoformat(),
            "end": m.end.isoformat(), "attendees": m.attendees, "join_url": m.join_url, "status": m.status,
            "minutes": m.minutes, "project_id": m.project_id, "pmo_id": m.pmo_id}


@router.get("/meetings")
def meetings(pmo_id: Optional[int] = None, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    allowed = access.accessible_pmo_ids("meeting.view")
    q = select(Meeting).order_by(Meeting.start.desc()).limit(100)
    return [meeting_out(m) for m in db.scalars(q) if (m.pmo_id in allowed) and (pmo_id is None or m.pmo_id == pmo_id)]


class MeetingIn(BaseModel):
    title: str
    meeting_type: str = "STATUS"
    pmo_id: int
    project_id: Optional[int] = None
    start: dt.datetime
    duration_minutes: int = 30
    attendees: list[str] = []


@router.post("/meetings")
def create_meeting(body: MeetingIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "meeting.schedule", body.pmo_id)
    end = body.start + dt.timedelta(minutes=body.duration_minutes)
    ev = graph().create_meeting(body.title, body.start, end, body.attendees or [access.user.email])
    m = Meeting(pmo_id=body.pmo_id, project_id=body.project_id, meeting_type=body.meeting_type, title=body.title,
                start=body.start, end=end, attendees=body.attendees, join_url=ev["join_url"], external_id=ev["id"],
                created_by=access.user.id)
    db.add(m)
    db.commit()
    return meeting_out(m)


class TranscriptIn(BaseModel):
    transcript: str
    create_actions: bool = True
    email_minutes: bool = False


@router.post("/meetings/{mid}/minutes")
def minutes(mid: int, body: TranscriptIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    """Meeting agent: transcript (pasted, or pulled from Graph) -> MoM, decisions, actions -> RAID log."""
    m = db.get(Meeting, mid)
    require(access, "meeting.schedule", m.pmo_id)
    mom = extract_minutes(body.transcript, m.meeting_type)
    m.transcript, m.minutes, m.status = body.transcript, mom, "COMPLETED"
    if body.create_actions and m.project_id:
        for a in mom.get("actions", []):
            db.add(RaidItem(project_id=m.project_id, kind="ACTION", title=a["title"][:300], owner=a.get("owner", ""),
                            severity="MEDIUM", description=f"From meeting: {m.title}"))
        for d in mom.get("decisions", []):
            db.add(RaidItem(project_id=m.project_id, kind="DECISION", title=d[:300], severity="LOW",
                            description=f"From meeting: {m.title}", status="CLOSED"))
        for r in mom.get("risks", []):
            db.add(RaidItem(project_id=m.project_id, kind="RISK", title=r[:300], severity="MEDIUM",
                            description=f"Raised in meeting: {m.title}"))
    if body.email_minutes and m.attendees:
        html = f"<h3>{m.title} – minutes</h3><p>{mom['summary']}</p><ul>" + "".join(
            f"<li>{a['title']} – {a.get('owner', '')} {a.get('due', '')}</li>" for a in mom.get("actions", [])) + "</ul>"
        graph().send_mail(m.attendees, f"MoM: {m.title}", html)
    db.commit()
    return meeting_out(m)


# ===================================================================== bot
class ChatIn(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    language: Optional[str] = None


@router.post("/bot/chat")
def bot_chat(body: ChatIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    if not access.can("bot.use") and not any(access.can("bot.use", i) for i in access.accessible_pmo_ids()):
        raise HTTPException(403, "Missing bot.use")
    out = orchestrator.chat(db, access.user, access, body.message, body.conversation_id, body.language)
    db.commit()
    return out


@router.get("/bot/history/{conv}")
def bot_history(conv: str, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    rows = db.scalars(select(ChatMessage).where(ChatMessage.user_id == access.user.id, ChatMessage.conversation_id == conv)
                      .order_by(ChatMessage.id))
    return [{"role": r.role, "content": r.content, "meta": r.meta, "at": r.created_at.isoformat()} for r in rows]


@router.post("/bot/actions/{aid}/{decision}")
def bot_action(aid: int, decision: str, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    pa = db.get(PendingAction, aid)
    if not pa or pa.user_id != access.user.id:
        raise HTTPException(404, "Action not found")
    if pa.status != "PENDING":
        return {"status": pa.status, "result": pa.result}
    if decision == "reject":
        pa.status = "REJECTED"
    else:
        try:
            pa.result = orchestrator.execute_action(db, access.user, access, pa)
            pa.status = "EXECUTED"
        except (PermissionError, ValueError) as exc:
            pa.status, pa.result = "FAILED", {"error": str(exc)}
    audit(db, access.user, f"bot.action.{decision}", "pending_action", pa.id, bot_action=pa.action)
    db.commit()
    return {"status": pa.status, "result": pa.result, "summary": pa.summary}


@router.post("/teams/messages")
async def teams_webhook(request: Request, db: Session = Depends(get_db)):
    """Bot Framework activity endpoint (simplified). In production put Azure Bot Service in front and validate
    the JWT from the Bot Connector; map the AAD object id / UPN to a PMO user. Every call is logged as
    teams.* in the audit log so Admin > Integrations > Teams can show live traffic."""
    act = await request.json()
    if act.get("type") != "message":
        audit(db, None, "teams.event", "teams", None, type=act.get("type", ""))
        db.commit()
        return {"type": "message", "text": ""}
    upn = ((act.get("from") or {}).get("userPrincipalName") or (act.get("from") or {}).get("email") or "").lower()
    user = db.scalars(select(User).where(User.email == upn)).first()
    if not user:
        audit(db, None, "teams.unknown_user", "teams", None, who=upn or (act.get("from") or {}).get("id", ""))
        db.commit()
        return {"type": "message", "text": "I don't recognise your account yet. Ask the PMO admin to add you."}
    value = act.get("value") or {}
    text = re.sub(r"<at>.*?</at>", "", act.get("text") or "").strip() or "demo"
    try:
        if value.get("approve"):
            pa = db.get(PendingAction, int(value["approve"]))
            if pa and pa.user_id == user.id and pa.status == "PENDING":
                pa.result = orchestrator.execute_action(db, user, build_access(db, user), pa)
                pa.status = "EXECUTED"
                audit(db, user, "teams.inbound", "teams", None, who=upn, text="approve", channel=act.get("channelId", ""))
                db.commit()
                return {"type": "message", "text": f"Done: {pa.summary}"}
        out = orchestrator.chat(db, user, build_access(db, user), text, (act.get("conversation") or {}).get("id"))
        audit(db, user, "teams.inbound", "teams", None, who=upn, text=text[:80], engine=out["engine"],
              channel=act.get("channelId", ""))
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        audit(db, user, "teams.error", "teams", None, who=upn, error=f"{type(exc).__name__}: {str(exc)[:160]}")
        db.commit()
        return {"type": "message", "text": "Sorry, something went wrong. The PMO admin can see the error in Integrations > Teams."}
    card_actions = [{"type": "Action.Submit", "title": f"Approve: {a['summary'][:40]}", "data": {"approve": a["id"]}}
                    for a in out["actions"]]
    return {"type": "message", "text": out["reply"],
            "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive",
                             "content": {"type": "AdaptiveCard", "version": "1.5",
                                         "body": [{"type": "TextBlock", "text": out["reply"], "wrap": True}],
                                         "actions": card_actions}}] if card_actions else []}


# ===================================================================== admin / RBAC
@router.get("/admin/roles")
def get_roles(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    return {"permissions": PERMISSIONS,
            "roles": [{"id": r.id, "name": r.name, "label": r.label, "scope": r.scope, "description": r.description,
                       "permissions": r.permissions, "is_system": r.is_system} for r in db.scalars(select(RoleDef))]}


class RoleIn(BaseModel):
    name: str
    label: str
    scope: str
    description: str = ""
    permissions: list[str]


@router.put("/admin/roles")
def put_role(body: RoleIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "rbac.manage")
    unknown = set(body.permissions) - set(PERMISSIONS)
    if unknown:
        raise HTTPException(400, f"Unknown permissions {unknown}")
    r = db.scalars(select(RoleDef).where(RoleDef.name == body.name)).first()
    if r is None:
        r = RoleDef(name=body.name.upper(), is_system=False, label=body.label, scope=body.scope)
        db.add(r)
    if r.name == "SUPER_ADMIN" and "rbac.manage" not in body.permissions:
        raise HTTPException(400, "SUPER_ADMIN must keep rbac.manage")
    r.label, r.scope, r.description, r.permissions = body.label, body.scope, body.description, sorted(body.permissions)
    audit(db, access.user, "rbac.role.update", "role", r.id, name=r.name, permissions=r.permissions)
    db.commit()
    return {"ok": True}


@router.get("/admin/users")
def users(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "user.manage")
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "global_role": u.global_role, "is_active": u.is_active,
             "memberships": [{"pmo_id": m.pmo_id, "pmo": m.pmo.name, "role": m.role} for m in u.memberships]}
            for u in db.scalars(select(User).order_by(User.full_name))]


class UserIn(BaseModel):
    email: str
    full_name: str
    global_role: str = "EMPLOYEE"
    password: str = "Welcome@123"


@router.post("/admin/users")
def create_user(body: UserIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "user.manage")
    if body.global_role == "SUPER_ADMIN" and not access.can("rbac.manage"):
        raise HTTPException(403, "Only a super admin can create super admins")
    u = User(email=body.email.lower(), full_name=body.full_name, global_role=body.global_role,
             password_hash=hash_password(body.password))
    db.add(u)
    audit(db, access.user, "user.create", "user", None, email=u.email, role=u.global_role)
    db.commit()
    return {"id": u.id}


class UserPatch(BaseModel):
    global_role: Optional[str] = None
    is_active: Optional[bool] = None


@router.patch("/admin/users/{uid}")
def patch_user(uid: int, body: UserPatch, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "user.manage")
    u = db.get(User, uid)
    if body.global_role == "SUPER_ADMIN" and not access.can("rbac.manage"):
        raise HTTPException(403, "Only a super admin can grant super admin")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(u, k, v)
    audit(db, access.user, "user.update", "user", uid, **body.model_dump(exclude_none=True))
    db.commit()
    return {"ok": True}


@router.get("/admin/audit")
def audit_log(limit: int = 200, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "audit.view")
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return [{"at": a.at.isoformat(), "user": names.get(a.user_id, "system"), "action": a.action, "entity": a.entity,
             "entity_id": a.entity_id, "detail": a.detail}
            for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]


@router.get("/admin/integrations")
def integrations(access: AccessContext = Depends(get_access)):
    return {"llm": {"enabled": llm.available(), "model": settings.LLM_MODEL},
            "graph": graph().name, "translator": "azure" if settings.TRANSLATOR_KEY else "passthrough",
            "jira": "live" if settings.JIRA_BASE_URL else "mock", "libreoffice": soffice_available(),
            "mode": settings.INTEGRATION_MODE, "outbox": OUTBOX[-30:]}
