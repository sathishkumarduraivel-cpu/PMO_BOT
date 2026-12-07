"""Templates & document generation, SOP/SOW knowledge, compliance."""
from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import compliance as C
from .. import knowledge as K
from ..agents.subagents import sow_drift
from ..auth import audit, get_access
from ..config import settings
from ..db import get_db
from ..documents import generate_for
from ..models import (PMO, SOP, ComplianceControl, ComplianceFramework, GeneratedDocument, Milestone, Project,
                      ProjectControl, RaidItem, Template)
from ..rbac import AccessContext, require
from ..templating import service
from ..templating.context import TOKEN_CATALOG
from ..templating.pptx_engine import ROLES

router = APIRouter(prefix="/api")

PURPOSES = ["STATUS_REPORT", "STEERCO", "EXEC_DASHBOARD", "SPRINT_REVIEW", "READINESS_REVIEW", "RCA", "RELEASE_NOTES",
            "CAPACITY_FORECAST", "ROADMAP", "MOM", "RRF", "TRACKER", "CUSTOM"]


def _save_upload(f: UploadFile, sub: str, allowed: set[str]) -> tuple[str, str]:
    ext = Path(f.filename or "").suffix.lower().lstrip(".")
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type .{ext}; allowed: {', '.join(sorted(allowed))}")
    dst = settings.STORAGE_DIR / sub / f"{uuid.uuid4().hex}.{ext}"
    with dst.open("wb") as out:
        size = 0
        while chunk := f.file.read(1 << 20):
            size += len(chunk)
            if size > settings.MAX_UPLOAD_MB * (1 << 20):
                dst.unlink(missing_ok=True)
                raise HTTPException(413, "File too large")
            out.write(chunk)
    return str(dst), ext


# ===================================================================== templates
def template_out(t: Template, inherited: bool = False) -> dict:
    return {"id": t.id, "pmo_id": t.pmo_id, "pmo": t.pmo.name, "name": t.name, "purpose": t.purpose,
            "file_format": t.file_format, "original_filename": t.original_filename, "version": t.version,
            "is_default": t.is_default, "inherit_to_children": t.inherit_to_children, "inherited": inherited,
            "suggested_mode": (t.manifest or {}).get("suggested_mode"), "tokens": len((t.manifest or {}).get("tokens", [])),
            "slides": len((t.manifest or {}).get("slides", [])), "created_at": t.created_at.isoformat()}


@router.get("/catalog/template-meta")
def template_meta(_: AccessContext = Depends(get_access)):
    return {"purposes": PURPOSES, "roles": ROLES, "tokens": TOKEN_CATALOG, "formats": sorted(service.SUPPORTED)}


@router.get("/pmos/{pmo_id}/templates")
def list_templates(pmo_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "template.view", pmo_id)
    pmo = db.get(PMO, pmo_id)
    out, cur, first = [], pmo, True
    while cur is not None:
        for t in db.scalars(select(Template).where(Template.pmo_id == cur.id).order_by(Template.created_at.desc())):
            if first or t.inherit_to_children:
                out.append(template_out(t, inherited=not first))
        cur, first = cur.parent, False
    return out


@router.post("/pmos/{pmo_id}/templates")
def upload_template(pmo_id: int, file: UploadFile = File(...), name: str = Form(""), purpose: str = Form("STATUS_REPORT"),
                    is_default: bool = Form(False), inherit_to_children: bool = Form(True),
                    access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "template.manage", pmo_id)
    path, ext = _save_upload(file, "templates", service.SUPPORTED)
    try:
        manifest = service.inspect(path, ext)
    except Exception as exc:  # noqa: BLE001
        Path(path).unlink(missing_ok=True)
        raise HTTPException(400, f"Could not read the template: {exc}")
    prev = [t for t in db.scalars(select(Template).where(Template.pmo_id == pmo_id, Template.purpose == purpose,
                                                         Template.file_format == ext))]
    if is_default:
        for t in prev:
            t.is_default = False
    t = Template(pmo_id=pmo_id, name=name or Path(file.filename).stem, purpose=purpose, file_format=ext, file_path=path,
                 original_filename=file.filename, version=max([x.version for x in prev], default=0) + 1,
                 is_default=is_default or not prev, inherit_to_children=inherit_to_children, manifest=manifest,
                 mapping=manifest.get("default_mapping", {}), uploaded_by=access.user.id)
    db.add(t)
    audit(db, access.user, "template.upload", "template", None, pmo=pmo_id, name=t.name, fmt=ext)
    db.commit()
    return {**template_out(t), "manifest": manifest}


