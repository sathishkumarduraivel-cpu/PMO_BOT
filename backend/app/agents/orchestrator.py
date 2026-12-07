"""Agentic orchestrator: the "brain" of the E-PMO Assistant.

Flow:  user text -> language layer (detect + translate to English) ->
       Claude with a function-calling registry (manual tool loop so that
       actions with side effects stop for human approval) ->
       reply translated back to the user's language.

Every tool runs *as the calling user* through the RBAC AccessContext, so the bot
can never show or change more than the user could in the UI.  Without LLM
credentials an intent router calls the same tools deterministically.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from .. import compliance as C
from .. import knowledge as K
from .. import metrics as M
from ..documents import generate_for
from ..integrations.adapters import graph, translator
from ..models import RRF, SOP, ChatMessage, Meeting, PendingAction, PMO, Project, Resource, User
from ..rbac import AccessContext
from ..templating.tokens import RAG_WORD
from . import llm
from .subagents import SYNONYMS, allocate, match_resources, process_rrf, sow_drift

log = logging.getLogger("pmo.bot")

SYSTEM = """You are E-PMO Assistant, the enterprise PMO bot living in Microsoft Teams. You serve executives, PMO \
leads, project managers and engineers across the Enterprise PMO and its sub-PMOs (Infrastructure, Development, \
account, project and team PMOs).

