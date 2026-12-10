"""Delivery interface. Session 3 implements Slack and Resend (email); the dry-run notifier ships with the scaffold."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from app.agent.interface import AlertKind, AlertMessage
from app.config import get_settings


@dataclass
class DeliveryResult:
    channel: Literal["slack", "email"]
    target: str
    status: Literal["sent", "failed", "dry_run"]
    error: str | None = None
    external_ref: str | None = None  # Slack message ts (used to thread follow-ups) or email id


class Notifier(Protocol):
    channel: Literal["slack", "email"]

    def send(
        self,
        message: AlertMessage,
        *,
        incident_id: str | None,
        kind: AlertKind | Literal["system"],
        virtual_at: datetime | None,
        thread_ref: str | None = None,
    ) -> DeliveryResult: ...


class DryRunNotifier:
    def __init__(self, channel: Literal["slack", "email"], target: str):
        self.channel = channel
        self.target = target

    def send(self, message, *, incident_id, kind, virtual_at, thread_ref=None) -> DeliveryResult:
        return DeliveryResult(channel=self.channel, target=self.target, status="dry_run")


def get_notifiers() -> list[Notifier]:
    s = get_settings()
    if s.delivery_mode == "dry_run":
        return [
            DryRunNotifier("slack", s.slack_alert_channel),
            DryRunNotifier("email", s.alert_email_to or "(unset)"),
        ]
    from app.delivery.live import EmailNotifier, SlackNotifier  # Session 3 creates this module

    return [SlackNotifier(), EmailNotifier()]
