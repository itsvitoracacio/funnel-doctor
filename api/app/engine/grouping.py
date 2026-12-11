"""Root-cause groups (SPEC 3). A finding belongs to the group of the change that explains it, so one cause is one
incident however many forms, ADs or channels it touches.

  1a  the marketing_ops_changelog change that explains the form outage (both v2 forms: one incident)
  2b  the territory change (every old AD of that effective date: one incident)
  3a  the Slack channel
  generic  step, and for routing the failure reason (the finding's own entity key)

`entity_key` of an incident lists its members; `group_key` identifies the group. Both are pure functions of the
snapshot, so time travel and reruns agree.
"""

from __future__ import annotations

from datetime import timedelta

from app.engine.types import Finding
from app.pipeline.source import Snapshot

CHANGELOG_BEFORE = timedelta(days=14)


def _outage_start(snap: Snapshot, form_id: str):
    """First unmatched submission of the form's outage as of this snapshot."""
    return min(
        (snap.by_id[i].ts for i, ev in snap.outage().items() if ev["form_id"] == form_id and i in snap.by_id),
        default=None,
    )


def group_key(snap: Snapshot, f: Finding) -> str:
    if f.cause_id == "1a":
        start = _outage_start(snap, f.entity_key)
        if start is not None:
            d = start.date()
            lo = (start - CHANGELOG_BEFORE).date()
            hits = [c for c in snap.changelog if lo.isoformat() <= str(c["date"]) <= d.isoformat()]
            if hits:
                latest = max(hits, key=lambda c: str(c["date"]))
                return f"1a:change:{latest['date']}"
        return f"1a:form:{f.entity_key}"
    if f.cause_id == "2b":
        it = snap.by_id.get(f.item_id)
        for c in snap.changes.get(it.account_id or "", []) if it else []:
            if c.old_ad == f.entity_key:
                return f"2b:territory:{c.effective.isoformat()}"
        return f"2b:ad:{f.entity_key}"
    return f"{f.cause_id}:{f.entity_key}"


def members_label(members: list[str]) -> str:
    return ", ".join(sorted(set(members)))


def _version(forms: list[str]) -> str | None:
    tails = {f.rsplit("_", 1)[-1] for f in forms if "_" in f}
    return tails.pop() if len(tails) == 1 and len(forms) == len(set(forms)) else None


def group_title(cause_id: str, members: list[str], step: str, error: str | None = None) -> str:
    ms = sorted(set(members))
    n = len(ms)
    if cause_id == "1a":
        if n == 1:
            return f"Submissions on {ms[0]} never become MQLs"
        v = _version(ms)
        return f"{n} {v + ' ' if v else ''}forms never become MQLs"
    if cause_id == "2b":
        if n == 1:
            return f"MQLs routed to {ms[0]}, who left the territory"
        return f"MQLs routed to {n} ADs who left the territory"
    if cause_id == "3a":
        return (
            f"Alerts to {ms[0]} fail" + (f" with {error}" if error else "")
            if n == 1
            else (f"Alerts to {n} channels fail" + (f" with {error}" if error else ""))
        )
    from app.pipeline.trace import LABELS

    reason = ms[0].split(":", 1)[1].replace("_", " ") if ":" in ms[0] else None
    return f"{LABELS.get(step, step)} keeps failing" + (f": {reason}" if reason else "")