How you work:
- Break multi-part requests into tool calls and run independent calls in parallel.
- Always use tools for facts (status, RAG, budgets, people, compliance, SOP/SOW content). Never invent numbers.
- Follow the project's SOP and SOW: when a question touches process, scope, deliverables or approvals, call \
search_knowledge first and cite the document title.
- Treat regulated projects (healthcare, finance, security) with their compliance frameworks in mind; flag gaps.
- Actions with side effects (allocating people, booking meetings, sending mail) go through tools that return a \
pending approval. Tell the user what will happen and that they can approve it with the button.
- Reply in short, skimmable Markdown for a Teams chat: lead with the answer, then 2-6 bullets, then links.
- RAG letters: G = Green, A = Amber, R = Red.
Today is {today}. The user is {name} ({role})."""


@dataclass
class BotContext:
    db: Session
    user: User
    access: AccessContext
    actions: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)


# ======================================================================= helpers
def _projects(bc: BotContext) -> list[Project]:
    ids = bc.access.accessible_pmo_ids("project.view")
    return M.projects_in(bc.db, ids, include_closed=False)


def _find_project(bc: BotContext, name: str) -> Optional[Project]:
    if not name:
        return None
    name_l = name.lower()
    best, best_s = None, 0.0
    for p in _projects(bc):
        cands = [p.name.lower(), p.code.lower()]
        s = max(SequenceMatcher(None, name_l, c).ratio() for c in cands)
        if name_l in p.name.lower() or p.code.lower() == name_l or any(w in p.name.lower() for w in name_l.split() if len(w) > 3):
            s = max(s, 0.75)
        if s > best_s:
            best, best_s = p, s
    return best if best_s >= 0.5 else None


def _find_pmo(bc: BotContext, name: str) -> Optional[PMO]:
    ids = bc.access.accessible_pmo_ids()
    pmos = [p for p in bc.db.scalars(select(PMO).where(PMO.id.in_(ids)))]
    if not name:
        return next((p for p in pmos if p.parent_id is None), pmos[0] if pmos else None)
    return max(pmos, key=lambda p: SequenceMatcher(None, name.lower(), p.name.lower()).ratio(), default=None)


def _pending(bc: BotContext, action: str, payload: dict, summary: str) -> dict:
    pa = PendingAction(user_id=bc.user.id, action=action, payload=payload, summary=summary)
    bc.db.add(pa)
    bc.db.flush()
    bc.actions.append({"id": pa.id, "action": action, "summary": summary})
    return {"pending_approval_id": pa.id, "summary": summary,
            "note": "Not executed yet. The user must approve it with the button in the chat."}


def _date(s: Optional[str], default: Optional[dt.date] = None) -> dt.date:
    if not s:
        return default or dt.date.today()
    s = s.strip().lower()
    today = dt.date.today()
    if s in ("today",):
        return today
    if s in ("tomorrow",):
        return today + dt.timedelta(days=1)
    if "next week" in s:
        return today + dt.timedelta(days=7 - today.weekday())
    d = K.parse_date(s)
    if d:
        return d
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        return default or today


# ======================================================================= tools
TOOLS: dict[str, dict] = {}


def tool(name: str, description: str, properties: dict, required: Optional[list] = None, perm: str = "bot.use"):
    def deco(fn: Callable[[BotContext, dict], Any]):
        TOOLS[name] = {"fn": fn, "perm": perm, "schema": {
            "name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": required or []}}}
        return fn
    return deco


@tool("list_projects", "List active projects the user can see, optionally filtered by RAG, PMO, category or text.",
      {"rag": {"type": "string", "enum": ["R", "A", "G"]}, "pmo": {"type": "string"}, "text": {"type": "string"},
       "category": {"type": "string"}}, perm="project.view")
def t_list_projects(bc: BotContext, a: dict):
    rows = [M.project_row(p) | {"category": p.category} for p in _projects(bc)]
    if a.get("rag"):
        rows = [r for r in rows if r["rag"] == a["rag"]]
    if a.get("pmo"):
        rows = [r for r in rows if a["pmo"].lower() in r["pmo"].lower()]
    if a.get("category"):
        rows = [r for r in rows if a["category"].lower() in r["category"].lower()]
    if a.get("text"):
        rows = [r for r in rows if a["text"].lower() in (r["name"] + r["code"]).lower()]
    return [{k: r[k] for k in ("code", "name", "pmo", "rag", "percent_complete", "manager", "burn_rate", "category")}
            for r in rows[:40]]


@tool("get_project_status", "RAG status, progress, budget burn, top risks, milestones, compliance score and SOW "
      "drift for one project.", {"project": {"type": "string", "description": "Project name or code"}},
      ["project"], perm="project.view")
def t_project_status(bc: BotContext, a: dict):
    p = _find_project(bc, a.get("project", ""))
    if not p:
        return {"error": f"No visible project matches '{a.get('project')}'."}
    row = M.project_row(p)
    if not bc.access.can("finance.view", p.pmo_id):
        for k in ("budget", "budget_capex", "budget_opex", "actual_spend", "forecast_spend", "expected_benefit",
                  "realized_benefit", "burn_rate"):
            row.pop(k, None)
    risks = [M.raid_row(r) for r in M.raid_for(bc.db, [p.id])][:5]
    comp = C.project_compliance(bc.db, p.id)
    sow = bc.db.scalars(select(SOP).where(SOP.project_id == p.id, SOP.doc_type == "SOW")).first()
    bc.links.append({"label": f"Open {p.code} dashboard", "href": f"/projects/{p.id}"})
    return {"project": row, "top_risks": [{k: r[k] for k in ("kind", "title", "severity", "owner", "due_date")} for r in risks],
            "milestones": [M.milestone_row(m) for m in p.milestones][:8],
            "compliance": {"score": comp["overall"]["score"], "rag": comp["overall"]["rag"],
                           "frameworks": [f["code"] for f in comp["frameworks"]],
                           "critical_gaps": [g["ref"] + " " + g["title"] for g in comp["gaps"] if g["severity"] == "CRITICAL"][:5]},
            "sow_findings": sow_drift(p, sow.analysis) if sow and sow.analysis else []}


@tool("portfolio_summary", "Enterprise or PMO-level portfolio health: RAG mix, budget vs actual, benefits, red "
      "projects, compliance.", {"pmo": {"type": "string", "description": "PMO name; empty = whole EPMO"}},
      perm="pmo.view")
def t_portfolio(bc: BotContext, a: dict):
    pmo = _find_pmo(bc, a.get("pmo", ""))
    allowed = bc.access.accessible_pmo_ids("project.view")
    projects = M.subtree_projects(bc.db, pmo.id, allowed)
    s = M.portfolio_summary(projects)
    if not bc.access.can("finance.view", pmo.id):
        s = {k: v for k, v in s.items() if k in ("project_count", "rag", "health_index", "avg_completion")}
    red = [M.project_row(p) for p in projects if M.computed_rag(p) == "R"]
    comp = C.portfolio_compliance(bc.db, projects)
    bc.links.append({"label": "EPMO dashboard", "href": f"/pmos/{pmo.id}"})
    return {"pmo": pmo.name, "summary": s, "red_projects": [{"name": r["name"], "manager": r["manager"]} for r in red],
            "compliance_avg": comp["avg_score"], "non_compliant_projects": comp["non_compliant_projects"]}


@tool("find_resources", "Find people who match skills / role and are free for a period. Use for 'who is available'.",
      {"skills": {"type": "array", "items": {"type": "string"}}, "role": {"type": "string"},
       "percent": {"type": "integer", "default": 100}, "start": {"type": "string", "description": "YYYY-MM-DD or 'next week'"},
       "months": {"type": "integer", "default": 3}}, perm="resource.view")
def t_find_resources(bc: BotContext, a: dict):
    start = _date(a.get("start"))
    end = start + dt.timedelta(days=30 * int(a.get("months") or 3))
    return match_resources(bc.db, skills=a.get("skills") or [], role_title=a.get("role", ""),
                           percent=int(a.get("percent") or 100), start=start, end=end)


@tool("bench_report", "People currently on the bench and people rolling off in the next 30 days.", {},
      perm="resource.view")
def t_bench(bc: BotContext, a: dict):
    load = M.resource_load(bc.db)
    soon = dt.date.today() + dt.timedelta(days=30)
    return {"bench": [{"name": r["name"], "role": r["role"], "skills": r["skills"]} for r in load if r["on_bench"]],
            "rolling_off": [{"name": r["name"], "role": r["role"], "date": r["rolloff_date"]} for r in load
                            if r["rolloff_date"] and dt.date.fromisoformat(r["rolloff_date"]) <= soon]}


@tool("raise_rrf", "Create a Resource Request Form for a project and run skill/capacity matching. Returns the best "
      "candidate and an approval to block them.",
      {"project": {"type": "string"}, "role": {"type": "string"}, "skills": {"type": "array", "items": {"type": "string"}},
       "percent": {"type": "integer"}, "start": {"type": "string"}, "months": {"type": "integer"},
       "justification": {"type": "string"}}, ["project", "role"], perm="rrf.create")
def t_raise_rrf(bc: BotContext, a: dict):
    p = _find_project(bc, a["project"])
    if not p:
        return {"error": "Project not found or not visible."}
    if not bc.access.can("rrf.create", p.pmo_id):
        return {"error": "You cannot raise RRFs for this project's PMO."}
    start = _date(a.get("start"), dt.date.today() + dt.timedelta(days=7))
    n = bc.db.query(RRF).count() + 1
    rrf = RRF(code=f"RRF-{dt.date.today():%y}{n:04d}", project_id=p.id, requested_by=bc.user.id, role_title=a["role"],
              skills=a.get("skills") or [w for w in re.findall(r"[A-Za-z\.\+#]+", a["role"]) if len(w) > 2],
              percent=int(a.get("percent") or 100), start_date=start,
              end_date=start + dt.timedelta(days=30 * int(a.get("months") or 3)), justification=a.get("justification", ""))
    bc.db.add(rrf)
    bc.db.flush()
    result = process_rrf(bc.db, rrf)
    out = {"rrf": rrf.code, "status": rrf.status, "notes": rrf.decision_notes, "candidates": result["candidates"][:3]}
    if rrf.proposed_resource_id:
        res = bc.db.get(Resource, rrf.proposed_resource_id)
        out["approval"] = _pending(bc, "allocate_resource", {"rrf_id": rrf.id, "resource_id": res.id},
                                   f"Block {res.name} on {p.name} at {rrf.percent}% from {rrf.start_date:%d %b %Y} "
                                   f"to {rrf.end_date:%d %b %Y} ({rrf.code})")
    return out


@tool("schedule_meeting", "Prepare a Teams meeting (CAB, cutover/bridge, vendor sync, scrum of scrums, sprint planning, "
      "retro, defect triage, steering committee, portfolio review, resource sync, onboarding, status). The bot joins "
      "and posts minutes afterwards. Needs user approval.",
      {"meeting_type": {"type": "string"}, "title": {"type": "string"}, "project": {"type": "string"},
       "attendees": {"type": "array", "items": {"type": "string"}}, "when": {"type": "string"},
       "duration_minutes": {"type": "integer", "default": 30}}, ["meeting_type", "title"], perm="meeting.schedule")
def t_schedule(bc: BotContext, a: dict):
    p = _find_project(bc, a.get("project", "")) if a.get("project") else None
    attendees = a.get("attendees") or []
    if p and not attendees:
        attendees = [r.email for r in bc.db.scalars(select(Resource)) if r.email and
                     any(al.project_id == p.id and al.status != "RELEASED" for al in r.allocations)][:12]
        if p.manager:
            attendees.insert(0, p.manager.email)
    after = dt.datetime.combine(_date(a.get("when"), dt.date.today() + dt.timedelta(days=1)), dt.time(9))
    start = graph().find_slot(attendees, int(a.get("duration_minutes") or 30), after - dt.timedelta(hours=1))
    payload = {"meeting_type": a["meeting_type"].upper().replace(" ", "_"), "title": a["title"],
               "project_id": p.id if p else None, "pmo_id": p.pmo_id if p else None, "attendees": attendees,
               "start": start.isoformat(), "duration": int(a.get("duration_minutes") or 30)}
    return _pending(bc, "schedule_meeting", payload,
                    f"Book '{a['title']}' on {start:%a %d %b %H:%M} for {payload['duration']} min with "
                    f"{len(attendees)} attendees; the bot will join and post minutes.")


@tool("generate_document", "Generate a PPT deck (default), Word, Excel or PDF from the PMO's own uploaded template "
      "for a project or a whole PMO.",
      {"project": {"type": "string"}, "pmo": {"type": "string"},
       "purpose": {"type": "string", "enum": ["STATUS_REPORT", "STEERCO", "EXEC_DASHBOARD", "SPRINT_REVIEW",
                                              "READINESS_REVIEW", "RCA", "CAPACITY_FORECAST", "RELEASE_NOTES"]},
       "format": {"type": "string", "enum": ["pptx", "docx", "xlsx", "pdf"]}}, perm="document.generate")
def t_generate(bc: BotContext, a: dict):
    p = _find_project(bc, a.get("project", "")) if a.get("project") else None
    pmo = None if p else _find_pmo(bc, a.get("pmo", ""))
    target_pmo = p.pmo_id if p else pmo.id
    if not bc.access.can("document.generate", target_pmo):
        return {"error": "You do not have document.generate on that PMO."}
    try:
        doc = generate_for(bc.db, bc.user, pmo=pmo, project=p, purpose=a.get("purpose") or "STATUS_REPORT",
                           fmt=a.get("format") or "pptx", allowed_pmo_ids=bc.access.accessible_pmo_ids("project.view"))
    except LookupError as exc:
        return {"error": str(exc)}
    bc.links.append({"label": f"Download {doc.title}", "href": f"/api/documents/{doc.id}/download"})
    return {"document_id": doc.id, "title": doc.title, "download": f"/api/documents/{doc.id}/download",
            "template": doc.report.get("template"), "mode": doc.report.get("mode")}


@tool("search_knowledge", "Search SOPs, SOWs, contracts and compliance frameworks the user can see. Use for process, "
      "scope, deliverables, approvals and policy questions.",
      {"query": {"type": "string"}, "project": {"type": "string"}}, ["query"], perm="sop.view")
def t_search(bc: BotContext, a: dict):
    p = _find_project(bc, a.get("project", "")) if a.get("project") else None
    hits = K.search(bc.db, a["query"], pmo_ids=list(bc.access.accessible_pmo_ids("sop.view")),
                    project_id=p.id if p else None, k=5)
    return [{"source": h["title"], "excerpt": h["text"][:700]} for h in hits] or {"result": "No matching SOP/SOW text."}


@tool("compliance_status", "Compliance frameworks applied to a project, score, overdue and non-compliant controls.",
      {"project": {"type": "string"}}, ["project"], perm="project.view")
def t_compliance(bc: BotContext, a: dict):
    p = _find_project(bc, a["project"])
    if not p:
        return {"error": "Project not found."}
    c = C.project_compliance(bc.db, p.id)
    bc.links.append({"label": f"{p.code} compliance", "href": f"/projects/{p.id}?tab=compliance"})
    return {"project": p.name, "category": p.category, "overall": c["overall"],
            "frameworks": [{k: f[k] for k in ("code", "score", "rag", "overdue")} for f in c["frameworks"]],
            "top_gaps": [{k: g[k] for k in ("framework", "ref", "title", "severity", "status", "due_date")} for g in c["gaps"][:8]]}


@tool("capacity_forecast", "Supply vs demand per role family for the next 6 months (shortages show as negative gap).",
      {}, perm="resource.view")
def t_capacity(bc: BotContext, a: dict):
    h = M.capacity_heatmap(bc.db, 6)
    short = [{"role": r["role"], "month": h["months"][i], "gap_fte": c["gap"]}
             for r in h["rows"] for i, c in enumerate(r["cells"]) if c["gap"] < 0]
    return {"months": h["months"], "shortages": short[:20]}


# ======================================================================= approvals
def execute_action(db: Session, user: User, access: AccessContext, pa: PendingAction) -> dict:
    p = pa.payload
    if pa.action == "allocate_resource":
        rrf = db.get(RRF, p["rrf_id"])
        if not access.can("rrf.create", rrf.project.pmo_id) and not access.can("resource.manage", rrf.project.pmo_id):
            raise PermissionError("Not allowed to allocate on this project")
        alloc = allocate(db, rrf, p["resource_id"], soft=not access.can("rrf.approve", rrf.project.pmo_id))
        res = db.get(Resource, p["resource_id"])
        if res.email:
            graph().send_mail([res.email], f"You have been {'soft-' if alloc.status == 'SOFT_BLOCK' else ''}blocked for "
                              f"{rrf.project.name}", f"<p>{rrf.code}: {rrf.percent}% from {rrf.start_date} to {rrf.end_date}.</p>")
        return {"allocation_status": alloc.status, "rrf": rrf.code, "resource": res.name}
    if pa.action == "schedule_meeting":
        start = dt.datetime.fromisoformat(p["start"])
        end = start + dt.timedelta(minutes=p["duration"])
        ev = graph().create_meeting(p["title"], start, end, p["attendees"] or [user.email],
                                    "Scheduled by E-PMO Assistant. The assistant will join to capture minutes.")
        m = Meeting(pmo_id=p.get("pmo_id"), project_id=p.get("project_id"), meeting_type=p["meeting_type"],
                    title=p["title"], start=start, end=end, attendees=p["attendees"], join_url=ev["join_url"],
                    external_id=ev["id"], created_by=user.id)
        db.add(m)
        db.flush()
        return {"meeting_id": m.id, "join_url": ev["join_url"], "start": p["start"]}
    raise ValueError(f"Unknown action {pa.action}")


# ======================================================================= LLM loop
def _run_tool(bc: BotContext, name: str, args: dict) -> Any:
    spec = TOOLS.get(name)
    if not spec:
        return {"error": f"unknown tool {name}"}
    if spec["perm"] not in bc.access.perms_at(None) and not any(
            spec["perm"] in bc.access.perms_at(pid) for pid in bc.access.accessible_pmo_ids()):
        return {"error": f"Permission '{spec['perm']}' required."}
    try:
        return spec["fn"](bc, args or {})
    except Exception as exc:  # noqa: BLE001 - tools must never crash the chat
        log.exception("tool %s failed", name)
        return {"error": f"{type(exc).__name__}: {exc}"}


def _history(db: Session, user: User, conv: str, limit: int = 12) -> list[dict]:
    rows = list(db.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.conversation_id == conv)
                           .order_by(ChatMessage.id.desc()).limit(limit)))
    return [{"role": r.role, "content": r.content} for r in reversed(rows) if r.role in ("user", "assistant")]


def _llm_answer(bc: BotContext, text: str, history: list[dict]) -> str:
    tools = [t["schema"] for t in TOOLS.values()]
    system = SYSTEM.format(today=dt.date.today().isoformat(), name=bc.user.full_name, role=bc.user.global_role)
    messages = history + [{"role": "user", "content": text}]
    for _ in range(8):
        resp = llm.create(max_tokens=16000, system=system, tools=tools, messages=messages)
        if resp.stop_reason == "refusal":
            return "I can't help with that request."
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not uses:
            return "\n".join(b.text for b in resp.content if b.type == "text").strip()
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for u in uses:
            out = _run_tool(bc, u.name, dict(u.input or {}))
            results.append({"type": "tool_result", "tool_use_id": u.id,
                            "content": json.dumps(out, default=str)[:30_000],
                            **({"is_error": True} if isinstance(out, dict) and "error" in out else {})})
        messages.append({"role": "user", "content": results})
    return "I ran out of steps on that one. Try narrowing the question."


# ======================================================================= offline intent router
def _rule_answer(bc: BotContext, text: str) -> str:
    parts = [p.strip() for p in re.split(r"\band\b(?=\s+(?:who|what|which|schedule|generate|create|show|give|how))|\?\s+", text, flags=re.I) if p.strip()]
    out = []
    for part in parts:
        out.append(_rule_one(bc, part))
    return "\n\n".join(o for o in out if o)


def _project_from_text(bc: BotContext, text: str) -> Optional[Project]:
    low = text.lower()
    best = None
    for p in _projects(bc):
        if p.code.lower() in low or p.name.lower() in low:
            return p
        words = [w for w in re.findall(r"[a-z0-9]+", p.name.lower()) if len(w) > 2 and w not in ("the", "and", "project")]
        hits = sum(1 for w in words if w in low)
        if hits and (best is None or hits > best[0]):
            best = (hits, p)
    return best[1] if best else None


def _rule_one(bc: BotContext, text: str) -> str:
    low = text.lower()
    proj = _project_from_text(bc, text)
    if re.search(r"\b(ppt|deck|slides?|presentation|report|docx|word|excel|xlsx|pdf)\b", low) and \
            re.search(r"\b(generate|create|make|build|prepare|send|give)\b", low):
        fmt = "docx" if re.search(r"\b(word|docx)\b", low) else "xlsx" if re.search(r"excel|xlsx|tracker", low) else \
            "pdf" if "pdf" in low else "pptx"
        purpose = ("STEERCO" if "steer" in low else "SPRINT_REVIEW" if "sprint" in low else "READINESS_REVIEW" if "readiness" in low
                   else "EXEC_DASHBOARD" if ("portfolio" in low or "executive" in low) and not proj else "STATUS_REPORT")
        r = _run_tool(bc, "generate_document", {"project": proj.name if proj else "", "purpose": purpose, "format": fmt})
        if "error" in r:
            return f"⚠️ {r['error']}"
        return f"📄 **{r['title']}** is ready ({fmt.upper()}, built from template *{r['template']['name']}*, mode `{r['mode']}`)."
    if re.search(r"\b(schedule|book|set up|arrange)\b.*\b(call|meeting|triage|cab|sync|review|retro|planning)\b", low):
        mtype = next((t for k, t in [("triage", "DEFECT_TRIAGE"), ("cab", "CAB"), ("cutover", "CUTOVER"), ("bridge", "CUTOVER"),
                                     ("vendor", "VENDOR_SYNC"), ("retro", "RETRO"), ("planning", "SPRINT_PLANNING"),
                                     ("steer", "STEERCO"), ("scrum of", "SCRUM_OF_SCRUMS"), ("resource", "RESOURCE_SYNC")]
                      if k in low), "STATUS")
        when = "tomorrow" if "tomorrow" in low else "next week" if "next week" in low else ""
        r = _run_tool(bc, "schedule_meeting", {"meeting_type": mtype, "title": f"{mtype.replace('_', ' ').title()}" +
                                               (f" – {proj.name}" if proj else ""), "project": proj.name if proj else "",
                                               "when": when})
        return f"🗓️ {r['summary']}\n\nApprove below and I'll send the invite." if "summary" in r else f"⚠️ {r.get('error')}"
    if re.search(r"\b(i need|need a|need an|rrf|request)\b", low) and re.search(r"(developer|engineer|tester|qa|analyst|architect|admin|manager|designer)", low):
        role = re.search(r"((?:senior |junior |lead )?[\w\.\+#]+ (?:developer|engineer|tester|analyst|architect|admin|designer)|qa(?: engineer)?)", low)
        months = re.search(r"(\d+)\s*months?", low)
        pct = re.search(r"(\d+)\s*%", low)
        if not proj:
            proj = (_projects(bc) or [None])[0]
        r = _run_tool(bc, "raise_rrf", {"project": proj.name if proj else "", "role": role.group(1) if role else "engineer",
                                        "months": int(months.group(1)) if months else 3, "percent": int(pct.group(1)) if pct else 100,
                                        "start": "next week" if "next week" in low else ""})
        if "error" in r:
            return f"⚠️ {r['error']}"
        msg = f"🧾 Raised **{r['rrf']}** for {proj.name}. Status: **{r['status']}**. {r['notes']}"
        if r.get("approval"):
            msg += "\n\nShall I block them? Approve below."
        return msg
    if re.search(r"\b(available|availability|bench|free|who can help|who is free)\b", low):
        skills = [w for w in re.findall(r"[a-z\.\+#]+", low) if w in {s for syn in SYNONYMS.values() for s in syn} | set(SYNONYMS)]
        if skills:
            r = _run_tool(bc, "find_resources", {"skills": skills})
            return "👥 **Best matches**\n" + "\n".join(f"- {c['name']} ({c['role']}) score {c['score']}: {c['why']}" for c in r[:5]) if r else "No matches."
        r = _run_tool(bc, "bench_report", {})
        if "error" in r:
            return f"⚠️ {r['error']}"
        b = "\n".join(f"- {x['name']} – {x['role']} ({', '.join(x['skills'][:4])})" for x in r["bench"][:8]) or "- nobody on the bench"
        ro = "\n".join(f"- {x['name']} – {x['role']} rolls off {x['date']}" for x in r["rolling_off"][:6]) or "- none in 30 days"
        return f"👥 **On the bench**\n{b}\n\n**Rolling off soon**\n{ro}"
    if re.search(r"complian|hipaa|owasp|pci|sox|gdpr|iso ?27001|soc ?2|audit", low) and proj:
        r = _run_tool(bc, "compliance_status", {"project": proj.name})
        o = r["overall"]
        gaps = "\n".join(f"- {g['framework']} {g['ref']}: {g['title']} ({g['severity'].title()}, {g['status'].replace('_', ' ').lower()})" for g in r["top_gaps"][:5])
        fws = ", ".join(f"{f['code']} {f['score']:.0f}%" for f in r["frameworks"])
        return f"🛡️ **{proj.name}** compliance score **{o['score']}%** ({RAG_WORD[o['rag']]}), {o['overdue']} overdue.\nFrameworks: {fws}\n{gaps}"
    if re.search(r"\b(sop|sow|scope|deliverable|policy|procedure|process|approval|sign[- ]off|acceptance|how do|what is the)\b", low):
        r = _run_tool(bc, "search_knowledge", {"query": text, "project": proj.name if proj else ""})
        if isinstance(r, dict):
            return "📚 I couldn't find that in the SOPs or SOWs you can access."
        return "📚 **From your SOP / SOW library**\n" + "\n".join(f"- *{h['source']}*: {h['excerpt'][:260].strip()}…" for h in r[:3])
    if proj and re.search(r"\b(status|rag|health|progress|burn|budget|update|how is|how's)\b", low):
        r = _run_tool(bc, "get_project_status", {"project": proj.name})
        p = r["project"]
        lines = [f"**{p['name']}** is **{RAG_WORD.get(p['rag'], p['rag'])}** – {p['percent_complete']:.0f}% complete, phase {p['phase']}."]
        if "burn_rate" in p:
            lines.append(f"- Burn rate: {p['burn_rate']}% of ${p['budget'] / 1e6:.2f}M (forecast ${p['forecast_spend'] / 1e6:.2f}M)")
        lines.append(f"- Schedule {RAG_WORD[p['rag_schedule']]}, Budget {RAG_WORD[p['rag_budget']]}, Scope {RAG_WORD[p['rag_scope']]}, Resources {RAG_WORD[p['rag_resource']]}")
        for rk in r["top_risks"][:3]:
            lines.append(f"- {rk['kind'].title()}: {rk['title']} ({rk['severity'].title()}, {rk['owner']})")
        lines.append(f"- Compliance {r['compliance']['score']}% across {', '.join(r['compliance']['frameworks']) or 'no frameworks'}")
        for f in r["sow_findings"][:2]:
            lines.append(f"- SOW: {f}")
        return "\n".join(lines)
    if re.search(r"\b(portfolio|overall|all projects|enterprise|epmo|red projects|health)\b", low):
        r = _run_tool(bc, "portfolio_summary", {})
        s = r["summary"]
        txt = (f"📊 **{r['pmo']}**: {s['project_count']} active projects – 🟢 {s['rag']['G']} · 🟠 {s['rag']['A']} · 🔴 {s['rag']['R']} "
               f"(health index {s['health_index']}).")
        if "burn_rate" in s:
            txt += f"\n- Spend {s['burn_rate']}% of ${s['budget'] / 1e6:.1f}M budget; benefits realised {s['benefit_realization']}%"
        if r["red_projects"]:
            txt += "\n- Red: " + ", ".join(f"{x['name']} ({x['manager']})" for x in r["red_projects"])
        txt += f"\n- Average compliance score {r['compliance_avg']}%"
        return txt
    if proj:  # a project was named but no other intent matched (e.g. a non-English question): give its status
        return _rule_one(bc, f"status of {proj.name}")
    if re.search(r"capacity|shortage|forecast|heatmap", low):
        r = _run_tool(bc, "capacity_forecast", {})
        return "📈 **Capacity shortages**\n" + ("\n".join(f"- {s['role']}: {s['gap_fte']} FTE in {s['month']}" for s in r["shortages"][:8]) or "- none")
    return ("I can help with project status and RAG, portfolio health, resources and RRFs, meetings, decks from your "
            "templates, SOP/SOW questions and compliance. Try: *\"Give me the RAG status of the ERP migration and who is "
            "available to help\"*.")


# ======================================================================= entry point
LANG_NAMES = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam",
              "mr": "Marathi", "bn": "Bengali", "ar": "Arabic", "fr": "French", "de": "German", "es": "Spanish",
              "ja": "Japanese", "zh-Hans": "Chinese (Simplified)"}

INTRO = """👋 **I'm your PMO assistant.** I work like a project PMO that has read your SOPs and SOWs, and I only show what your role allows.

