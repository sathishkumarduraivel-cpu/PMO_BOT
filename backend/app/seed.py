"""Base data (roles, compliance packs) + optional demo organisation.

Demo users all use password  Demo@123
  admin@pmo.local       Super Admin
  epmo@pmo.local        EPMO Head
  vp@pmo.local          Executive (VP)
  rm@pmo.local          Resource Manager
  auditor@pmo.local     Auditor
  infra.lead@pmo.local  Infrastructure PMO Lead
  dev.lead@pmo.local    Development PMO Lead
  health.pm@pmo.local   Project Manager, Apollo Health account
  bank.pm@pmo.local     Project Manager, Northwind Bank account
  dev@pmo.local         Team member, Patient Portal squad
  client@pmo.local      Client stakeholder (read-only), Apollo Health
"""
from __future__ import annotations

import datetime as dt
import os
import random
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import compliance as C
from . import knowledge as K
from .auth import hash_password
from .config import settings
from .models import (PMO, RRF, SOP, Allocation, ChangeRequest, Defect, Meeting, Milestone, PMOMembership,
                     ProcurementItem, Project, ProjectControl, RaidItem, Resource, RoleDef, Sprint, StatusUpdate, Template,
                     User)
from .rbac import DEFAULT_ROLES
from .templating import service

PASSWORD = "Demo@123"


def ensure_base(db: Session) -> None:
    have = {r.name for r in db.scalars(select(RoleDef))}
    for r in DEFAULT_ROLES:
        if r["name"] not in have:
            db.add(RoleDef(**r))
    db.flush()
    C.seed_builtin(db)
    _index_frameworks(db)
    if not db.scalars(select(User)).first():
        if os.getenv("PMO_SEED_DEMO", "1") == "1":
            seed_demo(db)
        else:
            db.add(User(email="admin@pmo.local", full_name="Platform Admin", global_role="SUPER_ADMIN",
                        password_hash=hash_password(os.getenv("PMO_ADMIN_PASSWORD", PASSWORD))))
            root = PMO(name="Enterprise PMO", code="EPMO", pmo_type="EPMO", description="Business Unit PMO (EPMO)")
            db.add(root)
            db.flush()
            _register_starters(db, root, 1)


def _index_frameworks(db: Session) -> None:
    from .models import ComplianceFramework, KnowledgeChunk
    done = {c.source_id for c in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.source_type == "FRAMEWORK"))}
    for fw in db.scalars(select(ComplianceFramework).where(ComplianceFramework.is_builtin.is_(True))):
        if fw.id not in done:
            K.index_document(db, source_type="FRAMEWORK", source_id=fw.id, title=f"Compliance: {fw.name}",
                             text=C.framework_text(fw), pmo_id=None, project_id=None)


def _register_starters(db: Session, pmo: PMO, uploader: int) -> None:
    files = service.build_starters(settings.STORAGE_DIR / "starters")
    for fmt, purpose, name in (("pptx", "STATUS_REPORT", "EPMO Status Report (tokens)"),
                               ("docx", "STATUS_REPORT", "EPMO Weekly Report (Word)"),
                               ("xlsx", "TRACKER", "EPMO RAID & Portfolio Tracker"),
                               ("pdf", "STATUS_REPORT", "EPMO Letterhead (PDF)")):
        path = service.copy_into_storage(files[fmt], fmt)
        man = service.inspect(path, fmt)
        db.add(Template(pmo_id=pmo.id, name=name, purpose=purpose, file_format=fmt, file_path=path,
                        original_filename=Path(files[fmt]).name, is_default=True, manifest=man,
                        mapping=man.get("default_mapping", {}), uploaded_by=uploader))
    # also serve the token deck for steering-committee / executive purposes
    p = service.copy_into_storage(files["pptx"], "pptx")
    man = service.inspect(p, "pptx")
    db.add(Template(pmo_id=pmo.id, name="EPMO Executive Portfolio Deck", purpose="EXEC_DASHBOARD", file_format="pptx",
                    file_path=p, original_filename="starter_status_report.pptx", is_default=True, manifest=man,
                    uploaded_by=uploader))


