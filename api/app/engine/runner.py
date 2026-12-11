"""The detection tick. Session 1's `POST /api/sim/advance` calls `run_tick` once per virtual day.

One tick, as of `as_of`:
  1. evaluate every rule; group the findings into incidents by (cause_id, entity_key)
  2. open new incidents, attach new findings to open ones, escalate severity, auto-resolve quiet ones
  3. record `sla_breach` events for SLAs that ran out since the last tick
  4. for each opened, breached or resolved incident: diagnose (agent), then dispatch the alert (delivery)

Everything is written in virtual time (`as_of`). A tick is idempotent: the same tick twice writes nothing new,
and alerts go out only for events this call created (so a backfill with deliver=False never re-sends later).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb

from app.agent.interface import AlertKind, EvidenceBundle
from app.agent.service import ensure_diagnosis, latest_diagnosis
from app.delivery.service import dispatch, dispatch_batch
from app.engine.grouping import group_key, group_title, members_label
from app.engine.read import incident_detail
from app.engine.rules import evaluate_all
from app.engine.severity import escalate, severity_for, sla_for
from app.engine.types import Finding
from app.learning.loop import discover, follow
from app.pipeline.source import Snapshot, load_snapshot
from app.pipeline.trace import describe_steps, trace_all
from app.schemas import Diagnosis

log = logging.getLogger(__name__)

GENERIC_MIN_FINDINGS = 15
GENERIC_WINDOW = timedelta(days=28)
QUIET_TO_RESOLVE = timedelta(days=7)
CHANGELOG_BEFORE = timedelta(days=14)
SAMPLE_ITEMS = 5
_LOCK = 7_420_001  # advisory lock: one tick at a time


@dataclass
class TickResult:
    incidents_opened: int = 0
    incidents_resolved: int = 0
    alerts_sent: int = 0


@dataclass
class _Opened:
    incident_id: str
    priority: str  # P1 when any finding is a P1 item (demo or partner form), else P2
    diag: Diagnosis


@dataclass
class _Pending:
    """Alerts decided during the tick. They go out after the state is committed, one commit per dispatch."""

    opened: list[_Opened] = field(default_factory=list)
    followups: list[tuple[str, AlertKind]] = field(default_factory=list)


def next_incident_number(conn: psycopg.Connection) -> int:
    """One sequence for the whole table, in order of opening (SPEC 3). Rows of an older id scheme are ignored."""
    row = conn.execute(
        "SELECT COALESCE(max(substring(incident_id from '^INC-([0-9]+)$')::int), 0) AS n FROM incidents"
    ).fetchone()
    return row["n"] + 1


def incident_id(n: int) -> str:
    return f"INC-{n:03d}"


def _event(conn: psycopg.Connection, incident_id: str, at: datetime, kind: str, detail: dict) -> None:
    conn.execute(
        "INSERT INTO incident_events (incident_id, at, kind, detail) VALUES (%s, %s, %s, %s)",
        (incident_id, at, kind, Jsonb(detail)),
    )


def _template_diagnosis(title: str) -> Diagnosis:
    return Diagnosis(
        reason=title,
        root_cause="Not diagnosed: the diagnosis step failed or has not run.",
        probable_solution="Open the incident, check the sample items and their lookups.",
        source="template",
    )


def _record_deliveries(conn, incident_id: str, kind: AlertKind, as_of: datetime, deliveries) -> int:
    sent = 0
    for d in deliveries:
        ok = d.status in ("sent", "dry_run")
        _event(
            conn,
            incident_id,
            as_of,
            "alert_sent" if ok else "alert_failed",
            {"kind": kind, "channel": d.channel, "target": d.target, "status": d.status, "error": d.error},
        )
        sent += d.status == "sent"
    return sent


def _alert_failed(conn, incident_id: str, kind: AlertKind, as_of: datetime) -> None:
    _event(
        conn, incident_id, as_of, "alert_failed", {"kind": kind, "error": "dispatch raised; see server log"}
    )


def _alert(
    conn: psycopg.Connection,
    incident_id: str,
    kind: AlertKind,
    as_of: datetime,
    deliver: bool,
    diag: Diagnosis | None,
) -> int:
    """Dispatch one alert and put each attempt on the timeline. Returns how many went out for real."""
    try:
        with conn.transaction():  # a savepoint: a failed dispatch must not poison the tick's transaction
            diag = diag or latest_diagnosis(conn, incident_id)
            detail = incident_detail(conn, incident_id, as_of, diagnosis=diag)
            deliveries = dispatch(
                conn, detail, diag or _template_diagnosis(detail.title), kind, as_of, deliver=deliver
            )
    except Exception:  # an alert problem must never stop detection
        log.exception("dispatch failed for %s (%s)", incident_id, kind)
        _alert_failed(conn, incident_id, kind, as_of)
        return 0
    return _record_deliveries(conn, incident_id, kind, as_of, deliveries)


def _alert_batch(conn: psycopg.Connection, batch: list[_Opened], as_of: datetime, deliver: bool) -> int:
    """One grouped `opened` alert for the P2 incidents that opened on this tick."""
    try:
        with conn.transaction():
            items = []
            for o in batch:
                detail = incident_detail(conn, o.incident_id, as_of, diagnosis=o.diag)
                items.append((detail, o.diag))
            deliveries = dispatch_batch(conn, items, as_of, deliver=deliver)
    except Exception:
        log.exception("batch dispatch failed for %s", [o.incident_id for o in batch])
        for o in batch:
            _alert_failed(conn, o.incident_id, "opened", as_of)
        return 0
    sent = 0
    for o in batch:
        sent += _record_deliveries(
            conn, o.incident_id, "opened", as_of, [d for d in deliveries if d.incident_id == o.incident_id]
        )
    return sent


def _bundle(
    snap: Snapshot,
    incident_id: str,
    cause_id: str,
    step: str,
    entity_key: str,
    findings: list[Finding],
    value: float,
) -> EvidenceBundle:
    traces = trace_all(snap)
    first, last = min(f.found_at for f in findings), max(f.found_at for f in findings)
    samples = []
    for f in findings[:SAMPLE_ITEMS]:
        t = traces[f.item_id]
        sr = next(d for d in describe_steps(snap, t) if d.step == f.step)
        samples.append(
            {
                "item_id": f.item_id,
                "item_type": f.item_type,
                "timestamp": t.item.ts.isoformat(),
                "form_id": t.item.form_id,
                "account_id": t.item.account_id,
                "assigned_to": t.assigned_to,
                "found_at": f.found_at.isoformat(),
                "observed": sr.observed,
                "reason": sr.reason,
            }
        )
    lookups, seen = [], set()
    for f in (findings[0], findings[-1]):
        for lk in f.evidence:
            if lk.name not in seen:
                seen.add(lk.name)
                lookups.append(lk)
    lo = (first - CHANGELOG_BEFORE).date().isoformat()
    changelog = [c for c in snap.changelog if lo <= c["date"] <= first.date().isoformat()]
    return EvidenceBundle(
        incident_id=incident_id,
        cause_id=cause_id,
        step=step,
        entity_key=entity_key,
        as_of=snap.as_of,
        first_seen=first,
        last_seen=last,
        affected_count=len(findings),
        value_at_stake_usd=value,
        sample_items=samples,
        lookups=lookups,
        changelog=changelog,
    )


def _recovered(snap: Snapshot, cause_id: str, entities: list[str], since: datetime) -> bool:
    """The rule's condition no longer holds for new events: something after `since` passed where findings used to
    fail. A group has recovered when every member has."""
    if cause_id == "1a":
        return all(any(t > since for t in snap.mql_ts_by_form.get(e, [])) for e in entities)
    if cause_id == "3a":
        return all(
            any(n.channel == e and n.delivered and n.sent_at > since for n in snap.notifications.values())
            for e in entities
        )
    if cause_id == "2b":
        for e in entities:
            moved = {a for a, cs in snap.changes.items() if any(c.old_ad == e for c in cs)}
            if not any(
                it.account_id in moved
                and it.mql is not None
                and it.mql.ts > since
                and (r := snap.routing.get(it.mql.mql_id)) is not None
                and r.assigned_to != e
                for it in snap.items
            ):
                return False
        return True
    return True  # generic: a quiet stretch is enough


def run_tick(
    conn: psycopg.Connection,
    as_of: datetime,
    *,
    deliver: bool = True,
    commit: bool = True,
    auto_approve: bool = False,
) -> TickResult:
    """Detect, then alert. With `commit=True` (the default) the detection state is committed before the first
    alert and again after every `dispatch` and `dispatch_batch`, so a later failure cannot roll back a delivery
    row for a message that already went out. Tests that must roll back pass `commit=False`."""
    as_of = as_of.astimezone(UTC)
    result = TickResult()
    pending = _Pending()

    def checkpoint() -> None:
        if commit:
            conn.commit()
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))  # the commit released it

    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))
    snap = load_snapshot(conn, as_of)
    learning = snap.mode == "learning"
    findings = (
        [] if learning else evaluate_all(conn, as_of, snap)
    )  # learning mode: the seeded rules do not run

    groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        groups[(f.cause_id, group_key(snap, f))].append(f)

    def stream(r: dict) -> tuple[str, str]:
        return (r["cause_id"], r["group_key"] or r["entity_key"])

    episodes: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM incidents ORDER BY opened_at, incident_id"):
        episodes[stream(r)].append(r)
    next_n = next_incident_number(conn)
    attached: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in conn.execute(
        "SELECT i.cause_id, i.group_key, i.entity_key, f.item_id FROM incident_findings f"
        " JOIN incidents i USING (incident_id)"
    ):
        attached[stream(r)].add(r["item_id"])

    # A finding that arrives after a person resolved its incident is a breach of that fix: it goes to a breach
    # stream of the same group (SPEC 3). Quiet auto-resolves reopen nothing: the 15-findings rule applies again.
    members: dict[tuple[str, str], list[str]] = {k: [f.entity_key for f in v] for k, v in groups.items()}
    breach_of: dict[tuple[str, str], str] = {}
    for key in list(groups):
        eps = episodes.get(key)
        if key[1].startswith("breach:") or not eps:
            continue
        last = eps[-1]
        if last["resolved_at"] is not None and last["resolution_kind"] == "manual":
            later = [f for f in groups.pop(key) if f.found_at > last["resolved_at"]]
            bkey = (key[0], "breach:" + key[1])
            groups[bkey] += later
            members[bkey] = [f.entity_key for f in groups[bkey]]
            breach_of[bkey] = last["incident_id"]
    for key, eps in episodes.items():
        if key[1].startswith("breach:") and eps[-1]["resolved_at"] is not None:
            breach_of.setdefault(key, eps[-1]["incident_id"])

    # Every incident still open, whether or not it has findings this tick (an old one can go quiet and resolve).
    open_now = {
        k: next((e for e in reversed(v) if e["resolved_at"] is None), None) for k, v in episodes.items()
    }
    to_open: list[tuple[tuple[str, str], list[Finding]]] = []
    for key in sorted(set(groups) | set(episodes)):
        cause_id, gkey = key
        fs = groups.get(key, [])
        eps = episodes.get(key, [])
        active = open_now.get(key)
        if learning:  # incidents resolve only when a person confirms the fix; their SLAs still run
            if active:
                row = conn.execute(
                    "SELECT * FROM incidents WHERE incident_id = %s", (active["incident_id"],)
                ).fetchone()
                pending.followups += _sla_breaches(conn, row, as_of)
            continue
        fresh = [f for f in fs if f.item_id not in attached[key]]
        if eps and eps[-1]["resolved_at"] is not None:
            fresh = [f for f in fresh if f.found_at > eps[-1]["resolved_at"]]
        generic = cause_id.startswith("generic")
        if active:  # findings of the group attach at any rate; the 15-findings rule is for opening only
            if fresh:
                _attach(conn, snap, active, fresh, members.get(key, []), as_of)
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = %s", (active["incident_id"],)
            ).fetchone()
            if _auto_resolve(conn, snap, row, as_of, members.get(key, [])):
                result.incidents_resolved += 1
                pending.followups.append((row["incident_id"], "resolved"))
            else:
                pending.followups += _sla_breaches(conn, row, as_of)
            continue
        if generic:
            fresh = [f for f in fresh if f.found_at > as_of - GENERIC_WINDOW]
            if len(fresh) < GENERIC_MIN_FINDINGS:
                continue
        if not fresh:
            continue
        to_open.append((key, fresh))
    # Ids follow opening order: earliest first finding first, ties broken by cause and entity (deterministic).
    for key, fresh in sorted(to_open, key=lambda kv: (min(f.found_at for f in kv[1]), kv[0])):
        result.incidents_opened += 1
        iid = incident_id(next_n)
        next_n += 1
        pending.opened.append(
            _open(conn, snap, iid, key, fresh, members.get(key, []), as_of, breach_of.get(key))
        )
    if learning:
        for o in follow(conn, snap, as_of) + discover(conn, snap, as_of, auto_approve=auto_approve):
            result.incidents_opened += 1
            pending.opened.append(_Opened(o.incident_id, o.priority, o.diag))
    checkpoint()  # the incidents and their diagnoses are durable before anything is sent

    p1 = [o for o in pending.opened if o.priority == "P1"]
    p2 = [o for o in pending.opened if o.priority != "P1"]
    for o in p1:  # P1 alerts go one by one
        result.alerts_sent += _alert(conn, o.incident_id, "opened", as_of, deliver, o.diag)
        checkpoint()
    if p2:  # the tick's P2 incidents share one grouped alert
        result.alerts_sent += _alert_batch(conn, p2, as_of, deliver)
        checkpoint()
    for iid, kind in pending.followups:  # SLA breaches and resolutions stay per incident
        result.alerts_sent += _alert(conn, iid, kind, as_of, deliver, None)
        checkpoint()
    return result


def _sla_breaches(conn: psycopg.Connection, row: dict, as_of: datetime) -> list[tuple[str, AlertKind]]:
    out: list[tuple[str, AlertKind]] = []
    for which, hours, needed in (
        ("ack", row["sla_ack_hours"], row["acknowledged_at"] is None),
        ("resolve", row["sla_resolve_hours"], True),
    ):
        due = row["opened_at"] + timedelta(hours=hours)
        if not needed or as_of <= due:
            continue
        seen = conn.execute(
            "SELECT 1 FROM incident_events WHERE incident_id = %s AND kind = 'sla_breach' AND detail->>'which' = %s",
            (row["incident_id"], which),
        ).fetchone()
        if seen:
            continue
        _event(
            conn,
            row["incident_id"],
            as_of,
            "sla_breach",
            {"which": which, "due_at": due.isoformat(), "severity": row["severity"]},
        )
        out.append((row["incident_id"], "sla_breach"))
    return out


def _insert_findings(conn: psycopg.Connection, iid: str, fs: list[Finding]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO incident_findings (incident_id, item_id, item_type, found_at, value_usd) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            [(iid, f.item_id, f.item_type, f.found_at, f.value_usd) for f in fs],
        )


def _open(
    conn,
    snap: Snapshot,
    iid: str,
    key: tuple[str, str],
    fs: list[Finding],
    member_list: list[str],
    as_of: datetime,
    breach_of: str | None = None,
) -> _Opened:
    cause_id, gkey = key
    entity_key = members_label(member_list or [f.entity_key for f in fs])
    fs = sorted(fs, key=lambda f: (f.found_at, f.item_id))
    step = fs[0].step
    value = sum(f.value_usd for f in fs)
    first = fs[0].found_at
    has_p1 = any(snap.by_id[f.item_id].priority == "P1" for f in fs)
    sev = severity_for(value, has_p1)
    sla = sla_for(sev)
    err = None
    if cause_id == "3a":
        n = snap.notifications.get(snap.by_id[fs[0].item_id].mql.mql_id)
        err = n.error if n else None
    title = group_title(cause_id, member_list or [f.entity_key for f in fs], step, err)
    if breach_of:
        title = f"Prevention breach: {title}"
    conn.execute(
        """INSERT INTO incidents (incident_id, cause_id, entity_key, group_key, step, title, severity, opened_at,
                                  sla_ack_hours, sla_resolve_hours, kind)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            iid,
            cause_id,
            entity_key,
            gkey,
            step,
            title,
            sev,
            as_of,
            sla.ack_hours,
            sla.resolve_hours,
            "prevention_breach" if breach_of else "incident",
        ),
    )
    _insert_findings(conn, iid, fs)
    _event(
        conn,
        iid,
        as_of,
        "detected",
        {
            "rule": "R-generic" if cause_id.startswith("generic") else f"R-{cause_id}",
            "affected_count": len(fs),
            "value_at_stake_usd": value,
            "first_found_at": first.isoformat(),
            "severity": sev,
            **({"breach_of": breach_of, "check_id": None} if breach_of else {}),
        },
    )
    bundle = _bundle(snap, iid, cause_id, step, entity_key, fs, value)
    try:
        diag = ensure_diagnosis(conn, bundle)
        _event(
            conn,
            iid,
            as_of,
            "diagnosed",
            {"source": diag.source, "model": diag.model, "confidence": diag.confidence},
        )
    except Exception:  # the pipeline never blocks on the model
        log.exception("diagnosis failed for %s", iid)
        diag = _template_diagnosis(title)
        _event(
            conn,
            iid,
            as_of,
            "diagnosed",
            {"source": "template", "error": "diagnosis step raised; see server log"},
        )
    return _Opened(iid, "P1" if has_p1 else "P2", diag)


