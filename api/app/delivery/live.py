"""Slack (chat.postMessage) and email (Resend) notifiers. Never raise: a failure becomes a `failed` result."""

from datetime import datetime
from typing import Literal

import httpx

from app.agent.interface import AlertKind, AlertMessage
from app.config import get_settings
from app.delivery.interface import DeliveryResult

TIMEOUT_S = 8.0
SLACK_URL = "https://slack.com/api/chat.postMessage"
RESEND_URL = "https://api.resend.com/emails"


class SlackNotifier:
    channel: Literal["slack", "email"] = "slack"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client

    def send(
        self,
        message: AlertMessage,
        *,
        incident_id: str | None,
        kind: AlertKind | Literal["system"],
        virtual_at: datetime | None,
        thread_ref: str | None = None,
    ) -> DeliveryResult:
        s = get_settings()
        target = s.slack_alert_channel
        if not s.slack_bot_token:
            return DeliveryResult("slack", target, "failed", error="SLACK_BOT_TOKEN is not set")
        body: dict = {
            "channel": target,
            "text": message.slack_text,
            "blocks": message.slack_blocks,
            "unfurl_links": False,
        }
        if thread_ref:
            body["thread_ts"] = thread_ref
        try:
            client = self._client or httpx.Client(timeout=TIMEOUT_S)
            r = client.post(SLACK_URL, json=body, headers={"Authorization": f"Bearer {s.slack_bot_token}"})
            data = r.json()
        except Exception as e:
            return DeliveryResult("slack", target, "failed", error=f"{type(e).__name__}: {e}")
        if r.status_code != 200 or not data.get("ok"):
            return DeliveryResult(
                "slack", target, "failed", error=str(data.get("error") or f"http {r.status_code}")
            )
        return DeliveryResult("slack", target, "sent", external_ref=data.get("ts"))


class EmailNotifier:
    channel: Literal["slack", "email"] = "email"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client

    def send(
        self,
        message: AlertMessage,
        *,
        incident_id: str | None,
        kind: AlertKind | Literal["system"],
        virtual_at: datetime | None,
        thread_ref: str | None = None,
    ) -> DeliveryResult:
        s = get_settings()
        target = s.alert_email_to or "(unset)"
        if not s.resend_api_key or not s.alert_email_to:
            return DeliveryResult(
                "email", target, "failed", error="RESEND_API_KEY or ALERT_EMAIL_TO is not set"
            )
        try:
            client = self._client or httpx.Client(timeout=TIMEOUT_S)
            r = client.post(
                RESEND_URL,
                json={
                    "from": s.alert_email_from,
                    "to": [s.alert_email_to],
                    "subject": message.subject,
                    "text": message.email_text,
                    "html": message.email_html,
                },
                headers={"Authorization": f"Bearer {s.resend_api_key}"},
            )
            data = r.json()
        except Exception as e:
            return DeliveryResult("email", target, "failed", error=f"{type(e).__name__}: {e}")
        if r.status_code >= 300 or "id" not in data:
            return DeliveryResult(
                "email", target, "failed", error=str(data.get("message") or f"http {r.status_code}")
            )
        return DeliveryResult("email", target, "sent", external_ref=data["id"])