def build_branded_sample_deck(path: str, brand="0E7C86", accent="F2994A", org="Apollo Health") -> None:
    """A 'real-world' client deck with its own design and NO tokens: demonstrates mapped mode."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    W, H = prs.slide_width, prs.slide_height
    B, A = RGBColor.from_string(brand), RGBColor.from_string(accent)
    blank = prs.slide_layouts[6]

    def chrome(s, title):
        side = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.35), H)
        side.fill.solid(); side.fill.fore_color.rgb = B; side.line.fill.background()
        t = s.shapes.add_textbox(Inches(0.7), Inches(0.35), Inches(10), Inches(0.8))
        t.text_frame.text = title
        r = t.text_frame.paragraphs[0].runs[0]; r.font.size = Pt(30); r.font.bold = True; r.font.color.rgb = B
        u = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.72), Inches(1.15), Inches(1.2), Inches(0.06))
        u.fill.solid(); u.fill.fore_color.rgb = A; u.line.fill.background()
        logo = s.shapes.add_shape(MSO_SHAPE.OVAL, W - Inches(1.3), Inches(0.35), Inches(0.7), Inches(0.7))
        logo.fill.solid(); logo.fill.fore_color.rgb = A; logo.line.fill.background()
        logo.text_frame.text = org[:1]
        logo.text_frame.paragraphs[0].runs[0].font.bold = True
        f = s.shapes.add_textbox(Inches(0.7), H - Inches(0.5), Inches(8), Inches(0.3))
        f.text_frame.text = f"{org} | Confidential"
        f.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
        f.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x88, 0x88, 0x88)
        return t

    def table(s, cols, rows=2):
        gf = s.shapes.add_table(rows + 1, len(cols), Inches(0.7), Inches(1.6), W - Inches(1.6), Inches(0.42) * (rows + 1))
        for i, c in enumerate(cols):
            cell = gf.table.cell(0, i); cell.text = c
            cell.fill.solid(); cell.fill.fore_color.rgb = B
            for rr in range(1, rows + 1):
                gf.table.cell(rr, i).text = "Sample"
        for row in gf.table.rows:
            for c in row.cells:
                for p in c.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(13)
        return gf

    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = B; bg.line.fill.background()
    band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(5.6), W, Inches(0.12)); band.fill.solid(); band.fill.fore_color.rgb = A; band.line.fill.background()
    t = s.shapes.add_textbox(Inches(0.9), Inches(2.3), Inches(11), Inches(1.2)); t.text_frame.word_wrap = True
    t.text_frame.text = "Programme Name"
    r = t.text_frame.paragraphs[0].runs[0]; r.font.size = Pt(44); r.font.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
    st = s.shapes.add_textbox(Inches(0.9), Inches(3.6), Inches(11), Inches(0.8)); st.text_frame.word_wrap = True
    st.text_frame.text = "Monthly Governance Review | Month YYYY"
    r = st.text_frame.paragraphs[0].runs[0]; r.font.size = Pt(20); r.font.color.rgb = RGBColor(0xDD, 0xF2, 0xF3)

    s = prs.slides.add_slide(blank); chrome(s, "Executive Summary")
    b = s.shapes.add_textbox(Inches(0.7), Inches(1.6), Inches(11.5), Inches(4.5)); b.text_frame.word_wrap = True
    b.text_frame.text = "Key message one"
    p = b.text_frame.add_paragraph(); p.text = "Key message two"
    for p in b.text_frame.paragraphs:
        p.runs[0].font.size = Pt(18)

    s = prs.slides.add_slide(blank); chrome(s, "Programme Health"); table(s, ["Area", "Status", "Commentary"], 3)
    s = prs.slides.add_slide(blank); chrome(s, "Milestone Plan"); table(s, ["Milestone", "Baseline", "Forecast", "Status"], 3)
    s = prs.slides.add_slide(blank); chrome(s, "Risks & Issues"); table(s, ["Type", "Description", "Severity", "Owner"], 3)
    s = prs.slides.add_slide(blank); chrome(s, "Budget & Burn")
    cd = CategoryChartData(); cd.categories = ["Q1", "Q2", "Q3"]; cd.add_series("Budget", (3, 3, 3)); cd.add_series("Actual", (2, 3, 4))
    ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.7), Inches(1.6), Inches(11.5), Inches(5), cd).chart
    for i, col in enumerate((B, A)):
        ch.plots[0].series[i].format.fill.solid(); ch.plots[0].series[i].format.fill.fore_color.rgb = col
    s = prs.slides.add_slide(blank); chrome(s, "Next Steps & Asks")
    b = s.shapes.add_textbox(Inches(0.7), Inches(1.6), Inches(11.5), Inches(4.5)); b.text_frame.word_wrap = True
    b.text_frame.text = "Next step"
    b.text_frame.paragraphs[0].runs[0].font.size = Pt(18)
    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = B; bg.line.fill.background()
    t = s.shapes.add_textbox(Inches(0.9), Inches(3), Inches(11), Inches(1)); t.text_frame.text = "Thank you"
    r = t.text_frame.paragraphs[0].runs[0]; r.font.size = Pt(40); r.font.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
    prs.save(path)


SOP_TEXT = """Development PMO Standard Operating Procedure – Delivery Governance v2.1

