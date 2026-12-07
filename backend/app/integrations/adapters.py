"""Integration layer (M365 Graph, Jira / Azure DevOps, Power BI, Translator).

Every adapter has a Mock implementation (default, works offline with the seeded
data) and a Live implementation that calls the real API.  Select with
PMO_INTEGRATION_MODE=live and the matching credentials in the environment.

Graph application permissions the bot's service principal needs:
  Calendars.ReadWrite, OnlineMeetings.ReadWrite.All, Mail.Send,
  OnlineMeetingTranscript.Read.All, Calls.AccessMedia.All (bot joining calls),
  Files.ReadWrite.All, Sites.ReadWrite.All, User.Read.All
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import uuid
from typing import Optional

import httpx

from ..config import settings

log = logging.getLogger("pmo.integrations")
OUTBOX: list[dict] = []  # mock mail / chat log, exposed at /api/admin/outbox


# ------------------------------------------------------------------ Graph
class MockGraph:
    name = "mock"

    def find_slot(self, attendees: list[str], duration_min: int, after: dt.datetime) -> dt.datetime:
        start = after.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
        while start.weekday() >= 5 or not (9 <= start.hour <= 17 - duration_min / 60):
            start += dt.timedelta(hours=1)
            if start.hour > 17:
                start = (start + dt.timedelta(days=1)).replace(hour=9)
        return start

    def create_meeting(self, subject: str, start: dt.datetime, end: dt.datetime, attendees: list[str],
                       body: str = "") -> dict:
        mid = uuid.uuid4().hex[:12]
        OUTBOX.append({"kind": "meeting", "subject": subject, "start": start.isoformat(), "attendees": attendees})
        return {"id": mid, "join_url": f"https://teams.microsoft.com/l/meetup-join/mock-{mid}"}

    def send_mail(self, to: list[str], subject: str, html: str, attachments: Optional[list[str]] = None) -> dict:
        OUTBOX.append({"kind": "mail", "to": to, "subject": subject, "body": html[:2000],
                       "attachments": attachments or [], "at": dt.datetime.now().isoformat()})
        return {"status": "queued", "mock": True}

    def post_chat(self, channel: str, text: str) -> dict:
        OUTBOX.append({"kind": "teams_message", "channel": channel, "text": text})
        return {"status": "posted", "mock": True}

    def get_transcript(self, meeting_external_id: str) -> Optional[str]:
        return None


class LiveGraph(MockGraph):
    name = "live"
    _token: Optional[str] = None
    _exp: dt.datetime = dt.datetime.min

    def _auth(self) -> dict:
        if not self._token or dt.datetime.now() >= self._exp:
            r = httpx.post(f"https://login.microsoftonline.com/{settings.GRAPH_TENANT_ID}/oauth2/v2.0/token",
                           data={"client_id": settings.GRAPH_CLIENT_ID, "client_secret": settings.GRAPH_CLIENT_SECRET,
                                 "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"},
                           timeout=20)
            r.raise_for_status()
            js = r.json()
            self._token, self._exp = js["access_token"], dt.datetime.now() + dt.timedelta(seconds=js["expires_in"] - 120)
        return {"Authorization": f"Bearer {self._token}"}

    def create_meeting(self, subject, start, end, attendees, body=""):
        organiser = attendees[0]
        payload = {"subject": subject, "body": {"contentType": "HTML", "content": body},
                   "start": {"dateTime": start.isoformat(), "timeZone": "UTC"},
                   "end": {"dateTime": end.isoformat(), "timeZone": "UTC"},
                   "attendees": [{"emailAddress": {"address": a}, "type": "required"} for a in attendees],
                   "isOnlineMeeting": True, "onlineMeetingProvider": "teamsForBusiness"}
        r = httpx.post(f"https://graph.microsoft.com/v1.0/users/{organiser}/events", json=payload,
                       headers=self._auth(), timeout=30)
        r.raise_for_status()
        js = r.json()
        return {"id": js["id"], "join_url": (js.get("onlineMeeting") or {}).get("joinUrl", "")}

    def send_mail(self, to, subject, html, attachments=None):
        sender = to[0]
        msg = {"message": {"subject": subject, "body": {"contentType": "HTML", "content": html},
                           "toRecipients": [{"emailAddress": {"address": a}} for a in to]}, "saveToSentItems": True}
        r = httpx.post(f"https://graph.microsoft.com/v1.0/users/{sender}/sendMail", json=msg, headers=self._auth(), timeout=30)
        r.raise_for_status()
        return {"status": "sent"}


# ------------------------------------------------------------------ Translator
class Translator:
    """Azure AI Translator when configured; otherwise detects Tamil / Hindi script and passes text through."""

    def detect(self, text: str) -> str:
        if re.search(r"[஀-௿]", text):
            return "ta"
        if re.search(r"[ऀ-ॿ]", text):
            return "hi"
        return "en"

    def translate(self, text: str, to: str, source: Optional[str] = None) -> str:
        if not settings.TRANSLATOR_KEY or to == (source or self.detect(text)):
            return text
        try:
            r = httpx.post("https://api.cognitive.microsofttranslator.com/translate",
                           params={"api-version": "3.0", "to": to, **({"from": source} if source else {})},
                           headers={"Ocp-Apim-Subscription-Key": settings.TRANSLATOR_KEY,
                                    "Ocp-Apim-Subscription-Region": settings.TRANSLATOR_REGION},
                           json=[{"text": text}], timeout=20)
            r.raise_for_status()
            return r.json()[0]["translations"][0]["text"]
        except httpx.HTTPError as exc:
            log.warning("translator failed: %s", exc)
            return text


# ------------------------------------------------------------------ Work tracking
class MockWorkTracker:
    """Jira / Azure DevOps facade. Mock mode reads the PMO database (seeded from 'Jira')."""
    name = "mock"

    def sync_project(self, project_key: str) -> dict:
        return {"synced": False, "reason": "mock mode – data comes from the PMO database"}


class JiraTracker(MockWorkTracker):
    name = "jira"

    def sync_project(self, project_key: str) -> dict:
        h = {"Authorization": f"Bearer {settings.JIRA_TOKEN}", "Accept": "application/json"}
        r = httpx.get(f"{settings.JIRA_BASE_URL}/rest/api/3/search",
                      params={"jql": f"project={project_key} AND issuetype=Bug AND statusCategory!=Done",
                              "maxResults": 200, "fields": "summary,priority,status,assignee,created"},
                      headers=h, timeout=30)
        r.raise_for_status()
        return {"synced": True, "open_bugs": r.json().get("total", 0)}


def graph():
    return LiveGraph() if settings.INTEGRATION_MODE == "live" and settings.GRAPH_CLIENT_ID else MockGraph()


def tracker():
    return JiraTracker() if settings.INTEGRATION_MODE == "live" and settings.JIRA_BASE_URL else MockWorkTracker()


translator = Translator()
