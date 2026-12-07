"""Super-admin only: connectors (AI, database, workplace, cloud, ITSM, reporting), ITSM per PMO, Teams app."""
from __future__ import annotations

import datetime as dt
import io
import json
import zipfile
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import audit, get_access
from ..db import get_db
from ..integrations import runtime
from ..integrations.catalog import BY_ID, CATEGORIES, PROVIDERS
from ..models import PMO, AuditLog, IntegrationConfig, PmoTool
from ..rbac import AccessContext
from ..secrets_box import mask, seal, unseal

router = APIRouter(prefix="/api/admin", tags=["integrations"])


def super_admin(access: AccessContext = Depends(get_access)) -> AccessContext:
    if access.user.global_role != "SUPER_ADMIN":
        raise HTTPException(403, "Only a Super Admin can manage integrations")
    return access


def _row(db: Session, provider: str) -> Optional[IntegrationConfig]:
    return db.scalars(select(IntegrationConfig).where(IntegrationConfig.provider == provider)).first()


def _out(spec: dict, row: Optional[IntegrationConfig]) -> dict:
    sec = unseal(row.secrets_enc) if row else {}
    cfg = (row.config if row else {}) or {}
    return {**{k: spec[k] for k in ("id", "category", "name", "color", "mono", "fields")}, "help": spec.get("help", ""),
            "enabled": bool(row and row.enabled), "primary": bool(cfg.get("_primary")),
            "values": {f["key"]: cfg.get(f["key"], "") for f in spec["fields"] if not f["secret"]},
            "secrets": {f["key"]: mask(sec.get(f["key"], "")) for f in spec["fields"] if f["secret"]},
            "last_test": row.last_test if row else {}, "updated_at": row.updated_at.isoformat() if row else None}


