"""Domain model for the centralized PMO.

Hierarchy:  EPMO (root) -> domain PMOs (Infrastructure / Development) ->
account, project or team PMOs.  Any PMO can own projects, templates, SOPs
and members.  Access to a PMO cascades to all PMOs below it.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- identity
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    global_role: Mapped[str] = mapped_column(String(40), default="TEAM_MEMBER")
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)

    memberships: Mapped[list["PMOMembership"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class PMOMembership(Base):
    """Scoped role: a user holds `role` inside `pmo` and every PMO beneath it."""
    __tablename__ = "pmo_memberships"
    __table_args__ = (UniqueConstraint("user_id", "pmo_id", name="uq_member"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(40))
    user: Mapped[User] = relationship(back_populates="memberships")
    pmo: Mapped["PMO"] = relationship(back_populates="memberships")


# ---------------------------------------------------------------- PMO tree
class PMO(Base):
    __tablename__ = "pmos"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40), unique=True)
    # EPMO | INFRA | DEV | ACCOUNT | PROJECT | TEAM
    pmo_type: Mapped[str] = mapped_column(String(20))
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pmos.id"), nullable=True)
    business_unit: Mapped[str] = mapped_column(String(120), default="")
    account_name: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    methodology: Mapped[str] = mapped_column(String(40), default="Hybrid")  # Agile / SAFe / Waterfall / ITIL / Hybrid
    reporting_cadence: Mapped[str] = mapped_column(String(40), default="Weekly")
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")  # ACTIVE / ARCHIVED
    brand_color: Mapped[str] = mapped_column(String(10), default="#1F3B57")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)

    parent: Mapped[Optional["PMO"]] = relationship(remote_side=[id], back_populates="children")
    children: Mapped[list["PMO"]] = relationship(back_populates="parent")
    memberships: Mapped[list[PMOMembership]] = relationship(back_populates="pmo", cascade="all, delete-orphan")
    projects: Mapped[list["Project"]] = relationship(back_populates="pmo")


# ---------------------------------------------------------------- delivery
class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"))
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    project_type: Mapped[str] = mapped_column(String(20), default="DEV")  # INFRA / DEV / BUSINESS (delivery track)
    # industry / domain category chosen in the new-project wizard; drives compliance packs
    category: Mapped[str] = mapped_column(String(30), default="GENERAL")  # HEALTHCARE / FINANCE / SECURITY / ...
    business_unit: Mapped[str] = mapped_column(String(120), default="")
    sponsor: Mapped[str] = mapped_column(String(120), default="")
    manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    phase: Mapped[str] = mapped_column(String(40), default="Execution")
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")  # PROPOSED/ACTIVE/ON_HOLD/CLOSED/CANCELLED
    rag_schedule: Mapped[str] = mapped_column(String(1), default="G")
    rag_budget: Mapped[str] = mapped_column(String(1), default="G")
    rag_scope: Mapped[str] = mapped_column(String(1), default="G")
    rag_resource: Mapped[str] = mapped_column(String(1), default="G")
    rag_override: Mapped[Optional[str]] = mapped_column(String(1), nullable=True)
    percent_complete: Mapped[float] = mapped_column(Float, default=0)
    start_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    budget_capex: Mapped[float] = mapped_column(Float, default=0)
    budget_opex: Mapped[float] = mapped_column(Float, default=0)
    actual_spend: Mapped[float] = mapped_column(Float, default=0)
    forecast_spend: Mapped[float] = mapped_column(Float, default=0)
    expected_benefit: Mapped[float] = mapped_column(Float, default=0)
    realized_benefit: Mapped[float] = mapped_column(Float, default=0)
    strategic_score: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    priority: Mapped[str] = mapped_column(String(10), default="P2")
    summary: Mapped[str] = mapped_column(Text, default="")
    external_refs: Mapped[dict] = mapped_column(JSON, default=dict)  # {"jira": "ERP", "ado": ...}
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)

    pmo: Mapped[PMO] = relationship(back_populates="projects")
    manager: Mapped[Optional[User]] = relationship()
    milestones: Mapped[list["Milestone"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    raid_items: Mapped[list["RaidItem"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    sprints: Mapped[list["Sprint"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    defects: Mapped[list["Defect"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    changes: Mapped[list["ChangeRequest"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    procurements: Mapped[list["ProcurementItem"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    status_updates: Mapped[list["StatusUpdate"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Milestone(Base):
    __tablename__ = "milestones"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    baseline_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    forecast_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    actual_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PLANNED")  # PLANNED / AT_RISK / DONE / MISSED
    owner: Mapped[str] = mapped_column(String(120), default="")
    project: Mapped[Project] = relationship(back_populates="milestones")


class RaidItem(Base):
    """Risks, Assumptions, Issues, Dependencies (+ Decisions/Actions)."""
    __tablename__ = "raid_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))  # RISK / ISSUE / ASSUMPTION / DEPENDENCY / DECISION / ACTION
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    probability: Mapped[int] = mapped_column(Integer, default=3)
    impact: Mapped[int] = mapped_column(Integer, default=3)
    severity: Mapped[str] = mapped_column(String(10), default="MEDIUM")
    owner: Mapped[str] = mapped_column(String(120), default="")
    mitigation: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    project: Mapped[Project] = relationship(back_populates="raid_items")


class Sprint(Base):
    __tablename__ = "sprints"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    start_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    committed_points: Mapped[int] = mapped_column(Integer, default=0)
    completed_points: Mapped[int] = mapped_column(Integer, default=0)
    burndown: Mapped[list] = mapped_column(JSON, default=list)  # remaining points per day
    status: Mapped[str] = mapped_column(String(12), default="CLOSED")
    project: Mapped[Project] = relationship(back_populates="sprints")


class Defect(Base):
    __tablename__ = "defects"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    priority: Mapped[str] = mapped_column(String(4), default="P3")
    status: Mapped[str] = mapped_column(String(20), default="OPEN")
    assignee: Mapped[str] = mapped_column(String(120), default="")
    opened_on: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    resolved_on: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    project: Mapped[Project] = relationship(back_populates="defects")


class ChangeRequest(Base):
    """CAB change records (Infrastructure PMO)."""
    __tablename__ = "change_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    change_type: Mapped[str] = mapped_column(String(20), default="NORMAL")  # STANDARD/NORMAL/EMERGENCY
    risk_level: Mapped[str] = mapped_column(String(10), default="MEDIUM")
    window_start: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    window_end: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    cab_status: Mapped[str] = mapped_column(String(20), default="SUBMITTED")  # SUBMITTED/APPROVED/REJECTED/IMPLEMENTED
    rollback_plan: Mapped[str] = mapped_column(Text, default="")
    business_impact: Mapped[str] = mapped_column(Text, default="")
    project: Mapped[Project] = relationship(back_populates="changes")


class ProcurementItem(Base):
    __tablename__ = "procurement_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    po_number: Mapped[str] = mapped_column(String(40))
    vendor: Mapped[str] = mapped_column(String(120))
    item: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(20), default="RAISED")  # RAISED/APPROVED/SHIPPED/DELIVERED/INSTALLED
    expected_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    project: Mapped[Project] = relationship(back_populates="procurements")


class StatusUpdate(Base):
    __tablename__ = "status_updates"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    period_end: Mapped[dt.date] = mapped_column(Date)
    overall_rag: Mapped[str] = mapped_column(String(1))
    accomplishments: Mapped[str] = mapped_column(Text, default="")
    next_steps: Mapped[str] = mapped_column(Text, default="")
    escalations: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(120), default="")
    project: Mapped[Project] = relationship(back_populates="status_updates")


class ProjectTransfer(Base):
    """Audit trail when a running project moves between business units / PMOs."""
    __tablename__ = "project_transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    from_pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"))
    to_pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"))
    reason: Mapped[str] = mapped_column(Text, default="")
    transferred_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- resources
class Resource(Base):
    __tablename__ = "resources"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), default="")
    role_title: Mapped[str] = mapped_column(String(120))
    grade: Mapped[str] = mapped_column(String(20), default="Senior")
    department: Mapped[str] = mapped_column(String(80), default="Engineering")
    home_pmo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pmos.id"), nullable=True)
    location: Mapped[str] = mapped_column(String(80), default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)
    cost_rate: Mapped[float] = mapped_column(Float, default=0)
    capacity_pct: Mapped[int] = mapped_column(Integer, default=100)
    employment_type: Mapped[str] = mapped_column(String(20), default="EMPLOYEE")  # EMPLOYEE/CONTRACTOR
    allocations: Mapped[list["Allocation"]] = relationship(back_populates="resource", cascade="all, delete-orphan")


class Allocation(Base):
    __tablename__ = "allocations"
    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    percent: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date] = mapped_column(Date)
    billable: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="CONFIRMED")  # SOFT_BLOCK / CONFIRMED / RELEASED
    rrf_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rrfs.id"), nullable=True)
    resource: Mapped[Resource] = relationship(back_populates="allocations")
    project: Mapped[Project] = relationship()


class RRF(Base):
    """Resource Request Form."""
    __tablename__ = "rrfs"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    role_title: Mapped[str] = mapped_column(String(120))
    skills: Mapped[list] = mapped_column(JSON, default=list)
    grade: Mapped[str] = mapped_column(String(20), default="")
    count: Mapped[int] = mapped_column(Integer, default=1)
    percent: Mapped[int] = mapped_column(Integer, default=100)
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date] = mapped_column(Date)
    billable: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[str] = mapped_column(String(4), default="P2")
    justification: Mapped[str] = mapped_column(Text, default="")
    # DRAFT -> SUBMITTED -> MATCHING -> PROPOSED -> APPROVED -> FULFILLED | HIRING | REJECTED | CANCELLED
    status: Mapped[str] = mapped_column(String(20), default="SUBMITTED")
    proposed_resource_id: Mapped[Optional[int]] = mapped_column(ForeignKey("resources.id"), nullable=True)
    decision_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    project: Mapped[Project] = relationship()
    proposed_resource: Mapped[Optional[Resource]] = relationship()


# ---------------------------------------------------------------- meetings
class Meeting(Base):
    __tablename__ = "meetings"
    id: Mapped[int] = mapped_column(primary_key=True)
    pmo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pmos.id"), nullable=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True)
    # CAB / CUTOVER / VENDOR_SYNC / SCRUM_OF_SCRUMS / SPRINT_PLANNING / RETRO / DEFECT_TRIAGE /
    # STEERCO / PORTFOLIO_REVIEW / RESOURCE_SYNC / ONBOARDING / STATUS
    meeting_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    start: Mapped[dt.datetime] = mapped_column(DateTime)
    end: Mapped[dt.datetime] = mapped_column(DateTime)
    attendees: Mapped[list] = mapped_column(JSON, default=list)
    join_url: Mapped[str] = mapped_column(String(400), default="")
    external_id: Mapped[str] = mapped_column(String(200), default="")
    transcript: Mapped[str] = mapped_column(Text, default="")
    minutes: Mapped[dict] = mapped_column(JSON, default=dict)  # {summary, decisions[], actions[]}
    status: Mapped[str] = mapped_column(String(20), default="SCHEDULED")
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)


# ---------------------------------------------------------------- documents
class Template(Base):
    """An uploaded corporate template (pptx/docx/xlsx/pdf) owned by a PMO."""
    __tablename__ = "templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"))
    name: Mapped[str] = mapped_column(String(200))
    # STATUS_REPORT / STEERCO / SPRINT_REVIEW / READINESS_REVIEW / RCA / RELEASE_NOTES /
    # CAPACITY_FORECAST / EXEC_DASHBOARD / ROADMAP / MOM / RRF / TRACKER / CUSTOM
    purpose: Mapped[str] = mapped_column(String(40), default="STATUS_REPORT")
    file_format: Mapped[str] = mapped_column(String(8))  # pptx/docx/xlsx/pdf
    file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(300))
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    inherit_to_children: Mapped[bool] = mapped_column(Boolean, default=True)
    manifest: Mapped[dict] = mapped_column(JSON, default=dict)  # inspection result (layouts, tokens, …)
    mapping: Mapped[dict] = mapped_column(JSON, default=dict)   # optional per-slide role mapping
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    pmo: Mapped[PMO] = relationship()


class SOP(Base):
    """Knowledge documents that drive how a PMO behaves: SOPs, SOWs, contracts,
    compliance policies. The bot retrieves from these and the analysers turn
    them into rules, milestones, deliverables and controls."""
    __tablename__ = "sops"
    id: Mapped[int] = mapped_column(primary_key=True)
    pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"))
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(20), default="SOP")  # SOP / SOW / CONTRACT / POLICY / COMPLIANCE / OTHER
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60), default="Governance")
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(300))
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)  # SOW: scope/deliverables/milestones…; SOP: rules
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    effective_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PUBLISHED")  # DRAFT/PUBLISHED/RETIRED
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class KnowledgeChunk(Base):
    """Retrieval chunks for the bot (SOP / SOW / compliance text)."""
    __tablename__ = "knowledge_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(20))  # DOC / FRAMEWORK
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    pmo_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    project_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    text: Mapped[str] = mapped_column(Text)
    terms: Mapped[dict] = mapped_column(JSON, default=dict)  # term -> frequency


# ---------------------------------------------------------------- compliance
class ComplianceFramework(Base):
    __tablename__ = "compliance_frameworks"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="Security")
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String(40), default="")
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=True)
    pmo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pmos.id"), nullable=True)  # custom: owning PMO
    source_doc_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sops.id"), nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    controls: Mapped[list["ComplianceControl"]] = relationship(back_populates="framework", cascade="all, delete-orphan")


class ComplianceControl(Base):
    __tablename__ = "compliance_controls"
    id: Mapped[int] = mapped_column(primary_key=True)
    framework_id: Mapped[int] = mapped_column(ForeignKey("compliance_frameworks.id", ondelete="CASCADE"))
    ref: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String(80), default="")
    phase: Mapped[str] = mapped_column(String(20), default="Execution")  # Initiation/Planning/Execution/Closure/Continuous
    evidence: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), default="HIGH")
    framework: Mapped[ComplianceFramework] = relationship(back_populates="controls")


class ProjectFramework(Base):
    __tablename__ = "project_frameworks"
    __table_args__ = (UniqueConstraint("project_id", "framework_id", name="uq_proj_fw"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    framework_id: Mapped[int] = mapped_column(ForeignKey("compliance_frameworks.id", ondelete="CASCADE"))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    applied_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    framework: Mapped[ComplianceFramework] = relationship()


class ProjectControl(Base):
    __tablename__ = "project_controls"
    __table_args__ = (UniqueConstraint("project_id", "control_id", name="uq_proj_ctrl"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    control_id: Mapped[int] = mapped_column(ForeignKey("compliance_controls.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="NOT_STARTED")  # NOT_STARTED/IN_PROGRESS/COMPLIANT/NON_COMPLIANT/NA
    owner: Mapped[str] = mapped_column(String(120), default="")
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    evidence_file: Mapped[str] = mapped_column(String(500), default="")
    due_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    control: Mapped[ComplianceControl] = relationship()


class GeneratedDocument(Base):
    __tablename__ = "generated_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[Optional[int]] = mapped_column(ForeignKey("templates.id"), nullable=True)
    pmo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("pmos.id"), nullable=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True)
    file_format: Mapped[str] = mapped_column(String(8))
    file_path: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(300))
    report: Mapped[dict] = mapped_column(JSON, default=dict)  # fill report: tokens used / missing
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- bot & audit
class PendingAction(Base):
    """Bot actions that need a human 'yes' (allocate resource, send mail, book meeting)."""
    __tablename__ = "pending_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING/APPROVED/REJECTED/EXECUTED/FAILED
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    conversation_id: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(60), default="")
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class RoleDef(Base):
    """Editable RBAC matrix. scope = GLOBAL (applies everywhere) or PMO (applies to a PMO subtree)."""
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    label: Mapped[str] = mapped_column(String(80))
    scope: Mapped[str] = mapped_column(String(10))  # GLOBAL / PMO
    description: Mapped[str] = mapped_column(Text, default="")
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)


class IntegrationConfig(Base):
    """Super-admin managed connector settings. Secrets are stored encrypted (see app/secrets.py)."""
    __tablename__ = "integration_configs"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), unique=True)
    category: Mapped[str] = mapped_column(String(30))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict)          # non-secret fields
    secrets_enc: Mapped[str] = mapped_column(Text, default="")        # Fernet token of a JSON dict
    last_test: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now)


class PmoTool(Base):
    """Which external tool a PMO uses for a capability (e.g. kind=ITSM -> servicenow)."""
    __tablename__ = "pmo_tools"
    id: Mapped[int] = mapped_column(primary_key=True)
    pmo_id: Mapped[int] = mapped_column(ForeignKey("pmos.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str] = mapped_column(String(40))
    settings: Mapped[dict] = mapped_column(JSON, default=dict)        # e.g. assignment group, project key
