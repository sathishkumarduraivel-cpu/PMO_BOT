"""Encrypt connector secrets at rest with Fernet.

The key comes from PMO_SECRET_KEY (recommended; any long random string) or falls back to PMO_JWT_SECRET.
Rotating the key makes stored secrets unreadable, so set it once per environment and keep it in a vault.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken

from .config import settings


def _fernet() -> Fernet:
    raw = os.getenv("PMO_SECRET_KEY") or settings.JWT_SECRET
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest()))


def seal(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data).encode()).decode() if data else ""


def unseal(token: str) -> dict:
    if not token:
        return {}
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except (InvalidToken, ValueError):
        return {}


def mask(value: str) -> str:
    if not value:
        return ""
    return "••••" + value[-4:] if len(value) > 8 else "••••"