@router.get("/connectors")
def list_connectors(_: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    rows = {r.provider: r for r in db.scalars(select(IntegrationConfig))}
    return {"categories": [{"id": c, "name": n, "description": d} for c, n, d in CATEGORIES],
            "providers": [_out(p, rows.get(p["id"])) for p in PROVIDERS]}


class ConnectorIn(BaseModel):
    enabled: bool = True
    values: dict = {}
    clear: list[str] = []


@router.put("/connectors/{provider}")
def save_connector(provider: str, body: ConnectorIn, access: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    spec = BY_ID.get(provider) or _404()
    row = _row(db, provider) or IntegrationConfig(provider=provider, category=spec["category"], config={})
    db.add(row)
    cfg, sec = dict(row.config or {}), unseal(row.secrets_enc)
    for f in spec["fields"]:
        k, v = f["key"], body.values.get(f["key"])
        if f["secret"]:
            if k in body.clear:
                sec.pop(k, None)
            elif v and not str(v).startswith("••••"):
                sec[k] = str(v).strip()
        elif v is not None:
            cfg[k] = str(v).strip()
    row.config, row.secrets_enc, row.enabled, row.updated_by = cfg, seal(sec), body.enabled, access.user.id
    if provider == "database" and sec.get("url"):
        runtime.save_database_url(sec["url"])
    audit(db, access.user, "integration.save", "integration", None, provider=provider, enabled=body.enabled,
          fields=sorted(k for k in body.values if body.values[k]))
    db.commit()
    runtime.apply_all(db)
    return _out(spec, row)


@router.post("/connectors/{provider}/test")
def test_connector(provider: str, body: Optional[ConnectorIn] = None, access: AccessContext = Depends(super_admin),
                   db: Session = Depends(get_db)):
    BY_ID.get(provider) or _404()
    row = _row(db, provider)
    v = runtime.values(row) if row else {}
    for k, val in ((body.values if body else {}) or {}).items():
        if val and not str(val).startswith("••••"):
            v[k] = val
    res = runtime.test(provider, v) | {"at": dt.datetime.now().isoformat(timespec="seconds")}
    if row:
        row.last_test = res
    audit(db, access.user, "integration.test", "integration", None, provider=provider, ok=res["ok"])
    db.commit()
    return res


class PrimaryIn(BaseModel):
    provider: str


@router.put("/workspace/primary")
def set_primary(body: PrimaryIn, access: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    if BY_ID.get(body.provider, {}).get("category") != "workspace":
        raise HTTPException(400, "Not a workplace environment")
    for p in PROVIDERS:
        if p["category"] == "workspace":
            row = _row(db, p["id"])
            if p["id"] == body.provider and not row:
                row = IntegrationConfig(provider=p["id"], category="workspace", config={})
                db.add(row)
            if row:
                row.config = {**(row.config or {}), "_primary": p["id"] == body.provider}
    audit(db, access.user, "integration.primary_workspace", "integration", None, provider=body.provider)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ ITSM per PMO
@router.get("/pmo-tools")
def pmo_tools(_: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    tools = {(t.pmo_id, t.kind): t for t in db.scalars(select(PmoTool))}
    pmos = list(db.scalars(select(PMO).order_by(PMO.id)))
    by_id = {p.id: p for p in pmos}
    out = []
    for p in pmos:
        own = tools.get((p.id, "ITSM"))
        cur, inherited = p, None
        while not own and cur.parent_id:
            cur = by_id[cur.parent_id]
            if (cur.id, "ITSM") in tools:
                inherited = {"provider": tools[(cur.id, "ITSM")].provider, "from": cur.name}
                break
        out.append({"pmo_id": p.id, "name": p.name, "pmo_type": p.pmo_type, "parent_id": p.parent_id,
                    "itsm": own.provider if own else None, "settings": own.settings if own else {}, "inherited": inherited})
    return out


class ToolIn(BaseModel):
    provider: Optional[str] = None
    settings: dict = {}


@router.put("/pmo-tools/{pmo_id}/itsm")
def set_pmo_itsm(pmo_id: int, body: ToolIn, access: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    if body.provider and BY_ID.get(body.provider, {}).get("category") != "itsm":
        raise HTTPException(400, "Not an ITSM tool")
    row = db.scalars(select(PmoTool).where(PmoTool.pmo_id == pmo_id, PmoTool.kind == "ITSM")).first()
    if not body.provider:
        if row:
            db.delete(row)
    else:
        row = row or PmoTool(pmo_id=pmo_id, kind="ITSM", provider=body.provider)
        row.provider, row.settings = body.provider, body.settings
        db.add(row)
    audit(db, access.user, "integration.pmo_itsm", "pmo", pmo_id, provider=body.provider)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ Microsoft Teams
def _public_base(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", "localhost:8000"))
    return f"{proto}://{host}"


@router.get("/teams/status")
def teams_status(request: Request, _: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    row = _row(db, "m365")
    v = runtime.values(row) if row else {}
    since = dt.datetime.now() - dt.timedelta(days=7)
    events = list(db.scalars(select(AuditLog).where(AuditLog.action.like("teams.%")).order_by(AuditLog.at.desc()).limit(50)))
    week = [e for e in events if e.at >= since]
    base = _public_base(request)
    steps = [
        {"key": "app", "label": "Entra ID app registered (Graph)", "done": bool(v.get("tenant_id") and v.get("client_id") and v.get("client_secret"))},
        {"key": "bot", "label": "Azure Bot created (App ID + password saved)", "done": bool(v.get("bot_app_id") and v.get("bot_app_password"))},
        {"key": "https", "label": "API reachable over public HTTPS", "done": base.startswith("https://") and "localhost" not in base},
        {"key": "traffic", "label": "Teams has sent the bot a message", "done": any(e.action == "teams.inbound" for e in events)},
    ]
    return {"enabled": bool(row and row.enabled), "bot_app_id": v.get("bot_app_id", ""),
            "messaging_endpoint": f"{base}/api/teams/messages", "steps": steps,
            "stats": {"messages_7d": sum(e.action == "teams.inbound" for e in week),
                      "errors_7d": sum(e.action == "teams.error" for e in week),
                      "unknown_users_7d": sum(e.action == "teams.unknown_user" for e in week),
                      "users_7d": len({(e.detail or {}).get("who") for e in week if e.action == "teams.inbound"})},
            "events": [{"at": e.at.isoformat(timespec="seconds"), "action": e.action, **(e.detail or {})} for e in events[:25]],
            "last_test": row.last_test if row else {}}


def _icon(size: int, outline: bool) -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0) if outline else (91, 92, 255, 255))
    d = ImageDraw.Draw(img)
    c, r = size / 2, size * 0.3
    fill = (255, 255, 255, 255)
    if outline:
        d.ellipse([c - r, c - r, c + r, c + r], outline=fill, width=max(2, size // 16))
    else:
        d.ellipse([c - r, c - r, c + r, c + r], fill=fill)
        d.ellipse([c - r * .45, c - r * .45, c + r * .45, c + r * .45], fill=(91, 92, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@router.get("/teams/package")
def teams_package(request: Request, access: AccessContext = Depends(super_admin), db: Session = Depends(get_db)):
    """Teams app package (manifest + icons) to sideload in Teams or upload to the Teams admin centre."""
    row = _row(db, "m365")
    v = runtime.values(row) if row else {}
    bot_id = v.get("bot_app_id")
    if not bot_id:
        raise HTTPException(400, "Save the Teams bot App ID under Microsoft 365 first")
    host = _public_base(request).split("://", 1)[1].split(":")[0]
    manifest = {
        "$schema": "https://developer.microsoft.com/json-schemas/teams/v1.17/MicrosoftTeams.schema.json",
        "manifestVersion": "1.17", "version": "1.0.0", "id": bot_id,
        "developer": {"name": "PMO Command", "websiteUrl": f"https://{host}", "privacyUrl": f"https://{host}",
                      "termsOfUseUrl": f"https://{host}"},
        "name": {"short": "PMO Bot", "full": "PMO Command assistant"},
        "description": {"short": "Your agentic PMO: status, RAID, resources, decks and compliance.",
                        "full": "Ask for project status, raise resource requests, schedule meetings, generate decks "
                                "from your PMO templates and check compliance. Actions need your approval."},
        "icons": {"color": "color.png", "outline": "outline.png"}, "accentColor": "#5B5CFF",
        "bots": [{"botId": bot_id, "scopes": ["personal", "team", "groupChat"], "supportsFiles": False,
                  "isNotificationOnly": False,
                  "commandLists": [{"scopes": ["personal", "team", "groupChat"], "commands": [
                      {"title": "status", "description": "Status of a project, e.g. status Patient Portal 2.0"},
                      {"title": "portfolio", "description": "Portfolio health summary"},
                      {"title": "bench", "description": "Who is on the bench"},
                      {"title": "deck", "description": "Generate the status deck for a project"},
                      {"title": "demo", "description": "Let the bot introduce itself"}]}]}],
        "permissions": ["identity", "messageTeamMembers"], "validDomains": [host],
        "webApplicationInfo": {"id": v.get("client_id") or bot_id, "resource": f"api://{host}/{v.get('client_id') or bot_id}"},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
        z.writestr("color.png", _icon(192, False))
        z.writestr("outline.png", _icon(32, True))
    audit(db, access.user, "teams.package", "integration", None, host=host)
    db.commit()
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="pmo-bot-teams-app.zip"'})


def _404():
    raise HTTPException(404, "Unknown connector")
