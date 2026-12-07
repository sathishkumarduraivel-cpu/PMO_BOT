"""Document generation service used by the API and by the bot."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PMO, GeneratedDocument, Project, Template, User
from .templating import service
from .templating.context import build_context


def pick_template(db: Session, pmo: PMO, purpose: str, fmt: str) -> Optional[Template]:
    """Nearest template for (purpose, format): this PMO first, then up the hierarchy (if inheritable)."""
    cur: Optional[PMO] = pmo
    first = True
    while cur is not None:
        q = select(Template).where(Template.pmo_id == cur.id, Template.file_format == fmt)
        cands = list(db.scalars(q))
        if not first:
            cands = [t for t in cands if t.inherit_to_children]
        exact = [t for t in cands if t.purpose == purpose]
        pool = exact or [t for t in cands if t.purpose in ("STATUS_REPORT", "CUSTOM")]
        if pool:
            pool.sort(key=lambda t: (not t.is_default, -t.version))
            return pool[0]
        cur, first = cur.parent, False
    return None


def generate_for(db: Session, user: User, *, pmo: Optional[PMO] = None, project: Optional[Project] = None,
                 purpose: str = "STATUS_REPORT", fmt: str = "pptx", template_id: Optional[int] = None,
                 output_format: Optional[str] = None, mode: str = "auto", allowed_pmo_ids: Optional[set] = None,
                 extra: Optional[dict] = None) -> GeneratedDocument:
    scope_pmo = project.pmo if project else pmo
    tpl = db.get(Template, template_id) if template_id else pick_template(db, scope_pmo, purpose, fmt)
    if tpl is None:
        raise LookupError(f"No {fmt.upper()} template available for {scope_pmo.name}. Upload one first.")
    ctx = build_context(db, pmo=None if project else pmo, project=project, prepared_by=user.full_name,
                        allowed_pmo_ids=allowed_pmo_ids, extra=extra)
    subject = project.code if project else scope_pmo.code
    path, report = service.generate(tpl.file_path, tpl.file_format, ctx, purpose=purpose, mode=mode,
                                    mapping=tpl.mapping or None, output_format=output_format,
                                    brand=scope_pmo.brand_color, filename_stem=f"{subject}_{purpose.lower()}")
    report["template"] = {"id": tpl.id, "name": tpl.name, "pmo": tpl.pmo.name}
    doc = GeneratedDocument(template_id=tpl.id, pmo_id=scope_pmo.id, project_id=project.id if project else None,
                            file_format=path.rsplit(".", 1)[-1], file_path=path,
                            title=f"{project.name if project else scope_pmo.name} – {purpose.replace('_', ' ').title()}",
                            report=report, created_by=user.id)
    db.add(doc)
    db.flush()
    return doc
