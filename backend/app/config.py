"""Central configuration. Every value can be overridden with an environment variable."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _runtime(storage: Path) -> dict:
    import json
    f = storage / "runtime.json"
    try:
        return json.loads(f.read_text()) if f.exists() else {}
    except ValueError:
        return {}


class Settings:
    APP_NAME: str = os.getenv("PMO_APP_NAME", "PMO Command")
    STORAGE_DIR: Path = Path(os.getenv("PMO_STORAGE_DIR", str(BASE_DIR / "storage")))
    # env var wins; otherwise a URL saved from Admin > Integrations (storage/runtime.json); otherwise SQLite
    DATABASE_URL: str = os.getenv("PMO_DATABASE_URL") or _runtime(STORAGE_DIR).get("database_url") \
        or f"sqlite:///{BASE_DIR / 'pmo.db'}"
    JWT_SECRET: str = os.getenv("PMO_JWT_SECRET", "dev-only-secret-change-me-in-production-0123456789")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("PMO_JWT_EXPIRE_MINUTES", "720"))
    CORS_ORIGINS: list[str] = os.getenv(
        "PMO_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")

    # LLM (agentic orchestrator). Without credentials the bot falls back to a
    # deterministic intent router so the app still runs locally.
    LLM_ENABLED: bool = os.getenv("PMO_LLM_ENABLED", "auto") != "off"
    LLM_MODEL: str = os.getenv("PMO_LLM_MODEL", "claude-opus-5-5")
    LLM_EFFORT: str = os.getenv("PMO_LLM_EFFORT", "medium")

    # Integration mode: "mock" uses seeded demo data; "live" uses real adapters
    INTEGRATION_MODE: str = os.getenv("PMO_INTEGRATION_MODE", "mock")
    GRAPH_TENANT_ID: str = os.getenv("GRAPH_TENANT_ID", "")
    GRAPH_CLIENT_ID: str = os.getenv("GRAPH_CLIENT_ID", "")
    GRAPH_CLIENT_SECRET: str = os.getenv("GRAPH_CLIENT_SECRET", "")
    JIRA_BASE_URL: str = os.getenv("JIRA_BASE_URL", "")
    JIRA_TOKEN: str = os.getenv("JIRA_TOKEN", "")
    TRANSLATOR_KEY: str = os.getenv("AZURE_TRANSLATOR_KEY", "")
    TRANSLATOR_REGION: str = os.getenv("AZURE_TRANSLATOR_REGION", "")

    # Convert generated Office files to PDF with LibreOffice when available
    SOFFICE_BIN: str = os.getenv("PMO_SOFFICE_BIN", "soffice")

    MAX_UPLOAD_MB: int = int(os.getenv("PMO_MAX_UPLOAD_MB", "50"))


settings = Settings()
for sub in ("templates", "sops", "generated", "uploads"):
    (settings.STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)