**What I can do**
- **Status & RAG**: "status of Patient Portal 2.0", "portfolio summary", "which projects are red?"
- **Resources**: "who is on the bench?", "any React developers free next month?", "raise an RRF for a QA engineer on EHR Integration Hub"
- **Meetings**: "schedule a steering call for ERP Cloud Migration next week"; I find a free slot and send the Teams invite
- **Decks & documents**: "generate the status deck for Patient Portal 2.0"; I fill your PMO's own PowerPoint template
- **SOP / SOW**: "what does the SOW say about acceptance criteria?"
- **Compliance**: "are we PCI compliant on Payments Gateway Revamp?"
- **Capacity**: "where are we short of people in the next 3 months?"

**How I keep you safe**: anything that changes data (allocations, meetings) waits for your **Approve** button.
I understand and reply in English, தமிழ், हिन्दी and more. Pick a language in my header or just write in it."""


def _localise(text: str, lang: str) -> str:
    """Azure Translator when configured, else Claude, else unchanged."""
    if lang == "en":
        return text
    if settings.TRANSLATOR_KEY:
        return translator.translate(text, lang, "en")
    if llm.available():
        try:
            resp = llm.create(max_tokens=4000, output_config={"effort": "low"},
                              system="Translate the user's Markdown into the requested language. Keep Markdown, emoji, "
                                     "numbers, dates, project names and codes unchanged. Output only the translation.",
                              messages=[{"role": "user", "content": f"Language: {LANG_NAMES.get(lang, lang)}\n\n{text}"}])
            out = next((b.text for b in resp.content if b.type == "text"), "")
            return out or text
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM translation failed: %s", exc)
    return text


def chat(db: Session, user: User, access: AccessContext, text: str, conversation_id: Optional[str] = None,
         language: Optional[str] = None) -> dict:
    conv = conversation_id or uuid.uuid4().hex
    lang = translator.detect(text)
    english = translator.translate(text, "en", lang) if lang != "en" else text
    bc = BotContext(db=db, user=user, access=access)
    history = _history(db, user, conv)
    engine = "rules"
    if re.fullmatch(r"\s*(demo|help|intro|introduce yourself|who are you\??|what can you do\??|tour)\s*", english, re.I):
        answer = INTRO
    elif llm.available():
        try:
            answer = _llm_answer(bc, english, history)
            engine = "llm"
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM orchestrator failed, falling back: %s", exc)
            answer = _rule_answer(bc, english)
    else:
        answer = _rule_answer(bc, english)
    reply_lang = language or (lang if lang != "en" else (user.preferred_language or "en"))
    final = _localise(answer, reply_lang)
    db.add(ChatMessage(user_id=user.id, conversation_id=conv, role="user", content=text, meta={"lang": lang}))
    db.add(ChatMessage(user_id=user.id, conversation_id=conv, role="assistant", content=final,
                       meta={"engine": engine, "actions": bc.actions, "links": bc.links}))
    db.flush()
    return {"conversation_id": conv, "reply": final, "engine": engine, "language": reply_lang,
            "actions": bc.actions, "links": bc.links}
