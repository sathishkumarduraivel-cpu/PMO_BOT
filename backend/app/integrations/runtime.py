"""Apply saved connector settings to the running app, and test connections."""
from __future__ import annotations

import json
import logging
import os

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import IntegrationConfig
from ..secrets_box import unseal
from .catalog import BY_ID

log = logging.getLogger("pmo.integrations")
RUNTIME_FILE = settings.STORAGE_DIR / "runtime.json"
ENV_TO_SETTING = {"PMO_LLM_MODEL": "LLM_MODEL", "PMO_LLM_EFFORT": "LLM_EFFORT", "GRAPH_TENANT_ID": "GRAPH_TENANT_ID",
                  "GRAPH_CLIENT_ID": "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET": "GRAPH_CLIENT_SECRET",
                  "JIRA_BASE_URL": "JIRA_BASE_URL", "JIRA_TOKEN": "JIRA_TOKEN",
                  "AZURE_TRANSLATOR_KEY": "TRANSLATOR_KEY", "AZURE_TRANSLATOR_REGION": "TRANSLATOR_REGION"}


def values(row: IntegrationConfig) -> dict:
    return {**(row.config or {}), **unseal(row.secrets_enc)}


def apply_all(db: Session) -> None:
    """Push enabled connectors into os.environ / settings so adapters pick them up immediately."""
    for row in db.scalars(select(IntegrationConfig).where(IntegrationConfig.enabled.is_(True))):
        spec = BY_ID.get(row.provider)
        if not spec:
            continue
        v = values(row)
        for f in spec["fields"]:
            env, val = f.get("env"), v.get(f["key"])
            if env and val:
                os.environ[env] = str(val)
                if env in ENV_TO_SETTING:
                    setattr(settings, ENV_TO_SETTING[env], str(val))
        if row.provider == "m365" and v.get("client_id"):
            settings.INTEGRATION_MODE = "live"
        if row.provider == "anthropic" and v.get("api_key") and os.getenv("PMO_LLM_ENABLED", "auto") == "off":
            os.environ["PMO_LLM_ENABLED"] = "auto"
    try:
        from ..agents import llm
        llm.client.cache_clear()
    except Exception:  # noqa: BLE001
        pass


def save_database_url(url: str) -> None:
    data = json.loads(RUNTIME_FILE.read_text()) if RUNTIME_FILE.exists() else {}
    data["database_url"] = url
    RUNTIME_FILE.write_text(json.dumps(data, indent=2))
    try:
        os.chmod(RUNTIME_FILE, 0o600)
    except OSError:
        pass


# ------------------------------------------------------------------ connection tests
def _ok(msg: str) -> dict:
    return {"ok": True, "message": msg}


def _fail(msg: str) -> dict:
    return {"ok": False, "message": msg}


def _aad_token(tenant: str, client_id: str, secret: str, scope: str) -> dict:
    r = httpx.post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token", timeout=20,
                   data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret, "scope": scope})
    return _ok("Signed in to Microsoft Entra ID") if r.status_code == 200 else _fail(f"Entra ID said {r.status_code}: {r.text[:200]}")


def test(provider: str, v: dict) -> dict:
    spec = BY_ID[provider]
    missing = [f["label"] for f in spec["fields"] if f["key"] not in ("model", "effort") and not v.get(f["key"])
               and f.get("required", f["secret"] or f["key"] in ("tenant_id", "client_id", "base_url", "instance_url", "url"))]
    try:
        if provider == "anthropic":
            if not v.get("api_key"):
                return _fail("Enter an API key")
            import anthropic
            anthropic.Anthropic(api_key=v["api_key"]).models.list(limit=1)
            return _ok("Claude API key accepted")
        if provider == "database":
            from sqlalchemy import create_engine, text
            eng = create_engine(v.get("url", ""), pool_pre_ping=True)
            with eng.connect() as c:
                c.execute(text("select 1"))
            return _ok("Connected. Restart the API to switch to this database.")
        if provider in ("m365", "azure"):
            if not (v.get("tenant_id") and v.get("client_id") and v.get("client_secret")):
                return _fail("Tenant ID, client ID and secret are required")
            scope = "https://graph.microsoft.com/.default" if provider == "m365" else "https://management.azure.com/.default"
            return _aad_token(v["tenant_id"], v["client_id"], v["client_secret"], scope)
        if provider == "servicenow":
            r = httpx.get(f"{v['instance_url'].rstrip('/')}/api/now/table/sys_user", params={"sysparm_limit": 1},
                          auth=(v.get("username", ""), v.get("password", "")), timeout=20)
        elif provider == "jira":
            r = httpx.get(f"{v['base_url'].rstrip('/')}/rest/api/3/myself", auth=(v.get("email", ""), v.get("api_token", "")), timeout=20)
        elif provider == "azure_devops":
            r = httpx.get(f"{v['org_url'].rstrip('/')}/_apis/projects", params={"api-version": "7.1"}, auth=("", v.get("pat", "")), timeout=20)
        elif provider == "freshservice":
            r = httpx.get(f"https://{v['domain']}/api/v2/agents", params={"per_page": 1}, auth=(v.get("api_key", ""), "X"), timeout=20)
        elif provider == "zendesk":
            r = httpx.get(f"https://{v['subdomain']}.zendesk.com/api/v2/users/me.json", auth=(f"{v.get('email')}/token", v.get("api_token", "")), timeout=20)
        elif provider == "slack":
            r = httpx.post("https://slack.com/api/auth.test", headers={"Authorization": f"Bearer {v.get('bot_token')}"}, timeout=20)
            return _ok("Slack token valid") if r.json().get("ok") else _fail(f"Slack: {r.json().get('error')}")
        elif provider == "webex":
            r = httpx.get("https://webexapis.com/v1/people/me", headers={"Authorization": f"Bearer {v.get('bot_token')}"}, timeout=20)
        elif provider in ("gcp", "google_workspace"):
            sa = json.loads(v.get("service_account_json") or "{}")
            return _ok(f"Service account {sa.get('client_email')} parsed") if sa.get("client_email") else _fail("Paste a valid service account JSON")
        else:
            return _fail("Missing: " + ", ".join(missing)) if missing else _ok("Saved. Live check for this connector runs on first use.")
        return _ok(f"Connected ({r.status_code})") if r.status_code < 300 else _fail(f"{spec['name']} answered {r.status_code}: {r.text[:160]}")
    except KeyError as exc:
        return _fail(f"Missing field {exc}")
    except Exception as exc:  # noqa: BLE001
        return _fail(f"{type(exc).__name__}: {str(exc)[:200]}")