1. Purpose
This SOP defines how every project under the Development PMO is governed, reported and escalated.

2. Status reporting
Every project manager must publish a weekly status report by Friday 3 PM using the PMO status report template.
The overall RAG must be Amber if any milestone slips more than 10 days and Red if slippage exceeds 25 days.
A monthly steering committee deck shall be prepared for every project with a budget above $500K.

3. Change control
All production changes must be approved by the Change Advisory Board (CAB) before deployment.
Emergency changes require ECAB approval and a post-implementation review within 5 working days.

4. Risk and issue management
Risks scoring 12 or above must be escalated to the PMO lead within 24 hours.
The RAID log shall be reviewed weekly in the project status meeting.

5. Resourcing
Resource requests must be raised through an RRF at least 15 working days before the start date.
Allocations above 100% are not permitted; the Resource Manager will resolve conflicts in the weekly resource sync.

6. Agile ceremonies
Sprint planning, sprint review and retrospective are required every sprint; the say/do ratio must be reported per sprint.
Defect triage is held daily during UAT; P1 defects must be fixed before go-live sign-off.

7. Escalation
Escalate unresolved blockers older than 5 days to the PMO lead, then to the EPMO head after a further 3 days.
"""

SOW_TEXT = """STATEMENT OF WORK – Patient Portal 2.0
Between Apollo Health Systems (Client) and Contoso Digital Services (Supplier)

Scope of Work
- Design and build a responsive patient portal for appointment booking, lab results and secure messaging
- Integrate with the Epic EHR via FHIR R4 APIs
- Migrate 1.2 million patient accounts from the legacy portal

Out of Scope
- Native mobile applications
- Changes to the EHR configuration

Deliverables
- Solution architecture document due 2026-09-15
- MVP release with appointment booking due 2026-12-15
- Lab results and secure messaging release due 2027-02-28
- Data migration and cutover runbook due 2027-03-10

Milestones
- Discovery complete 2026-08-31
- Architecture sign-off 2026-09-30
- MVP go-live 2026-12-20
- Full go-live 2027-03-31

Acceptance Criteria
- All P1 and P2 defects closed before each release
- Penetration test with no open critical or high findings
- WCAG 2.2 AA conformance for patient-facing pages

Assumptions
- Client provides FHIR sandbox access by 2026-08-15
- Client clinical SMEs available 4 hours per week

Service Levels
- 99.9% availability for the production portal
- P1 incidents responded to within 30 minutes

Payment Terms
- Total contract value USD 1,850,000, invoiced monthly against milestones

