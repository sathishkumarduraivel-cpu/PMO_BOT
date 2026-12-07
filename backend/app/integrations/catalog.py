"""Connector catalogue shown in Admin > Integrations.

Each field: key, label, secret (stored encrypted, never returned), optional placeholder / help / type.
`env` maps a field to the environment variable / setting the running app reads, so a saved connector takes
effect without a restart (except the database URL, which is read at start-up).
"""
from __future__ import annotations

F = lambda key, label, secret=False, **kw: {"key": key, "label": label, "secret": secret, **kw}  # noqa: E731

CATEGORIES = [
    ("ai", "AI engine", "The language model behind the PMO bot, SOW/SOP analysis and minutes."),
    ("database", "Database", "Where the platform stores PMOs, projects and documents."),
    ("workspace", "Workplace environment", "Mail, calendar, chat and meetings the bot works in. Pick one as primary."),
    ("cloud", "Cloud platform", "Identity, translation, storage and hosting services."),
    ("itsm", "ITSM & work tracking", "Incidents, changes, CAB and delivery tools. Assign one per PMO below."),
    ("reporting", "Reporting", "BI tools that read the PMO dashboards."),
]

PROVIDERS = [
    # ---------------------------------------------------------------- AI
    {"id": "anthropic", "category": "ai", "name": "Claude (Anthropic)", "color": "#D97757", "mono": "AI",
     "fields": [F("api_key", "API key", True, placeholder="sk-ant-…", env="ANTHROPIC_API_KEY"),
                F("model", "Model", placeholder="claude-opus-5-5", env="PMO_LLM_MODEL"),
                F("effort", "Effort", placeholder="medium", type="select", options=["low", "medium", "high"], env="PMO_LLM_EFFORT")],
     "help": "Locally you can also run `ant auth login` instead of storing a key."},
    # ---------------------------------------------------------------- database
    {"id": "database", "category": "database", "name": "Database connection", "color": "#336791", "mono": "DB",
     "fields": [F("engine", "Engine", type="select", options=["PostgreSQL", "SQL Server", "MySQL", "SQLite"]),
                F("url", "Connection URL", True, placeholder="postgresql+psycopg://user:pass@host:5432/pmo")],
     "help": "Saved to storage/runtime.json and used on the next restart. Install the driver (e.g. psycopg, pyodbc) first."},
    # ---------------------------------------------------------------- workplace environments
    {"id": "m365", "category": "workspace", "name": "Microsoft 365 / Teams", "color": "#5059C9", "mono": "M365",
     "fields": [F("tenant_id", "Tenant (directory) ID", env="GRAPH_TENANT_ID"),
                F("client_id", "App (client) ID", env="GRAPH_CLIENT_ID"),
                F("client_secret", "Client secret", True, env="GRAPH_CLIENT_SECRET"),
                F("bot_app_id", "Teams bot App ID", help="Azure Bot resource > Configuration > Microsoft App ID"),
                F("bot_app_password", "Teams bot password", True),
                F("sender_mailbox", "Sender mailbox", placeholder="pmo-bot@contoso.com")],
     "help": "Graph application permissions: Calendars.ReadWrite, OnlineMeetings.ReadWrite.All, Mail.Send, "
             "OnlineMeetingTranscript.Read.All, ChannelMessage.Send, User.Read.All (admin consent)."},
    {"id": "google_workspace", "category": "workspace", "name": "Google Workspace", "color": "#4285F4", "mono": "GW",
     "fields": [F("admin_email", "Delegated admin email"), F("customer_id", "Customer ID", placeholder="my_customer"),
                F("service_account_json", "Service account JSON", True, type="textarea"),
                F("chat_webhook", "Google Chat webhook URL", True)],
     "help": "Enable domain-wide delegation for Calendar, Gmail send and Chat scopes."},
    {"id": "zoho_workplace", "category": "workspace", "name": "Zoho Workplace", "color": "#E42527", "mono": "ZO",
     "fields": [F("data_center", "Data centre", type="select", options=["com", "eu", "in", "com.au", "jp"]),
                F("client_id", "Client ID"), F("client_secret", "Client secret", True),
                F("refresh_token", "Refresh token", True), F("cliq_bot", "Cliq bot unique name")]},
    {"id": "slack", "category": "workspace", "name": "Slack", "color": "#4A154B", "mono": "SL",
     "fields": [F("bot_token", "Bot token", True, placeholder="xoxb-…"), F("signing_secret", "Signing secret", True),
                F("default_channel", "Default channel", placeholder="#pmo-updates")]},
    {"id": "webex", "category": "workspace", "name": "Webex", "color": "#07C1E4", "mono": "WX",
     "fields": [F("bot_token", "Bot access token", True), F("default_room", "Default space ID")]},
    # ---------------------------------------------------------------- cloud
    {"id": "azure", "category": "cloud", "name": "Microsoft Azure", "color": "#0078D4", "mono": "AZ",
     "fields": [F("tenant_id", "Tenant ID"), F("subscription_id", "Subscription ID"),
                F("client_id", "Service principal client ID"), F("client_secret", "Client secret", True),
                F("translator_key", "AI Translator key", True, env="AZURE_TRANSLATOR_KEY"),
                F("translator_region", "Translator region", placeholder="centralindia", env="AZURE_TRANSLATOR_REGION"),
                F("storage_connection", "Blob storage connection string", True),
                F("key_vault_url", "Key Vault URL", placeholder="https://<name>.vault.azure.net/")]},
    {"id": "gcp", "category": "cloud", "name": "Google Cloud", "color": "#34A853", "mono": "GCP",
     "fields": [F("project_id", "Project ID"), F("region", "Region", placeholder="asia-south1"),
                F("service_account_json", "Service account JSON", True, type="textarea"),
                F("bucket", "Storage bucket")]},
    {"id": "aws", "category": "cloud", "name": "Amazon Web Services", "color": "#FF9900", "mono": "AWS",
     "fields": [F("region", "Region", placeholder="ap-south-1"), F("access_key_id", "Access key ID"),
                F("secret_access_key", "Secret access key", True), F("s3_bucket", "S3 bucket")]},
    {"id": "oci", "category": "cloud", "name": "Oracle Cloud", "color": "#C74634", "mono": "OCI",
     "fields": [F("tenancy_ocid", "Tenancy OCID"), F("user_ocid", "User OCID"), F("fingerprint", "Key fingerprint"),
                F("private_key", "Private key (PEM)", True, type="textarea"), F("region", "Region")]},
    # ---------------------------------------------------------------- ITSM & work tracking
    {"id": "servicenow", "category": "itsm", "name": "ServiceNow", "color": "#62D84E", "mono": "SN",
     "fields": [F("instance_url", "Instance URL", placeholder="https://<instance>.service-now.com"),
                F("username", "Integration user"), F("password", "Password / token", True)]},
    {"id": "jira", "category": "itsm", "name": "Jira Software / Service Management", "color": "#2684FF", "mono": "JR",
     "fields": [F("base_url", "Site URL", placeholder="https://<site>.atlassian.net", env="JIRA_BASE_URL"),
                F("email", "Account email"), F("api_token", "API token", True, env="JIRA_TOKEN")]},
    {"id": "azure_devops", "category": "itsm", "name": "Azure DevOps", "color": "#0078D7", "mono": "ADO",
     "fields": [F("org_url", "Organisation URL", placeholder="https://dev.azure.com/<org>"),
                F("pat", "Personal access token", True)]},
    {"id": "bmc_helix", "category": "itsm", "name": "BMC Helix ITSM", "color": "#FE5000", "mono": "BMC",
     "fields": [F("base_url", "Server URL"), F("username", "Username"), F("password", "Password", True)]},
    {"id": "freshservice", "category": "itsm", "name": "Freshservice", "color": "#09A65A", "mono": "FS",
     "fields": [F("domain", "Domain", placeholder="<company>.freshservice.com"), F("api_key", "API key", True)]},
    {"id": "zendesk", "category": "itsm", "name": "Zendesk", "color": "#03363D", "mono": "ZD",
     "fields": [F("subdomain", "Subdomain"), F("email", "Agent email"), F("api_token", "API token", True)]},
    {"id": "manageengine", "category": "itsm", "name": "ManageEngine ServiceDesk Plus", "color": "#D32F2F", "mono": "ME",
     "fields": [F("base_url", "Server URL"), F("technician_key", "Technician key / OAuth token", True)]},
    {"id": "ivanti", "category": "itsm", "name": "Ivanti Neurons for ITSM", "color": "#C8102E", "mono": "IV",
     "fields": [F("base_url", "Tenant URL"), F("api_key", "REST API key", True)]},
    {"id": "topdesk", "category": "itsm", "name": "TOPdesk", "color": "#00A1A1", "mono": "TD",
     "fields": [F("base_url", "Tenant URL"), F("username", "Operator login"), F("app_password", "Application password", True)]},
    {"id": "zoho_desk", "category": "itsm", "name": "Zoho Desk / ServiceDesk", "color": "#F0483E", "mono": "ZD",
     "fields": [F("org_id", "Org ID"), F("client_id", "Client ID"), F("client_secret", "Client secret", True),
                F("refresh_token", "Refresh token", True)]},
    # ---------------------------------------------------------------- reporting
    {"id": "power_bi", "category": "reporting", "name": "Power BI", "color": "#F2C811", "mono": "BI",
     "fields": [F("workspace_id", "Workspace ID"), F("client_id", "Client ID"), F("client_secret", "Client secret", True)]},
    {"id": "tableau", "category": "reporting", "name": "Tableau", "color": "#E97627", "mono": "TB",
     "fields": [F("server_url", "Server URL"), F("site", "Site"), F("pat_name", "PAT name"), F("pat_secret", "PAT secret", True)]},
    {"id": "looker_studio", "category": "reporting", "name": "Looker Studio", "color": "#4285F4", "mono": "LS",
     "fields": [F("api_token", "Read-only API token for the connector", True)]},
]

BY_ID = {p["id"]: p for p in PROVIDERS}
