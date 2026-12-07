# PMO Command: centralised agentic PMO platform

A Python (FastAPI) + React (Vite) application for running an Enterprise PMO and any number of sub-PMOs
(infrastructure, development, account, project and team PMOs), with role-based access everywhere, an
agentic PMO bot, template-driven reporting that fills **your own** PowerPoint / Word / Excel / PDF files,
SOP and SOW governance, and built-in plus custom compliance.

## What's inside

| Area | What it does |
|---|---|
| **PMO hierarchy** | EPMO at the root; create account / project / team / infra / dev PMOs under it when a project starts or moves business unit. Transfer a running project to another PMO (or a brand-new one) with a logged history. |
| **RBAC** | Global roles (Super Admin, EPMO Head, Executive, Resource Manager, Auditor, Employee) plus PMO roles (PMO Lead, PMO Analyst, Project Manager, Scrum Master, Team Member, Stakeholder). PMO roles **cascade** to every sub-PMO. Roles and their 26 permissions are editable in *Users & RBAC*. Every API call, dashboard figure and bot answer is filtered by the caller's access (finance fields are hidden without `finance.view`). |
| **Dashboards** | Enterprise (EPMO) portfolio, every PMO, account cards, project and team views: RAG, health index, budget / burn / benefits, milestones, RAID heat map, velocity and burndown, CAB changes, compliance heat map. |
| **New-project wizard** | Project type (Healthcare, Finance, Security, Software, Infra/Cloud, Data & AI, Government, Retail, General) → existing or new dedicated PMO → required + recommended compliance packs pre-ticked, optional custom compliance upload → details → optional SOW / SOP upload → review. Creates milestones, ceremonies and compliance controls with due dates by phase. |
| **Templates** | Each PMO uploads its own templates; sub-PMOs inherit. PowerPoint works **without any changes to your deck** (see below). Tokens work in all four formats. Starter templates are downloadable from the studio. |
| **SOP & SOW** | Upload per PMO or per project. Claude (or a rule-based fallback) extracts scope, deliverables, milestones, acceptance criteria, assumptions, SLAs, rules, cadences and escalation paths. *Run the project by this SOW* writes milestones, deliverable actions, assumptions and scope risks into the plan; drift between SOW and plan is flagged. All text is indexed so the bot answers from it. |
| **Compliance** | 17 built-in frameworks (HIPAA, HITECH, FDA 21 CFR Part 11, OWASP ASVS/Top 10, PCI DSS, SOX, GLBA, GDPR, DPDP, CCPA, ISO 27001, SOC 2, NIST CSF, NIST 800-53, ITIL change, WCAG, ISO 9001) mapped to project types. Upload your own (controls sheet or policy document) to "train" the bot per project. Controls have owners, due dates, evidence uploads and scores. |
| **Resources & RRF** | Pool, bench, roll-offs, 6-month supply/demand heatmap. PM raises an RRF, the bot ranks candidates (skills, availability, grade, bench), the RM approves, allocation and onboarding mail follow. |
| **Meetings** | Schedule at the next common free slot (Graph), Teams link, then paste or pull the transcript to get minutes, decisions, actions and risks written to RAID and mailed out. |
| **PMO bot** | Floating assistant in the web app and a Teams webhook. Tools: project status, portfolio summary, find resources, bench, raise RRF, schedule meeting, generate document, search SOP/SOW, compliance status, capacity forecast. Anything with side effects waits for **Approve / Reject**. Tamil and Hindi in and out. |

## Quick start

Requirements: Python 3.11+, Node 18+, and optionally LibreOffice (for slide thumbnails and PDF export).

```bash
# 1. API
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install --force-reinstall -r requirements.txt   # exact, tested versions
ant auth login   # or set ANTHROPIC_API_KEY  (optional: without it the bot uses its rule-based router)
uvicorn app.main:app --reload --port 8000

# 2. Web app (second terminal)
cd frontend
npm install
npm run dev          # http://localhost:5173 (proxies /api to :8000)
```

Single process instead: `cd frontend && npm run build`, then the API serves the built app at http://localhost:8000.

If Claude Code warns that its own `/login` is expiring or has ended, run `/login` before using `ant auth login`, otherwise
Claude Code can switch to that sign-in without asking.

### Troubleshooting

* `TypeError: get_logger() takes 1 positional argument` on every request: an older install picked up a mismatched
  OpenTelemetry package. Reinstall with the pinned file (`pip install --force-reinstall -r requirements.txt`).
  FastAPI's built-in telemetry is off by default; set `PMO_OTEL=1` to turn it on.

