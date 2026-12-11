"""The check catalog (SPEC 12): parameterized templates, each a pure function of one `Snapshot`.

A check protects one pipeline step. `run_check(snap, template_id, params)` returns the inputs it flags; the same
snapshot gives the same answer. Templates are written broadly (they know nothing about this dataset's causes) and
every parameter is optional: a param narrows the check to the slice a cut found. Several templates match nothing
in the data on purpose, so choosing the right one means something.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from app.constants import FREEMAIL_DOMAINS
from app.pipeline.source import GRACE, Item, Snapshot
from app.pipeline.windows import window_end


@dataclass(frozen=True)
class Hit:
    reason: str


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    step: str
    description: str
    params: dict[str, str]
    fires: Callable[[Snapshot, Item, dict[str, Any]], str | None] = field(repr=False, compare=False)
    applies: Callable[[Snapshot, Item, dict[str, Any]], bool] = field(repr=False, compare=False)

    # The names S3's investigator reads (docs/requests/s3-to-s2-catalog.md).
    @property
    def template_id(self) -> str:
        return self.id

    @property
    def default_params(self) -> dict[str, Any]:
        return {}

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> dict[str, str]:
        """item_id -> reason for every input the check flags."""
        return {i: h.reason for i, h in run_check(snapshot, self.id, params).items()}


TEMPLATES: dict[str, Template] = {}


def _register(
    id: str, name: str, step: str, description: str, params: dict[str, str], applies=None
) -> Callable:
    def deco(fn: Callable[[Snapshot, Item, dict[str, Any]], str | None]):
        TEMPLATES[id] = Template(id, name, step, description, params, fn, applies or _has_mql)
        return fn

    return deco


# ---------------------------------------------------------------- helpers
def _has_mql(snap: Snapshot, item: Item, p: dict[str, Any]) -> bool:
    return item.mql is not None and _narrow(snap, item, p)


def _narrow(snap: Snapshot, item: Item, p: dict[str, Any]) -> bool:
    """Optional narrowing params: form_id, channel, owner."""
    if p.get("form_id") is not None and item.form_id != p["form_id"]:
        return False
    if p.get("owner") is not None:
        r = snap.routing.get(item.mql.mql_id) if item.mql else None
        if r is None or r.assigned_to != p["owner"]:
            return False
    if p.get("channel") is not None:
        n = snap.notifications.get(item.mql.mql_id) if item.mql else None
        if n is None or n.channel != p["channel"]:
            return False
    return True


def _form_applies(snap: Snapshot, item: Item, p: dict[str, Any]) -> bool:
    return item.item_type == "form_submission" and (p.get("form_id") is None or item.form_id == p["form_id"])


def _window_closed(snap: Snapshot, item: Item) -> bool:
    return item.mql is not None and snap.as_of >= window_end(item.mql.ts, item.mql.priority)


def _routing(snap: Snapshot, item: Item):
    return snap.routing.get(item.mql.mql_id) if item.mql else None


def _status_moved(snap: Snapshot, item: Item) -> bool:
    m = item.mql
    w = snap.worked.get(m.mql_id)
    return bool(w and w.changed_at <= window_end(m.ts, m.priority))


def _activity(snap: Snapshot, item: Item) -> bool:
    m = item.mql
    wend = window_end(m.ts, m.priority)
    return bool(snap.activity_between(item.contact_id, m.ts, min(wend, snap.as_of)))


# ---------------------------------------------------------------- notified
@_register(
    "delivery_failed",
    "Alert delivery failed",
    "notified",
    "The alert for the MQL was sent and the delivery failed.",
    {"channel": "restrict to one Slack channel", "error": "restrict to one error code"},
    applies=lambda s, i, p: _has_mql(s, i, {k: v for k, v in p.items() if k != "error"}),
)
def _delivery_failed(snap, item, p):
    n = snap.notifications.get(item.mql.mql_id)
    if n is None or n.delivered:
        return None
    if p.get("error") is not None and n.error != p["error"]:
        return None
    return f"The alert to {n.channel} failed ({n.error or 'no error code'})."


@_register(
    "import_without_alert",
    "List import with no alert",
    "notified",
    "An MQL created by a list import that has no alert row after the grace period.",
    {},
    applies=lambda s, i, p: i.item_type == "list_import",
)
def _import_without_alert(snap, item, p):
    m = item.mql
    if snap.notifications.get(m.mql_id) is None and snap.as_of >= m.ts + GRACE:
        return "No alert was sent for this list import."
    return None


@_register(
    "slow_notification",
    "Alert sent late",
    "notified",
    "The alert went out more than `hours` (default 4) after the MQL was created.",
    {"hours": "threshold in hours", "channel": "restrict to one Slack channel"},
)
def _slow_notification(snap, item, p):
    n = snap.notifications.get(item.mql.mql_id)
    hours = float(p.get("hours", 4))
    if n and n.sent_at - item.mql.ts > timedelta(hours=hours):
        return f"The alert went out {(n.sent_at - item.mql.ts).total_seconds() / 3600:.1f} h after the MQL."
    return None


@_register(
    "notified_before_routed",
    "Alert sent before routing",
    "notified",
    "The alert was sent before the MQL was assigned to an owner.",
    {},
)
def _notified_before_routed(snap, item, p):
    n, r = snap.notifications.get(item.mql.mql_id), _routing(snap, item)
    if n and r and n.sent_at < r.assigned_at:
        return "The alert was sent before the owner was assigned."
    return None


# ---------------------------------------------------------------- routed
@_register(
    "owner_inactive",
    "Owner inactive at assignment",
    "routed",
    "The MQL was assigned to someone whose end date in the team table is on or before the MQL date.",
    {"owner": "restrict to one owner"},
)
def _owner_inactive(snap, item, p):
    r = _routing(snap, item)
    if r is None:
        return None
    end = snap.team_end.get(r.assigned_to)
    if end is not None and end <= item.mql.ts.date():
        return f"{r.assigned_to} left on {end.isoformat()}, before this MQL."
    return None


@_register(
    "owner_is_old_ad",
    "Owner is the old AD of a territory change",
    "routed",
    "The MQL was assigned to the old owner of its account after a territory change took effect.",
    {"owner": "restrict to one owner"},
)
def _owner_is_old_ad(snap, item, p):
    r = _routing(snap, item)
    if r is None:
        return None
    mdate = item.mql.ts.date()
    for c in snap.changes.get(item.account_id or "", []):
        if c.effective <= mdate and c.old_ad == r.assigned_to:
            return f"{c.old_ad} stopped owning {c.account_id} on {c.effective.isoformat()}; the new owner is {c.new_ad}."
    return None


@_register(
    "routed_to_system_queue",
    "Routed to the system queue",
    "routed",
    "The MQL went to the system queue instead of a person.",
    {"form_id": "restrict to one form"},
)
def _sys_queue(snap, item, p):
    r = _routing(snap, item)
    return "The MQL landed in the system queue." if r and r.assigned_to == "SYS-QUEUE" else None


@_register(
    "mql_not_routed",
    "MQL never routed",
    "routed",
    "The MQL has no routing row after the grace period.",
    {"form_id": "restrict to one form"},
)
def _not_routed(snap, item, p):
    if _routing(snap, item) is None and snap.as_of >= item.mql.ts + GRACE:
        return "No routing row exists for this MQL."
    return None


@_register(
    "slow_routing",
    "Routed late",
    "routed",
    "The MQL was assigned more than `hours` (default 24) after it was created.",
    {"hours": "threshold in hours", "owner": "restrict to one owner"},
)
def _slow_routing(snap, item, p):
    r = _routing(snap, item)
    hours = float(p.get("hours", 24))
    if r and r.assigned_at - item.mql.ts > timedelta(hours=hours):
        return f"Assigned {(r.assigned_at - item.mql.ts).total_seconds() / 3600:.1f} h after the MQL."
    return None


@_register(
    "account_without_owner",
    "Account missing for routing",
    "routed",
    "The MQL's contact has no account, so no owner can be derived from a territory.",
    {},
)
def _no_account(snap, item, p):
    return "The contact has no account." if item.account_id is None else None


# ---------------------------------------------------------------- mql_created
@_register(
    "form_without_mql",
    "Form submission without an MQL",
    "mql_created",
    "A form submission has no MQL after the grace period.",
    {"form_id": "restrict to one form"},
    applies=_form_applies,
)
def _form_without_mql(snap, item, p):
    if item.mql is None and snap.as_of >= item.ts + GRACE:
        return f"No MQL was created for this submission on {item.form_id}."
    return None


@_register(
    "freemail_without_mql",
    "Free-mail submission without an MQL",
    "mql_created",
    "A submission from a free-mail address has no MQL after the grace period.",
    {"form_id": "restrict to one form"},
    applies=_form_applies,
)
def _freemail(snap, item, p):
    dom = (item.email or "").rsplit("@", 1)[-1].lower()
    if item.mql is None and dom in FREEMAIL_DOMAINS and snap.as_of >= item.ts + GRACE:
        return f"A {dom} address does not qualify as an MQL."
    return None


@_register(
    "customer_without_mql",
    "Customer submission without an MQL",
    "mql_created",
    "A submission from an existing customer's account has no MQL after the grace period.",
    {"form_id": "restrict to one form"},
    applies=_form_applies,
)
def _customer(snap, item, p):
    if (
        item.mql is None
        and (item.customer_status or "").lower() == "customer"
        and snap.as_of >= item.ts + GRACE
    ):
        return "The account is already a customer."
    return None


# ---------------------------------------------------------------- sales_activity and status_updated
@_register(
    "no_sales_activity",
    "No sales activity in the window",
    "sales_activity",
    "The response window closed with no activity on the contact and no status change.",
    {"form_id": "restrict to one form", "owner": "restrict to one owner"},
)
def _no_activity(snap, item, p):
    if _window_closed(snap, item) and not _activity(snap, item) and not _status_moved(snap, item):
        return "Nobody logged activity on this contact within the window."
    return None


@_register(
    "activity_without_status_update",
    "Activity logged but status not updated",
    "status_updated",
    "Activity was logged within the window and the status never moved off MQL.",
    {"form_id": "restrict to one form", "owner": "restrict to one owner"},
)
def _activity_no_status(snap, item, p):
    if _window_closed(snap, item) and _activity(snap, item) and not _status_moved(snap, item):
        return "Work was logged but the status stayed MQL."
    return None


@_register(
    "status_not_updated",
    "Status not updated in the window",
    "status_updated",
    "The status is still MQL when the response window closes.",
    {"form_id": "restrict to one form", "owner": "restrict to one owner"},
)
def _status_not_updated(snap, item, p):
    if _window_closed(snap, item) and not _status_moved(snap, item):
        return "The status never moved off MQL within the window."
    return None


# ---------------------------------------------------------------- API
def list_templates() -> list[dict]:
    return [
        {"id": t.id, "name": t.name, "step": t.step, "description": t.description, "params": t.params}
        for t in TEMPLATES.values()
    ]


def get_template(template_id: str) -> Template:
    return TEMPLATES[template_id]


def validate(template_id: str, params: dict[str, Any]) -> Template:
    t = TEMPLATES[template_id]  # KeyError on an unknown template
    unknown = set(params) - set(t.params)
    if unknown:
        raise ValueError(f"unknown params for {template_id}: {sorted(unknown)}")
    return t


def run_check(snap: Snapshot, template_id: str, params: dict[str, Any] | None = None) -> dict[str, Hit]:
    """item_id -> Hit for every input visible in `snap` that the check flags."""
    params = params or {}
    t = validate(template_id, params)
    out: dict[str, Hit] = {}
    for item in snap.items:
        if not t.applies(snap, item, params):
            continue
        reason = t.fires(snap, item, params)
        if reason:
            out[item.item_id] = Hit(reason)
    return out


def applicable(snap: Snapshot, template_id: str, params: dict[str, Any], item: Item) -> bool:
    return validate(template_id, params).applies(snap, item, params)