@router.get("/templates/{tid}")
def get_template(tid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.view", t.pmo_id)
    return {**template_out(t), "manifest": t.manifest, "mapping": t.mapping}


@router.get("/templates/{tid}/previews")
def template_previews(tid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.view", t.pmo_id)
    imgs = service.preview_images(t.file_path, f"t{t.id}")
    return {"pages": [f"/api/templates/{t.id}/previews/{i}" for i in range(len(imgs))]}


@router.get("/templates/{tid}/previews/{n}")
def template_preview_img(tid: int, n: int, db: Session = Depends(get_db)):
    # images are non-sensitive thumbnails addressed by id; served without auth so <img> tags work
    t = db.get(Template, tid) or _404()
    imgs = service.preview_images(t.file_path, f"t{t.id}")
    if n >= len(imgs):
        _404()
    return FileResponse(imgs[n], media_type="image/png")


class MappingIn(BaseModel):
    slides: list[dict]


@router.put("/templates/{tid}/mapping")
def set_mapping(tid: int, body: MappingIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.manage", t.pmo_id)
    bad = [s for s in body.slides if s.get("role") not in ROLES + ["skip"]]
    if bad:
        raise HTTPException(400, f"Unknown roles: {bad}")
    t.mapping = {"slides": [s for s in body.slides if s.get("role") != "skip"]}
    db.commit()
    return {"ok": True, "mapping": t.mapping}


class TemplatePatch(BaseModel):
    name: Optional[str] = None
    purpose: Optional[str] = None
    is_default: Optional[bool] = None
    inherit_to_children: Optional[bool] = None


@router.patch("/templates/{tid}")
def patch_template(tid: int, body: TemplatePatch, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.manage", t.pmo_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(t, k, v)
    db.commit()
    return template_out(t)


@router.delete("/templates/{tid}")
def delete_template(tid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.manage", t.pmo_id)
    audit(db, access.user, "template.delete", "template", t.id, name=t.name)
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.get("/templates/{tid}/download")
def download_template(tid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    t = db.get(Template, tid) or _404()
    require(access, "template.view", t.pmo_id)
    return FileResponse(t.file_path, filename=t.original_filename)


@router.get("/starter-templates/{fmt}")
def starter(fmt: str, _: AccessContext = Depends(get_access)):
    d = settings.STORAGE_DIR / "starters"
    files = service.build_starters(d) if not (d / "starter_status_report.pptx").exists() else \
        {"pptx": str(d / "starter_status_report.pptx"), "docx": str(d / "starter_status_report.docx"),
         "xlsx": str(d / "starter_trackers.xlsx"), "pdf": str(d / "starter_letterhead.pdf")}
    if fmt not in files:
        _404()
    return FileResponse(files[fmt], filename=Path(files[fmt]).name)


# ===================================================================== generation
class GenerateIn(BaseModel):
    project_id: Optional[int] = None
    pmo_id: Optional[int] = None
    purpose: str = "STATUS_REPORT"
    format: str = "pptx"
    template_id: Optional[int] = None
    output_format: Optional[str] = None  # "pdf" converts Office output
    mode: str = "auto"                   # auto / tokens / mapped / layouts


@router.post("/documents/generate")
def generate(body: GenerateIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    project = db.get(Project, body.project_id) if body.project_id else None
    pmo = None if project else db.get(PMO, body.pmo_id or 0)
    if not project and not pmo:
        raise HTTPException(400, "project_id or pmo_id required")
    require(access, "document.generate", project.pmo_id if project else pmo.id)
    try:
        doc = generate_for(db, access.user, pmo=pmo, project=project, purpose=body.purpose, fmt=body.format,
                           template_id=body.template_id, output_format=body.output_format, mode=body.mode,
                           allowed_pmo_ids=access.accessible_pmo_ids("project.view"))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    audit(db, access.user, "document.generate", "document", doc.id, purpose=body.purpose, fmt=body.format)
    db.commit()
    return doc_out(doc)


def doc_out(d: GeneratedDocument) -> dict:
    return {"id": d.id, "title": d.title, "file_format": d.file_format, "report": d.report,
            "created_at": d.created_at.isoformat(), "download": f"/api/documents/{d.id}/download",
            "project_id": d.project_id, "pmo_id": d.pmo_id}


@router.get("/documents")
def list_documents(pmo_id: Optional[int] = None, project_id: Optional[int] = None,
                   access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    allowed = access.accessible_pmo_ids("project.view")
    q = select(GeneratedDocument).order_by(GeneratedDocument.created_at.desc()).limit(100)
    docs = [d for d in db.scalars(q) if d.pmo_id in allowed and (pmo_id is None or d.pmo_id == pmo_id)
            and (project_id is None or d.project_id == project_id)]
    return [doc_out(d) for d in docs]


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: int, token: Optional[str] = None, db: Session = Depends(get_db),
                      access: AccessContext = Depends(get_access)):
    d = db.get(GeneratedDocument, doc_id) or _404()
    require(access, "project.view", d.pmo_id)
    ext = Path(d.file_path).suffix
    return FileResponse(d.file_path, filename=f"{d.title.replace('/', '-')}{ext}")


@router.get("/documents/{doc_id}/previews")
def document_previews(doc_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    d = db.get(GeneratedDocument, doc_id) or _404()
    require(access, "project.view", d.pmo_id)
    imgs = service.preview_images(d.file_path, f"d{d.id}")
    return {"pages": [f"/api/documents/{d.id}/previews/{i}" for i in range(len(imgs))]}


@router.get("/documents/{doc_id}/previews/{n}")
def document_preview_img(doc_id: int, n: int, db: Session = Depends(get_db)):
    d = db.get(GeneratedDocument, doc_id) or _404()
    imgs = service.preview_images(d.file_path, f"d{d.id}")
    if n >= len(imgs):
        _404()
    return FileResponse(imgs[n], media_type="image/png")


# ===================================================================== SOP / SOW knowledge
def kdoc_out(s: SOP) -> dict:
    return {"id": s.id, "pmo_id": s.pmo_id, "project_id": s.project_id, "doc_type": s.doc_type, "title": s.title,
            "category": s.category, "version": s.version, "status": s.status, "original_filename": s.original_filename,
            "applied": s.applied, "analysis": s.analysis, "created_at": s.created_at.isoformat(),
            "chars": len(s.extracted_text or "")}


@router.get("/pmos/{pmo_id}/knowledge")
def list_knowledge(pmo_id: int, project_id: Optional[int] = None, access: AccessContext = Depends(get_access),
                   db: Session = Depends(get_db)):
    require(access, "sop.view", pmo_id)
    chain, cur = [], db.get(PMO, pmo_id)
    while cur:
        chain.append(cur.id)
        cur = cur.parent
    q = select(SOP).where(SOP.pmo_id.in_(chain)).order_by(SOP.created_at.desc())
    rows = [s for s in db.scalars(q) if project_id is None or s.project_id in (None, project_id)]
    return [kdoc_out(s) | {"inherited": s.pmo_id != pmo_id} for s in rows]


@router.post("/pmos/{pmo_id}/knowledge")
def upload_knowledge(pmo_id: int, file: UploadFile = File(...), doc_type: str = Form("SOP"), title: str = Form(""),
                     category: str = Form("Governance"), version: str = Form("1.0"),
                     project_id: Optional[int] = Form(None),
                     access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    require(access, "sop.manage" if doc_type != "SOW" else "project.update", pmo_id)
    path, ext = _save_upload(file, "sops", {"pdf", "docx", "pptx", "xlsx", "txt", "md", "csv"})
    text = K.extract_text(path)
    analysis = K.analyse_sow(text) if doc_type == "SOW" else K.analyse_sop(text) if doc_type in ("SOP", "POLICY") else {}
    s = SOP(pmo_id=pmo_id, project_id=project_id, doc_type=doc_type, title=title or Path(file.filename).stem,
            category=category, version=version, file_path=path, original_filename=file.filename, extracted_text=text,
            analysis=analysis, uploaded_by=access.user.id, effective_date=dt.date.today())
    db.add(s)
    db.flush()
    K.index_document(db, source_type="DOC", source_id=s.id, title=f"{doc_type}: {s.title}", text=text, pmo_id=pmo_id,
                     project_id=project_id)
    audit(db, access.user, "knowledge.upload", "sop", s.id, doc_type=doc_type, title=s.title)
    db.commit()
    return kdoc_out(s)


@router.get("/knowledge/{doc_id}")
def get_knowledge(doc_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    s = db.get(SOP, doc_id) or _404()
    require(access, "sop.view", s.pmo_id)
    out = kdoc_out(s)
    out["text_preview"] = (s.extracted_text or "")[:4000]
    if s.doc_type == "SOW" and s.project_id:
        out["drift"] = sow_drift(db.get(Project, s.project_id), s.analysis or {})
    return out


@router.get("/knowledge/{doc_id}/download")
def download_knowledge(doc_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    s = db.get(SOP, doc_id) or _404()
    require(access, "sop.view", s.pmo_id)
    return FileResponse(s.file_path, filename=s.original_filename)


@router.post("/knowledge/{doc_id}/apply")
def apply_sow(doc_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    """Run the project by its SOW: milestones, deliverable actions, assumptions, scope risks, contract dates."""
    s = db.get(SOP, doc_id) or _404()
    if s.doc_type != "SOW" or not s.project_id:
        raise HTTPException(400, "Only a SOW attached to a project can be applied")
    p = db.get(Project, s.project_id)
    require(access, "project.update", p.pmo_id)
    a = s.analysis or {}
    created = {"milestones": 0, "actions": 0, "assumptions": 0, "risks": 0}
    have = {m.name.lower() for m in p.milestones}
    for ms in a.get("milestones", []):
        if ms["name"].lower() in have:
            continue
        d = K.parse_date(ms.get("date") or "") or (dt.date.fromisoformat(ms["date"]) if ms.get("date", "")[:4].isdigit() else None)
        db.add(Milestone(project_id=p.id, name=ms["name"][:200], baseline_date=d, forecast_date=d, owner="SOW"))
        created["milestones"] += 1
    for d in a.get("deliverables", []):
        due = None
        try:
            due = dt.date.fromisoformat(d.get("due") or "")
        except ValueError:
            pass
        db.add(RaidItem(project_id=p.id, kind="ACTION", title=f"Deliverable: {d['name'][:250]}", owner=p.manager.full_name if p.manager else "",
                        due_date=due, severity="MEDIUM"))
        created["actions"] += 1
    for x in a.get("assumptions", [])[:20]:
        db.add(RaidItem(project_id=p.id, kind="ASSUMPTION", title=x[:300], severity="LOW"))
        created["assumptions"] += 1
    for x in a.get("risks", [])[:10]:
        db.add(RaidItem(project_id=p.id, kind="RISK", title=x[:300], probability=3, impact=4, severity="HIGH",
                        owner=p.manager.full_name if p.manager else ""))
        created["risks"] += 1
    for key in ("start_date", "end_date"):
        try:
            v = dt.date.fromisoformat(a.get(key) or "")
            if getattr(p, key) is None:
                setattr(p, key, v)
        except ValueError:
            pass
    s.applied = True
    audit(db, access.user, "sow.apply", "project", p.id, **created)
    db.commit()
    return {"ok": True, "created": created}


@router.delete("/knowledge/{doc_id}")
def delete_knowledge(doc_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    s = db.get(SOP, doc_id) or _404()
    require(access, "sop.manage", s.pmo_id)
    s.status = "RETIRED"
    K.index_document(db, source_type="DOC", source_id=s.id, title="", text="", pmo_id=None, project_id=None)
    db.commit()
    return {"ok": True}


@router.get("/knowledge-search")
def knowledge_search(q: str, project_id: Optional[int] = None, access: AccessContext = Depends(get_access),
                     db: Session = Depends(get_db)):
    return K.search(db, q, pmo_ids=list(access.accessible_pmo_ids("sop.view")), project_id=project_id, k=8)


# ===================================================================== compliance
def fw_out(f: ComplianceFramework, with_controls: bool = False) -> dict:
    d = {"id": f.id, "code": f.code, "name": f.name, "category": f.category, "description": f.description,
         "version": f.version, "is_builtin": f.is_builtin, "pmo_id": f.pmo_id, "controls_count": len(f.controls)}
    if with_controls:
        d["controls"] = [{"id": c.id, "ref": c.ref, "title": c.title, "domain": c.domain, "phase": c.phase,
                          "evidence": c.evidence, "severity": c.severity} for c in f.controls]
    return d


@router.get("/compliance/frameworks")
def frameworks(access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    allowed = access.accessible_pmo_ids()
    return [fw_out(f) for f in db.scalars(select(ComplianceFramework).order_by(ComplianceFramework.is_builtin.desc(),
                                                                               ComplianceFramework.category))
            if f.is_builtin or f.pmo_id in allowed]


@router.get("/compliance/frameworks/{fid}")
def framework(fid: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    f = db.get(ComplianceFramework, fid) or _404()
    if not f.is_builtin:
        require(access, "pmo.view", f.pmo_id)
    return fw_out(f, with_controls=True)


@router.post("/compliance/frameworks")
def upload_framework(file: UploadFile = File(...), name: str = Form(...), code: str = Form(""),
                     category: str = Form("Custom"), description: str = Form(""), pmo_id: int = Form(...),
                     project_id: Optional[int] = Form(None),
                     access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    """Custom compliance: upload a controls sheet (xlsx/csv) or a policy/standard document (pdf/docx).
    Controls are extracted, the text is indexed so the bot answers from it, and it can be applied to projects."""
    require(access, "sop.manage", pmo_id)
    path, ext = _save_upload(file, "sops", {"pdf", "docx", "xlsx", "csv", "txt", "md"})
    text = K.extract_text(path)
    controls = K.extract_controls(path, text)
    if not controls:
        raise HTTPException(422, "No controls found. Use a sheet with columns ref, title, domain, phase, evidence, "
                                 "severity, or a document with numbered 'shall/must' clauses.")
    code = (code or "".join(w[0] for w in name.upper().split())[:8] or "CUSTOM") + f"-{uuid.uuid4().hex[:4].upper()}"
    doc = SOP(pmo_id=pmo_id, project_id=project_id, doc_type="COMPLIANCE", title=name, category=category,
              file_path=path, original_filename=file.filename, extracted_text=text, uploaded_by=access.user.id,
              analysis={"controls": len(controls)})
    db.add(doc)
    db.flush()
    f = ComplianceFramework(code=code, name=name, category=category, description=description or f"Uploaded from {file.filename}",
                            version=dt.date.today().isoformat(), is_builtin=False, pmo_id=pmo_id, source_doc_id=doc.id,
                            created_by=access.user.id)
    for c in controls:
        f.controls.append(ComplianceControl(ref=str(c.get("ref", ""))[:60], title=str(c.get("title", ""))[:300],
                                            domain=str(c.get("domain", ""))[:80],
                                            phase=c.get("phase") if c.get("phase") in C.PHASE_OFFSET else "Execution",
                                            evidence=str(c.get("evidence", "")),
                                            severity=c.get("severity") if c.get("severity") in C.SEV_WEIGHT else "HIGH"))
    db.add(f)
    db.flush()
    K.index_document(db, source_type="FRAMEWORK", source_id=f.id, title=f"Compliance: {name}",
                     text=C.framework_text(f) + "\n" + text, pmo_id=pmo_id, project_id=project_id)
    if project_id:
        C.apply_frameworks(db, db.get(Project, project_id), [f.id])
    audit(db, access.user, "compliance.upload", "framework", f.id, name=name, controls=len(controls))
    db.commit()
    return fw_out(f, with_controls=True)


@router.get("/projects/{project_id}/compliance")
def project_compliance(project_id: int, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404()
    require(access, "project.view", p.pmo_id)
    out = C.project_compliance(db, p.id)
    out["defaults"] = C.default_framework_ids(db, p.category)
    return out


class ApplyIn(BaseModel):
    framework_ids: list[int]
    mandatory: bool = True


@router.post("/projects/{project_id}/compliance")
def apply_compliance(project_id: int, body: ApplyIn, access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    p = db.get(Project, project_id) or _404()
    require(access, "project.update", p.pmo_id)
    n = C.apply_frameworks(db, p, body.framework_ids, body.mandatory)
    audit(db, access.user, "compliance.apply", "project", p.id, frameworks=body.framework_ids)
    db.commit()
    return {"ok": True, "controls_added": n}


@router.patch("/project-controls/{pc_id}")
def update_control(pc_id: int, status: Optional[str] = Form(None), owner: Optional[str] = Form(None),
                   evidence_note: Optional[str] = Form(None), due_date: Optional[str] = Form(None),
                   evidence: Optional[UploadFile] = File(None),
                   access: AccessContext = Depends(get_access), db: Session = Depends(get_db)):
    pc = db.get(ProjectControl, pc_id) or _404()
    proj = db.get(Project, pc.project_id)
    require(access, "project.update", proj.pmo_id)
    if status:
        if status not in C.STATUS_WEIGHT:
            raise HTTPException(400, "Invalid status")
        pc.status = status
    if owner is not None:
        pc.owner = owner
    if evidence_note is not None:
        pc.evidence_note = evidence_note
    if due_date:
        pc.due_date = dt.date.fromisoformat(due_date)
    if evidence is not None and evidence.filename:
        pc.evidence_file, _ = _save_upload(evidence, "uploads", {"pdf", "docx", "xlsx", "png", "jpg", "jpeg", "txt", "csv", "pptx"})
    pc.updated_at = dt.datetime.utcnow()
    audit(db, access.user, "control.update", "project_control", pc.id, status=pc.status)
    db.commit()
    return C.control_row(pc)


def _404():
    raise HTTPException(404, "Not found")