### Demo logins (password `Demo@123`)

| Email | Persona | What they see |
|---|---|---|
| admin@pmo.local | Super Admin | Everything, RBAC editor |
| epmo@pmo.local | EPMO Head | Whole portfolio, creates PMOs and projects |
| vp@pmo.local | Executive | Portfolio dashboards, read-only |
| rm@pmo.local | Resource Manager | Pool, heatmap, approves RRFs |
| infra.lead@pmo.local / dev.lead@pmo.local | PMO Leads | Their PMO and all sub-PMOs |
| health.pm@pmo.local / bank.pm@pmo.local | Project Managers | Apollo Health / Northwind Bank accounts |
| dev@pmo.local | Team member | Their squad |
| auditor@pmo.local | Auditor | Read-only + audit log |
| client@pmo.local | Client stakeholder | Apollo Health only, no finance |

Set `PMO_SEED_DEMO=0` for an empty platform with just `admin@pmo.local`.

## Template guide (the important part)

Previous attempts failed because they **rebuilt** the deck in code. This engine never does that: it opens
your uploaded file and edits it, so masters, layouts, theme fonts and colours, logos, footers and
animations stay exactly as designed.

### PowerPoint without tokens (recommended start)

1. Upload your existing client deck in *Template studio* or the PMO's *Templates & docs* tab.
2. The engine reads each slide and guesses its role from the title and content: title, agenda, section,
   exec summary, RAG overview, portfolio, milestones, RAID, financials, delivery, changes, procurement,
   resources, next steps, closing. Correct any guess in **Slides & roles** and save.
3. Generate. Each section is a **clone of your sample slide**: its title is replaced, its table is
   resized to the data (header styling kept, long tables continue on copies marked "(cont.)"), its chart
   is re-pointed at new data with your series colours, and its body text gets the bullets. Repeated
   sections (one slide per project) clone the same sample.

### Tokens (all formats, pixel-exact)

Type tokens into text boxes, table cells, Word paragraphs/tables/headers, Excel cells or PDF form fields:

* `{{project.name}}`, `{{project.end_date|date:%d %b %Y}}`, `{{kpi.budget|currency}}`, `{{project.rag|rag}}`
* A table row (PPT/Word/Excel) containing `{{risks[].title}}`, `{{risks[].owner}}`… repeats once per risk.
  The same works for `milestones[]`, `issues[]`, `actions[]`, `decisions[]`, `changes[]`, `team[]`,
  `projects[]`, `rrfs[]`, `defects[]`, `procurement[]`.
* A paragraph that is only `• {{next_steps[]}}` becomes one bullet per item.
* Name a chart shape `chart:budget` (also `rag_mix`, `risk_severity`, `milestones`, `velocity`, `burndown`)
  to have its data replaced; name a picture `image:org_logo` to swap it; name any shape `rag:project.rag`
  to colour it by RAG.
* Slide notes directives: `repeat: projects as p` (one copy per project, use `{{p.name}}`),
  `if: risks`, `unless: escalations`, `role: raid`.
* Filters: `date`, `currency`, `pct`, `num`, `upper`, `lower`, `title`, `rag`, `join`, `default:text`.

The full token catalogue is in *Template studio → Authoring guide*. Download the starter files there to see
working examples in all four formats.

### Word, Excel, PDF

* **Word**: tokens anywhere, including headers/footers and repeating table rows; styles are preserved.
* **Excel**: tokens in cells (numbers stay numeric), repeating rows copy the row's formatting; a sheet
  named with a list (e.g. `RAID`) can be filled as a table. Known limit: formulas *below* an expanded block
  are not shifted by openpyxl, so keep totals above the repeating rows or on another sheet.
* **PDF**: fillable AcroForm fields named like tokens (`project.name`) are filled; otherwise the PDF is
  used as **letterhead** (page 1 = cover, page 2 = continuation) and the report is drawn on top.

Tick *Also convert to PDF* to get a PDF of any Office output (needs LibreOffice).

## Going live

### Claude
`PMO_LLM_ENABLED=auto` uses Claude when credentials are present (`ant auth login` locally, `ANTHROPIC_API_KEY`
on servers) and the rule-based router otherwise. Model `claude-opus-5-5` by default (`PMO_LLM_MODEL`).

