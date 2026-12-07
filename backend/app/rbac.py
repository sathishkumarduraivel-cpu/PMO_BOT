"""Role-based access control.

Two layers:
* GLOBAL roles (User.global_role) apply across the whole application.
* PMO roles (PMOMembership.role) apply to one PMO *and every PMO beneath it*,
  so an Account PMO lead automatically governs the project and team PMOs
  created under that account.

The permission matrix lives in the `roles` table so admins can tune it from
the UI; DEFAULT_ROLES below is only the seed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PMO, PMOMembership, RoleDef, User

# ------------------------------------------------------------------ catalogue
PERMISSIONS: dict[str, str] = {
    "pmo.view": "View PMOs and their dashboards",
    "pmo.create": "Create sub-PMOs (account / project / team)",
    "pmo.update": "Edit PMO settings",
    "pmo.archive": "Archive a PMO",
    "member.manage": "Add or remove PMO members and assign PMO roles",
    "project.view": "View projects",
    "project.create": "Create projects",
    "project.update": "Update project status, RAID, milestones",
    "project.transfer": "Move a running project to another PMO / business unit",
    "finance.view": "See budgets, spend and benefits",
    "template.view": "View templates",
    "template.manage": "Upload, version and delete templates",
    "document.generate": "Generate PPT / Word / Excel / PDF from templates",
    "sop.view": "Read SOPs",
    "sop.manage": "Upload and retire SOPs",
    "resource.view": "View the resource pool, bench and allocations",
    "resource.manage": "Allocate / release resources",
    "rrf.create": "Raise resource request forms",
    "rrf.approve": "Approve or reject RRFs",
    "meeting.view": "View meetings and minutes",
    "meeting.schedule": "Schedule meetings and let the bot join",
    "dashboard.portfolio": "See the enterprise (EPMO) portfolio dashboard",
    "bot.use": "Chat with the PMO assistant",
    "user.manage": "Create users and assign global roles",
    "rbac.manage": "Edit the role / permission matrix",
    "audit.view": "Read the audit log",
}

ALL = list(PERMISSIONS)
VIEW = ["pmo.view", "project.view", "template.view", "sop.view", "meeting.view", "bot.use"]

DEFAULT_ROLES: list[dict] = [
    # ---------------- global
    {"name": "SUPER_ADMIN", "label": "Super Admin", "scope": "GLOBAL", "permissions": ALL,
     "description": "Platform owner. Full access including the RBAC matrix."},
    {"name": "EPMO_HEAD", "label": "EPMO Head", "scope": "GLOBAL",
     "permissions": [p for p in ALL if p not in ("rbac.manage",)],
     "description": "Runs the enterprise PMO. Governs every sub-PMO, portfolio and resource."},
    {"name": "EXECUTIVE", "label": "Executive / Steering Committee", "scope": "GLOBAL",
     "permissions": VIEW + ["finance.view", "dashboard.portfolio", "resource.view", "document.generate", "rrf.approve"],
     "description": "C-suite and VPs: read everything, approve RRFs, pull decks."},
    {"name": "RESOURCE_MANAGER", "label": "Resource Manager", "scope": "GLOBAL",
     "permissions": VIEW + ["resource.view", "resource.manage", "rrf.create", "rrf.approve", "dashboard.portfolio", "meeting.schedule"],
     "description": "Owns the central resource pool, bench and RRF workflow."},
    {"name": "AUDITOR", "label": "Auditor / QA & Compliance", "scope": "GLOBAL",
     "permissions": VIEW + ["finance.view", "audit.view", "resource.view", "dashboard.portfolio"],
     "description": "Read-only across the portfolio plus the audit trail."},
    {"name": "EMPLOYEE", "label": "Employee", "scope": "GLOBAL", "permissions": ["bot.use"],
     "description": "Default for everyone. Real access comes from PMO memberships."},
    # ---------------- PMO-scoped
    {"name": "PMO_LEAD", "label": "PMO Lead", "scope": "PMO",
     "permissions": ["pmo.view", "pmo.create", "pmo.update", "member.manage", "project.view", "project.create",
                     "project.update", "project.transfer", "finance.view", "template.view", "template.manage",
                     "document.generate", "sop.view", "sop.manage", "resource.view", "rrf.create", "rrf.approve",
                     "meeting.view", "meeting.schedule", "bot.use"],
     "description": "Leads an Infra, Dev, account, project or team PMO and everything under it."},
    {"name": "PMO_ANALYST", "label": "PMO Analyst", "scope": "PMO",
     "permissions": ["pmo.view", "project.view", "project.update", "finance.view", "template.view", "template.manage",
                     "document.generate", "sop.view", "sop.manage", "resource.view", "meeting.view",
                     "meeting.schedule", "bot.use"],
     "description": "Maintains trackers, templates and reports for the PMO."},
    {"name": "PROJECT_MANAGER", "label": "Project Manager", "scope": "PMO",
     "permissions": ["pmo.view", "project.view", "project.create", "project.update", "finance.view", "template.view",
                     "document.generate", "sop.view", "resource.view", "rrf.create", "meeting.view",
                     "meeting.schedule", "bot.use"],
     "description": "Runs delivery for projects in the PMO; raises RRFs."},
    {"name": "SCRUM_MASTER", "label": "Scrum Master / Delivery Lead", "scope": "PMO",
     "permissions": ["pmo.view", "project.view", "project.update", "template.view", "document.generate", "sop.view",
                     "meeting.view", "meeting.schedule", "bot.use"],
     "description": "Sprint hygiene, ceremonies, defect triage."},
    {"name": "TEAM_MEMBER", "label": "Team Member", "scope": "PMO",
     "permissions": ["pmo.view", "project.view", "template.view", "sop.view", "meeting.view", "bot.use"],
     "description": "Engineers, testers, vendors: read their PMO and use the bot."},
    {"name": "STAKEHOLDER", "label": "Client / Stakeholder (read-only)", "scope": "PMO",
     "permissions": ["pmo.view", "project.view", "meeting.view", "bot.use"],
     "description": "Customer or business stakeholder with read access to one account."},
]


# ------------------------------------------------------------------ engine
@dataclass
class AccessContext:
    user: User
    global_perms: set[str]
    # pmo_id -> perms granted directly at that PMO
    scoped: dict[int, set[str]]
    # child -> parent map of the whole tree (cached per request)
    parents: dict[int, Optional[int]]

    def _ancestors(self, pmo_id: int) -> Iterable[int]:
        seen = set()
        cur: Optional[int] = pmo_id
        while cur is not None and cur not in seen:
            seen.add(cur)
            yield cur
            cur = self.parents.get(cur)

    def perms_at(self, pmo_id: Optional[int]) -> set[str]:
        perms = set(self.global_perms)
        if pmo_id is None:
            return perms
        for anc in self._ancestors(pmo_id):
            perms |= self.scoped.get(anc, set())
        return perms

    def can(self, perm: str, pmo_id: Optional[int] = None) -> bool:
        return perm in self.perms_at(pmo_id)

    def accessible_pmo_ids(self, perm: str = "pmo.view") -> set[int]:
        if perm in self.global_perms:
            return set(self.parents)
        return {pid for pid in self.parents if perm in self.perms_at(pid)}

    def all_permissions(self) -> dict:
        return {
            "global": sorted(self.global_perms),
            "by_pmo": {pid: sorted(self.perms_at(pid)) for pid in self.accessible_pmo_ids()},
        }


def role_matrix(db: Session) -> dict[str, set[str]]:
    return {r.name: set(r.permissions or []) for r in db.scalars(select(RoleDef))}


def build_access(db: Session, user: User) -> AccessContext:
    matrix = role_matrix(db)
    parents = {pid: par for pid, par in db.execute(select(PMO.id, PMO.parent_id))}
    scoped: dict[int, set[str]] = {}
    for m in db.scalars(select(PMOMembership).where(PMOMembership.user_id == user.id)):
        scoped.setdefault(m.pmo_id, set()).update(matrix.get(m.role, set()))
    return AccessContext(user=user, global_perms=set(matrix.get(user.global_role, set())), scoped=scoped, parents=parents)


def descendants(db: Session, pmo_id: int) -> list[int]:
    rows = list(db.execute(select(PMO.id, PMO.parent_id)))
    kids: dict[Optional[int], list[int]] = {}
    for pid, par in rows:
        kids.setdefault(par, []).append(pid)
    out, stack = [], [pmo_id]
    while stack:
        cur = stack.pop()
        out.append(cur)
        stack.extend(kids.get(cur, []))
    return out


def require(access: AccessContext, perm: str, pmo_id: Optional[int] = None) -> None:
    if not access.can(perm, pmo_id):
        scope = f" on PMO {pmo_id}" if pmo_id else ""
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission '{perm}'{scope}")