Governance
- Weekly status report to the client programme director
- Monthly steering committee with Apollo Health CIO
"""


def seed_demo(db: Session) -> None:
    rnd = random.Random(42)
    today = dt.date.today()
    users = {}
    for key, email, name, role in [
        ("admin", "admin@pmo.local", "Asha Menon", "SUPER_ADMIN"), ("epmo", "epmo@pmo.local", "Vikram Rao", "EPMO_HEAD"),
        ("vp", "vp@pmo.local", "Meera Iyer", "EXECUTIVE"), ("rm", "rm@pmo.local", "Karthik Sundar", "RESOURCE_MANAGER"),
        ("auditor", "auditor@pmo.local", "Grace Thomas", "AUDITOR"), ("infra", "infra.lead@pmo.local", "Rahul Verma", "EMPLOYEE"),
        ("dev", "dev.lead@pmo.local", "Priya Nair", "EMPLOYEE"), ("hpm", "health.pm@pmo.local", "Daniel Joseph", "EMPLOYEE"),
        ("bpm", "bank.pm@pmo.local", "Sara Khan", "EMPLOYEE"), ("eng", "dev@pmo.local", "Arun Kumar", "EMPLOYEE"),
        ("client", "client@pmo.local", "Dr. Lisa Wong", "EMPLOYEE")]:
        u = User(email=email, full_name=name, global_role=role, password_hash=hash_password(PASSWORD),
                 preferred_language="en")
        db.add(u)
        users[key] = u
    db.flush()

    def pmo(name, code, typ, parent=None, **kw):
        p = PMO(name=name, code=code, pmo_type=typ, parent_id=parent.id if parent else None, **kw)
        db.add(p)
        db.flush()
        return p

    epmo = pmo("Enterprise PMO", "EPMO", "EPMO", description="Strategic governance, portfolio management, QA & compliance, "
               "resource allocation & RRF management, executive reporting.", methodology="Hybrid")
    infra = pmo("Infrastructure PMO", "INFRA", "INFRA", epmo, business_unit="IT Infrastructure", methodology="ITIL",
                description="Hardware roll-outs, cloud & server migrations, network upgrades, vendor SLAs, CAB.")
    devp = pmo("Development PMO", "DEV", "DEV", epmo, business_unit="Engineering", methodology="Agile",
               description="Agile & SDLC execution, sprint velocity, defect triage, release management.")
    health = pmo("Apollo Health Account PMO", "APOLLO", "ACCOUNT", devp, business_unit="Healthcare", account_name="Apollo Health",
                 brand_color="#0E7C86", description="Dedicated PMO for the Apollo Health client account.")
    bank = pmo("Northwind Bank Account PMO", "NWB", "ACCOUNT", devp, business_unit="BFSI", account_name="Northwind Bank",
               brand_color="#283593", description="Dedicated PMO for Northwind Bank programmes.")
    dcx = pmo("Data Centre Exit PMO", "DCX", "PROJECT", infra, business_unit="IT Infrastructure",
              description="Project-specific PMO for the data-centre exit and ERP cloud migration.")
    squad = pmo("Patient Portal Squad", "PPS", "TEAM", health, business_unit="Healthcare", account_name="Apollo Health",
                methodology="Agile")

    for u, p, role in [(users["infra"], infra, "PMO_LEAD"), (users["dev"], devp, "PMO_LEAD"),
                       (users["hpm"], health, "PROJECT_MANAGER"), (users["bpm"], bank, "PROJECT_MANAGER"),
                       (users["eng"], squad, "TEAM_MEMBER"), (users["client"], health, "STAKEHOLDER"),
                       (users["epmo"], epmo, "PMO_LEAD"), (users["hpm"], squad, "PMO_LEAD")]:
        db.add(PMOMembership(user_id=u.id, pmo_id=p.id, role=role))

    specs = [
        ("ERP Cloud Migration", "ERP-01", dcx, "INFRA_CLOUD", "INFRA", users["infra"], 0.62, (-260, 120), 2.4e6, 0.6e6, "A",
         dict(rag_schedule="A", rag_budget="A", rag_scope="G", rag_resource="R")),
        ("SD-WAN Network Upgrade", "NET-02", infra, "INFRA_CLOUD", "INFRA", users["infra"], 0.48, (-150, 160), 0.9e6, 0.2e6, "G", {}),
        ("SOC Modernisation", "SOC-03", infra, "SECURITY", "INFRA", users["infra"], 0.35, (-90, 200), 0.7e6, 0.3e6, "A",
         dict(rag_schedule="A")),
        ("Patient Portal 2.0", "PPT-04", squad, "HEALTHCARE", "DEV", users["hpm"], 0.55, (-140, 120), 1.2e6, 0.65e6, "A",
         dict(rag_scope="A", rag_schedule="A")),
        ("EHR Integration Hub", "EHR-05", health, "HEALTHCARE", "DEV", users["hpm"], 0.28, (-60, 240), 0.8e6, 0.2e6, "G", {}),
        ("Payments Gateway Revamp", "PAY-06", bank, "FINANCE", "DEV", users["bpm"], 0.71, (-300, 60), 1.6e6, 0.4e6, "R",
         dict(rag_budget="R", rag_schedule="A")),
        ("Core Banking Open APIs", "CBA-07", bank, "FINANCE", "DEV", users["bpm"], 0.4, (-120, 180), 1.1e6, 0.3e6, "G", {}),
        ("Customer 360 Data Platform", "C360-08", devp, "DATA_AI", "DEV", users["dev"], 0.5, (-180, 150), 0.95e6, 0.35e6, "G", {}),
        ("Mobile App Rewrite", "MOB-09", devp, "SOFTWARE_DEV", "DEV", users["dev"], 0.66, (-200, 90), 0.75e6, 0.15e6, "A",
         dict(rag_resource="A")),
    ]
    projects = []
    for name, code, p, cat, ptype, mgr, pct, (s_off, e_off), capex, opex, rag, rags in specs:
        start, end = today + dt.timedelta(days=s_off), today + dt.timedelta(days=e_off)
        pct = max(0.05, (-s_off) / (e_off - s_off) - (0.12 if rag == "R" else 0.04 if rag == "A" else -0.02))
        budget = capex + opex
        actual = budget * pct * rnd.uniform(0.9, 1.05)
        pr = Project(pmo_id=p.id, code=code, name=name, category=cat, project_type=ptype, business_unit=p.business_unit,
                     sponsor=rnd.choice(["CIO", "CFO", "CTO", "COO", "Chief Digital Officer"]), manager_id=mgr.id,
                     phase="Execution" if pct < 0.8 else "UAT", percent_complete=round(pct * 100, 0), start_date=start,
                     end_date=end, budget_capex=capex, budget_opex=opex, actual_spend=round(actual, -3),
                     forecast_spend=round(budget * (1.14 if rag == 'R' else rnd.uniform(1.01, 1.06) if rag == 'A' else rnd.uniform(0.9, 0.99)), -3), expected_benefit=budget * rnd.uniform(1.5, 3),
                     realized_benefit=budget * rnd.uniform(0, 0.6), strategic_score=rnd.randint(3, 5),
                     priority=rnd.choice(["P1", "P2"]), summary=f"{name} for {p.business_unit or 'the enterprise'}.",
                     external_refs={"jira": code.split("-")[0]}, **{"rag_schedule": "G", "rag_budget": "G", "rag_scope": "G",
                                                                     "rag_resource": "G", **rags})
        db.add(pr)
        db.flush()
        projects.append(pr)
        # milestones
        names = (["Discovery & design", "Landing zone ready", "Wave 1 migration", "Wave 2 cutover", "Decommission DC"]
                 if ptype == "INFRA" else ["Requirements baseline", "Architecture sign-off", "MVP release", "UAT complete", "Go-live"])
        for i, mn in enumerate(names):
            base = start + dt.timedelta(days=int((end - start).days * (i + 1) / (len(names) + 0.5)))
            slip = rnd.choice([0, 0, 5, 12, 20]) if base > today - dt.timedelta(days=30) else rnd.choice([0, 3])
            fc = base + dt.timedelta(days=slip)
            db.add(Milestone(project_id=pr.id, name=mn, baseline_date=base, forecast_date=fc,
                             actual_date=fc if fc < today else None,
                             status="DONE" if fc < today else ("AT_RISK" if slip > 10 else "PLANNED"),
                             owner=rnd.choice(["Rahul V", "Priya N", "Daniel J", "Sara K", "Vendor"])))
        # RAID
        pool = ([("RISK", "Hardware delivery from vendor delayed by 3 weeks", 4, 4), ("RISK", "Cutover window clashes with month-end close", 3, 5),
                 ("ISSUE", "Firewall rules for DR site not approved", 4, 3), ("DEPENDENCY", "Network team to provision ExpressRoute", 3, 4),
                 ("RISK", "Legacy app incompatible with target OS", 2, 4)] if ptype == "INFRA" else
                [("RISK", "Third-party API rate limits may block load testing", 3, 4), ("ISSUE", "UX sign-off pending from client", 4, 3),
                 ("RISK", "Key backend developer rolling off next month", 3, 4), ("DEPENDENCY", "Identity team to deliver SSO by sprint 9", 3, 3),
                 ("RISK", "Open critical pen-test findings before go-live", 2, 5)])
        for kind, title, pb, im in rnd.sample(pool, 4):
            s = pb * im
            db.add(RaidItem(project_id=pr.id, kind=kind, title=title, probability=pb, impact=im,
                            severity="CRITICAL" if s >= 20 else "HIGH" if s >= 12 else "MEDIUM",
                            owner=rnd.choice(["Rahul V", "Priya N", "Daniel J", "Sara K"]),
                            mitigation=rnd.choice(["Escalated to vendor account manager", "Added buffer sprint", "Pair-programming knowledge transfer",
                                                   "Weekly checkpoint with dependency owner", "Fallback plan agreed"]),
                            due_date=today + dt.timedelta(days=rnd.randint(-5, 30))))
        db.add(RaidItem(project_id=pr.id, kind="ACTION", title="Circulate updated RAID log to steering committee",
                        owner=mgr.full_name, due_date=today + dt.timedelta(days=3), severity="LOW"))
        # agile data
        if ptype == "DEV":
            for k in range(6):
                committed = rnd.randint(34, 48)
                done = committed - rnd.randint(0, 10)
                sd = today - dt.timedelta(days=14 * (6 - k))
                bd, rem = [], committed
                for d in range(10):
                    bd.append(rem)
                    rem = max(0, rem - rnd.randint(2, 7))
                db.add(Sprint(project_id=pr.id, name=f"Sprint {k + 11}", start_date=sd, end_date=sd + dt.timedelta(days=13),
                              committed_points=committed, completed_points=done if k < 5 else int(done * 0.6),
                              burndown=bd, status="ACTIVE" if k == 5 else "CLOSED"))
            for k in range(rnd.randint(5, 10)):
                opened = today - dt.timedelta(days=rnd.randint(1, 40))
                resolved = opened + dt.timedelta(days=rnd.randint(1, 8)) if rnd.random() < 0.6 else None
                db.add(Defect(project_id=pr.id, key=f"{code.split('-')[0]}-{300 + k}",
                              title=rnd.choice(["Login fails on Safari", "Timeout on report export", "Wrong currency rounding",
                                                "Appointment slot double-booked", "API returns 500 on empty payload"]),
                              priority=rnd.choice(["P1", "P2", "P2", "P3", "P3"]), status="RESOLVED" if resolved else rnd.choice(["OPEN", "IN_PROGRESS"]),
                              assignee=rnd.choice(["Arun K", "Neha P", "Joseph M"]), opened_on=opened, resolved_on=resolved))
        else:
            for k, (title, risk) in enumerate([("Wave 2 server cutover", "HIGH"), ("Core switch firmware upgrade", "MEDIUM"),
                                               ("DR failover test", "HIGH")]):
                ws = dt.datetime.combine(today + dt.timedelta(days=4 + k * 6), dt.time(22))
                db.add(ChangeRequest(project_id=pr.id, key=f"CHG{40210 + pr.id * 10 + k}", title=title, risk_level=risk,
                                     change_type="NORMAL", window_start=ws, window_end=ws + dt.timedelta(hours=6),
                                     cab_status=rnd.choice(["SUBMITTED", "APPROVED"]), rollback_plan="Restore from snapshot; DNS switch-back",
                                     business_impact="Finance apps unavailable during window"))
            for k, (vendor, item) in enumerate([("Dell", "PowerEdge R760 x12"), ("Cisco", "Catalyst 9500 core switches"),
                                                ("AWS", "Reserved instances (3-yr)")]):
                db.add(ProcurementItem(project_id=pr.id, po_number=f"PO-{88100 + pr.id * 10 + k}", vendor=vendor, item=item,
                                       amount=rnd.randint(40, 300) * 1000, status=rnd.choice(["APPROVED", "SHIPPED", "DELIVERED"]),
                                       expected_date=today + dt.timedelta(days=rnd.randint(-10, 25)), sla_breached=rnd.random() < 0.3))
        db.add(StatusUpdate(project_id=pr.id, period_end=today - dt.timedelta(days=today.weekday() - 4 if today.weekday() >= 4 else today.weekday() + 3),
                            overall_rag=rag, author=mgr.full_name,
                            accomplishments="\n".join(rnd.sample(["Completed sprint goals and demoed to stakeholders",
                                                                  "Closed 14 defects including 2 P1s", "Wave 1 workloads migrated with zero incidents",
                                                                  "Security architecture review approved", "Vendor delivered 8 of 12 servers",
                                                                  "UAT scripts signed off by business"], 3)),
                            next_steps="\n".join(rnd.sample(["Start UAT cycle 2", "Run DR failover rehearsal", "Finalise cutover runbook",
                                                             "Onboard two QA engineers", "Present to steering committee"], 2)),
                            escalations="Need decision on additional budget for licences" if rag != "G" else ""))

    # resources & allocations
    people = [("Arun Kumar", "Senior React Developer", ["React", "TypeScript", "Node"], "Senior", "Engineering"),
              ("Neha Patel", "QA Engineer", ["Selenium", "QA", "API testing"], "Mid", "Quality"),
              ("Joseph Mathew", "Backend Developer", ["Python", "FastAPI", "PostgreSQL"], "Senior", "Engineering"),
              ("Lakshmi R", "Senior React Developer", ["React", "Redux", "Accessibility"], "Senior", "Engineering"),
              ("Imran Ali", "DevOps Engineer", ["Kubernetes", "Terraform", "Azure"], "Lead", "Platform"),
              ("Sneha Das", "Business Analyst", ["Requirements", "BPMN", "Healthcare"], "Mid", "Delivery"),
              ("Ravi Shankar", "Network Engineer", ["Cisco", "SD-WAN", "CCNP"], "Senior", "Infrastructure"),
              ("Anita George", "Cloud Architect", ["Azure", "AWS", "Landing zones"], "Architect", "Infrastructure"),
              ("Kevin Liu", "System Administrator", ["Windows Server", "VMware", "Linux"], "Mid", "Infrastructure"),
              ("Fatima Noor", "Security Analyst", ["SIEM", "Sentinel", "Threat hunting"], "Senior", "Security"),
              ("Tom Becker", "Java Developer", ["Java", "Spring", "Kafka"], "Senior", "Engineering"),
              ("Divya Menon", "QA Automation Engineer", ["Playwright", "QA", "Cypress"], "Senior", "Quality"),
              ("Sanjay Gupta", "Data Engineer", ["Spark", "Databricks", "Python"], "Senior", "Data"),
              ("Emily Clark", "UX Designer", ["Figma", "UX research", "Accessibility"], "Mid", "Design"),
              ("Hari Prasad", "Scrum Master", ["Scrum", "Jira", "SAFe"], "Lead", "Delivery"),
              ("Mohan Raj", "Frontend Developer", ["React", "Angular", "CSS"], "Mid", "Engineering"),
              ("Zara Sheikh", "Data Scientist", ["Python", "ML", "GenAI"], "Senior", "Data"),
              ("Peter Brown", "Project Manager", ["PMP", "Waterfall", "Vendor management"], "Lead", "Delivery"),
              ("Nisha Varma", "QA Engineer", ["Manual testing", "QA", "Healthcare"], "Junior", "Quality"),
              ("Victor Hugo", "Network Engineer", ["Juniper", "Firewalls", "Network"], "Mid", "Infrastructure")]
    res = []
    for name, role, skills, grade, dept in people:
        r = Resource(name=name, email=name.lower().replace(" ", ".").replace("..", ".") + "@pmo.local", role_title=role,
                     grade=grade, department=dept, skills=skills, location=rnd.choice(["Chennai", "Bengaluru", "London", "Dallas"]),
                     cost_rate=rnd.randint(40, 120), capacity_pct=100,
                     home_pmo_id=infra.id if dept in ("Infrastructure", "Security") else devp.id,
                     employment_type="CONTRACTOR" if rnd.random() < 0.15 else "EMPLOYEE")
        if name == "Arun Kumar":
            r.user_id = users["eng"].id
        db.add(r)
        res.append(r)
    db.flush()
    infra_p = [p for p in projects if p.project_type == "INFRA"]
    dev_p = [p for p in projects if p.project_type == "DEV"]
    for r in res:
        if r.name in ("Lakshmi R", "Victor Hugo", "Nisha Varma"):
            continue  # bench
        pool = infra_p if r.department in ("Infrastructure", "Security") else dev_p
        for p in rnd.sample(pool, rnd.choice([1, 1, 2])):
            db.add(Allocation(resource_id=r.id, project_id=p.id, percent=rnd.choice([50, 50, 100]) if True else 100,
                              start_date=today - dt.timedelta(days=rnd.randint(30, 120)),
                              end_date=today + dt.timedelta(days=rnd.choice([12, 25, 60, 120, 200])), billable=rnd.random() < 0.85))
    db.flush()
    pay = next(p for p in projects if p.code == "PAY-06")
    ppt = next(p for p in projects if p.code == "PPT-04")
    db.add(RRF(code=f"RRF-{today:%y}0001", project_id=pay.id, requested_by=users["bpm"].id, role_title="QA Automation Engineer",
               skills=["QA", "Playwright"], grade="Senior", percent=100, start_date=today + dt.timedelta(days=10),
               end_date=today + dt.timedelta(days=100), status="SUBMITTED", justification="Regression backlog before PCI audit"))
    db.add(RRF(code=f"RRF-{today:%y}0002", project_id=ppt.id, requested_by=users["hpm"].id, role_title="Senior React Developer",
               skills=["React", "Accessibility"], grade="Senior", percent=50, start_date=today + dt.timedelta(days=7),
               end_date=today + dt.timedelta(days=97), status="SUBMITTED", justification="WCAG remediation"))

    # compliance packs per project type, with realistic progress
    for p in projects:
        ids = C.default_framework_ids(db, p.category)
        C.apply_frameworks(db, p, ids["required"] + ids["recommended"][:1])
    db.flush()
    for pc in db.scalars(select(ProjectControl)):
        pr = db.get(Project, pc.project_id)
        done_bias = pr.percent_complete / 100
        if pc.due_date and pc.due_date < today:
            pc.status = rnd.choices(["COMPLIANT", "IN_PROGRESS", "NON_COMPLIANT"], [0.7 + done_bias * 0.2, 0.2, 0.1])[0]
        else:
            pc.status = rnd.choices(["NOT_STARTED", "IN_PROGRESS", "COMPLIANT"], [0.5, 0.3, 0.2])[0]
        pc.owner = rnd.choice(["Security Office", "Project Manager", "Privacy Officer", "QA Lead"])

    # meetings
    now = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
    for p, mtype, title, off in [(None, "STEERCO", "Monthly Steering Committee", 3), (ppt, "DEFECT_TRIAGE", "P1 defect triage – Patient Portal", 1),
                                 (projects[0], "CAB", "CAB – Wave 2 cutover", 2), (projects[0], "CUTOVER", "Wave 2 cutover bridge call", 5),
                                 (pay, "SCRUM_OF_SCRUMS", "Scrum of Scrums – Payments", 1), (None, "RESOURCE_SYNC", "Weekly resource allocation sync", 4)]:
        st = now + dt.timedelta(days=off, hours=10 - now.hour)
        db.add(Meeting(pmo_id=p.pmo_id if p else epmo.id, project_id=p.id if p else None, meeting_type=mtype, title=title,
                       start=st, end=st + dt.timedelta(minutes=45), attendees=["epmo@pmo.local"],
                       join_url="https://teams.microsoft.com/l/meetup-join/demo", status="SCHEDULED"))
    past = now - dt.timedelta(days=2)
    db.add(Meeting(pmo_id=ppt.pmo_id, project_id=ppt.id, meeting_type="SPRINT_PLANNING", title="Sprint 16 planning – Patient Portal",
                   start=past, end=past + dt.timedelta(hours=1), attendees=["health.pm@pmo.local", "dev@pmo.local"], status="COMPLETED",
                   minutes={"summary": "Team committed 42 points focused on lab results.", "decisions": ["Defer secure messaging to Sprint 17"],
                            "actions": [{"title": "Confirm FHIR sandbox credentials", "owner": "Daniel J", "due": "Friday"}], "risks": []}))

    # templates
    _register_starters(db, epmo, users["admin"].id)
    deck = settings.STORAGE_DIR / "starters" / "apollo_health_client_deck.pptx"
    build_branded_sample_deck(str(deck))
    path = service.copy_into_storage(str(deck), "pptx")
    man = service.inspect(path, "pptx")
    db.add(Template(pmo_id=health.id, name="Apollo Health Governance Deck (client template)", purpose="STATUS_REPORT",
                    file_format="pptx", file_path=path, original_filename="apollo_health_client_deck.pptx", is_default=True,
                    manifest=man, mapping=man["default_mapping"], uploaded_by=users["hpm"].id))

    # SOP & SOW knowledge
    for title, text, pmo_, proj, dtype in [("Development PMO Delivery Governance SOP", SOP_TEXT, devp, None, "SOP"),
                                           ("Patient Portal 2.0 – Statement of Work", SOW_TEXT, health, ppt, "SOW")]:
        f = settings.STORAGE_DIR / "sops" / f"seed_{dtype.lower()}.txt"
        f.write_text(text)
        analysis = K.analyse_sow(text) if dtype == "SOW" else K.analyse_sop(text)
        s = SOP(pmo_id=pmo_.id, project_id=proj.id if proj else None, doc_type=dtype, title=title, file_path=str(f),
                original_filename=f.name, extracted_text=text, analysis=analysis, uploaded_by=users["dev"].id,
                effective_date=today)
        db.add(s)
        db.flush()
        K.index_document(db, source_type="DOC", source_id=s.id, title=f"{dtype}: {title}", text=text, pmo_id=pmo_.id,
                         project_id=proj.id if proj else None)
    db.flush()