### Microsoft Graph (Teams, Outlook, calendars)
Register an Entra ID app, set `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` and
`PMO_INTEGRATION_MODE=live`. Application permissions: `Calendars.ReadWrite`, `OnlineMeetings.ReadWrite.All`
(plus an application access policy), `Mail.Send`, `ChannelMessage.Send` / `Chat.ReadWrite.All` for posts,
`OnlineMeetingTranscript.Read.All` to pull transcripts, `User.Read.All`. Grant admin consent. Least
privilege: scope mailbox access with an application access policy.

### Integrations hub (Super Admin)
*Admin & integrations → Integrations* holds every connector with its own icon: Claude API key, database
connection, workplace environments (Microsoft 365 / Teams, Google Workspace, Zoho Workplace, Slack, Webex, with one
marked primary), cloud platforms (Azure incl. Translator, Google Cloud, AWS, Oracle Cloud), ITSM / work tracking
(ServiceNow, Jira, Azure DevOps, BMC Helix, Freshservice, Zendesk, ManageEngine, Ivanti, TOPdesk, Zoho Desk) and
reporting (Power BI, Tableau, Looker Studio). Secrets are encrypted at rest (set `PMO_SECRET_KEY` to a long random
value in production) and never sent back to the browser. *Test connection* checks the credentials live. Saved values
take effect immediately, except the database URL, which is used on the next restart. *ITSM by PMO* picks a tool
for the EPMO and any sub-PMO; children inherit unless overridden. Only `SUPER_ADMIN` can see or change these.

### Teams bot
*Admin & integrations → Microsoft Teams* shows a setup checklist, the messaging endpoint to paste into the Azure Bot,
live traffic (messages, users, unknown users, errors) and a **Download Teams app** button that builds the
manifest zip for sideloading. Steps: register the Entra app, create an Azure Bot pointing at the endpoint,
expose the API over HTTPS (ngrok or Dev Tunnels for testing), download the package, then in Teams use
Apps → Manage your apps → Upload a custom app.

Create an Azure Bot resource pointing its messaging endpoint at `https://<host>/api/teams/messages`, add the
Teams channel, and package a Teams app manifest with the bot id. The webhook here is simplified; in
production validate the Bot Framework JWT on every request (Bot Framework SDK or `botframework-connector`)
before trusting the activity. Approve/Reject arrive as Adaptive Card actions.

### Jira / Azure DevOps, Power BI
`JIRA_BASE_URL` + `JIRA_TOKEN` switch the work tracker to live Jira (sprints, defects). Power BI can read the
same dashboards through the JSON API (`/api/dashboards/*`) or point directly at the database.

### Production checklist
* `PMO_JWT_SECRET` (32+ random chars), PostgreSQL in `PMO_DATABASE_URL`, `PMO_SEED_DEMO=0`.
* Put the API behind HTTPS; restrict `PMO_CORS_ORIGINS`.
* Replace password login with Entra ID SSO (OIDC) if required; the RBAC model is independent of the login method.
* Mount `PMO_STORAGE_DIR` on persistent storage; back it up with the database.
* Install LibreOffice on the server for previews and PDF export.

## Project layout

```
backend/
  app/
    main.py            FastAPI app, serves frontend/dist
    models.py          SQLAlchemy models
    rbac.py, auth.py   permissions, roles, JWT, audit
    metrics.py         RAG, portfolio, delivery, capacity
    compliance*.py     built-in catalogue, scoring, apply
    knowledge.py       text extraction, BM25 search, SOW/SOP analysers
    documents.py       template selection up the PMO chain
    templating/        pptx / docx / xlsx / pdf engines, tokens, context, conversion
    agents/            Claude orchestrator, sub-agents, LLM client
    integrations/      Graph, Jira, Translator adapters (mock + live)
    routers/           core (PMOs, projects), docs (templates, SOP/SOW, compliance), ops (dashboards, resources, meetings, bot, admin)
    seed.py            demo data
  tests/               pytest: RBAC, templates, wizard, SOW, compliance, bot approvals
frontend/
  src/pages            Dashboard, Hierarchy, PMO, Projects, Project, New project wizard, Accounts,
                       Resources & RRF, Template studio, SOP & SOW, Compliance, Meetings, Admin
  src/components       Layout, Bot, charts, shared panels, UI kit (framer-motion transitions)
```

Run the tests with `cd backend && pytest`.

Compliance control text is a paraphrased project-governance checklist, not the official standards text.
Confirm applicability with your compliance team.
