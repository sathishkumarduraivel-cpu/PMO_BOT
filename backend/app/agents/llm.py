"""Thin wrapper around the Anthropic SDK.

Every caller has a deterministic fallback, so the platform works with the
LLM switched off (PMO_LLM_ENABLED=off) or without credentials.
Credentials: `ant auth login` or ANTHROPIC_API_KEY (set PMO_LLM_ENABLED=on
to force-enable when using an `ant` profile instead of an env var).
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Any, Optional

from ..config import settings

log = logging.getLogger("pmo.llm")
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def available() -> bool:
    flag = os.getenv("PMO_LLM_ENABLED", "auto").lower()
    if flag == "off":
        return False
    if flag == "on":
        return True
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


@lru_cache(maxsize=1)
def client():
    import anthropic
    return anthropic.Anthropic()


def create(**kwargs) -> Any:
    """messages.create with server-side refusal fallback enabled."""
    kwargs.setdefault("model", settings.LLM_MODEL)
    oc = kwargs.setdefault("output_config", {})
    oc.setdefault("effort", settings.LLM_EFFORT)
    return client().beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)


def structured(system: str, user: str, schema: dict, *, max_tokens: int = 8000,
               effort: Optional[str] = None) -> Optional[dict]:
    """Ask for JSON matching `schema`. Returns None when the LLM is unavailable or fails."""
    if not available():
        return None
    try:
        import anthropic
        resp = create(max_tokens=max_tokens, system=system,
                      messages=[{"role": "user", "content": user}],
                      output_config={"effort": effort or settings.LLM_EFFORT,
                                     "format": {"type": "json_schema", "schema": schema}})
        if resp.stop_reason == "refusal":
            log.warning("LLM refused structured request")
            return None
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return json.loads(text) if text else None
    except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.APIStatusError) as exc:
        log.warning("LLM call failed: %s", exc)
        return None
    except (json.JSONDecodeError, StopIteration, Exception) as exc:  # noqa: BLE001 - never break the caller
        log.warning("LLM structured parse failed: %s", exc)
        return None