def _attach(
    conn, snap: Snapshot, inc: dict, fs: list[Finding], member_list: list[str], as_of: datetime
) -> None:
    _insert_findings(conn, inc["incident_id"], fs)
    agg = conn.execute(
        "SELECT count(*) n, sum(value_usd) v FROM incident_findings WHERE incident_id = %s",
        (inc["incident_id"],),
    ).fetchone()
    value = float(agg["v"] or 0)
    item_ids = [
        r["item_id"]
        for r in conn.execute(
            "SELECT item_id FROM incident_findings WHERE incident_id = %s", (inc["incident_id"],)
        )
    ]
    has_p1 = any(i in snap.by_id and snap.by_id[i].priority == "P1" for i in item_ids)
    sev = escalate(inc["severity"], severity_for(value, has_p1))
    detail = {"added": len(fs), "affected_count": agg["n"], "value_at_stake_usd": value}
    label = members_label(member_list)
    if member_list and label != inc["entity_key"]:  # a new member joined the group
        title = group_title(inc["cause_id"], member_list, inc["step"])
        if inc["title"].startswith("Prevention breach: "):
            title = f"Prevention breach: {title}"
        elif inc["cause_id"] == "3a" and " with " in inc["title"]:
            title += " with " + inc["title"].rsplit(" with ", 1)[1]
        conn.execute(
            "UPDATE incidents SET entity_key = %s, title = %s WHERE incident_id = %s",
            (label, title, inc["incident_id"]),
        )
        detail["members"] = sorted(set(member_list))
    if sev != inc["severity"]:
        sla = sla_for(sev)
        conn.execute(
            "UPDATE incidents SET severity = %s, sla_ack_hours = %s, sla_resolve_hours = %s WHERE incident_id = %s",
            (sev, sla.ack_hours, sla.resolve_hours, inc["incident_id"]),
        )
        detail["severity"] = {"from": inc["severity"], "to": sev}
    _event(conn, inc["incident_id"], as_of, "updated", detail)


def _auto_resolve(conn, snap: Snapshot, inc: dict, as_of: datetime, member_list: list[str]) -> bool:
    if inc["resolved_at"] is not None:
        return False
    last = conn.execute(
        "SELECT max(found_at) m FROM incident_findings WHERE incident_id = %s AND found_at <= %s",
        (inc["incident_id"], as_of),
    ).fetchone()["m"]
    if (
        last is None
        or as_of - last < (GENERIC_WINDOW if inc["cause_id"].startswith("generic") else QUIET_TO_RESOLVE)
        or not _recovered(snap, inc["cause_id"], member_list or [inc["entity_key"]], last)
    ):
        return False
    conn.execute(
        "UPDATE incidents SET resolved_at = %s, resolution_kind = 'auto' WHERE incident_id = %s",
        (as_of, inc["incident_id"]),
    )
    _event(conn, inc["incident_id"], as_of, "resolved", {"kind": "auto", "last_finding_at": last.isoformat()})
    return True
