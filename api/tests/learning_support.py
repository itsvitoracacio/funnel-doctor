"""A small hand-built `Snapshot` and a fake catalog for the learning-loop tests."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.pipeline.source import Item, Mql, Notification, Routing, Snapshot, Worked

T0 = datetime(2026, 6, 1, 9, tzinfo=UTC)
AS_OF = datetime(2026, 9, 30, tzinfo=UTC)
REGIONS = ["#mql-na", "#mql-emea", "#mql-apac", "#mql-latam"]


def make_snapshot(n: int = 400, broken_channel: str = "#mql-emea", broken_from: int = 150) -> Snapshot:
    """Every input gets an MQL, a routing row and a notification. After input `broken_from`, alerts to
    `broken_channel` fail and nobody works those leads. Other leads are worked, except a few by chance."""
    items, routing, notes, worked = [], {}, {}, {}
    for i in range(n):
        ts = T0 + timedelta(hours=i * 3)
        channel = REGIONS[i % 4]
        m = Mql(f"M{i:04d}", f"C{i:04d}", ts, "frm_demo", f"S{i:04d}", "web", "P2")
        items.append(
            Item(
                f"S{i:04d}", "form_submission", ts, f"C{i:04d}", f"c{i}@acme.com", f"A{i % 40}", "Acme", "A",
                "Prospect", "frm_demo", "Demo", m,
            )
        )  # fmt: skip
        routing[m.mql_id] = Routing(ts, f"AD-{i % 7}", "routing_rule", "territory")
        broken = channel == broken_channel and i >= broken_from
        notes[m.mql_id] = Notification(ts, channel, "x", not broken, "channel_not_found" if broken else None)
        if not broken and i % 23 != 0:
            worked[m.mql_id] = Worked(ts + timedelta(hours=2), "Working", f"AD-{i % 7}")
    return Snapshot(
        as_of=AS_OF, items=items, routing=routing, notifications=notes, worked=worked, activity={},
        team_end={f"AD-{k}": None for k in range(7)}, changes={}, changelog=[], mql_ts_by_form={},
    )  # fmt: skip


@dataclass(frozen=True)
class FakeTemplate:
    template_id: str
    name: str
    description: str
    params: dict[str, str]
    default_params: dict[str, Any] = field(default_factory=dict)
    kind: str = "delivery"

    def evaluate(self, snapshot: Snapshot, params: dict[str, Any]) -> dict[str, str]:
        if self.kind == "never":
            return {}
        out = {}
        for it in snapshot.items:
            n = snapshot.notifications.get(it.mql.mql_id) if it.mql else None
            if n and not n.delivered and params.get("channel", n.channel) == n.channel:
                out[it.item_id] = f"delivery failed on {n.channel}: {n.error}"
        return out


CATALOG = {
    "delivery_failed": FakeTemplate(
        "delivery_failed",
        "Alert delivery failed on a channel",
        "An alert was not delivered.",
        {"channel": "channel name, str; empty means any"},
    ),  # fmt: skip
    "never_matches": FakeTemplate(
        "never_matches", "Nothing matches", "A check that flags nothing here.", {}, kind="never"
    ),
}


class FakeConn:
    def execute(self, sql, params=()):
        return self

    def fetchall(self):
        return []


@contextmanager
def fake_conn_factory():
    yield FakeConn()


__all__ = ["AS_OF", "CATALOG", "T0", "FakeTemplate", "fake_conn_factory", "make_snapshot"]
