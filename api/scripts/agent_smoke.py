"""End-to-end smoke: the three canonical incidents (1a, 2b, 3a) through diagnosis, composition and delivery.

    uv run python scripts/agent_smoke.py [--only 1a|2b|3a] [--deliver] [--followup]

Stands in for the detection engine: builds each EvidenceBundle from the local database, writes the incident row, then
calls the real agent.service and delivery.service. Delivery is dry-run unless `--deliver` and DELIVERY_MODE=live.
Local databases only (APP_ENV=local); it clears this script's incidents' diagnoses and deliveries first.
"""

import argparse
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.interface import EvidenceBundle  # noqa: E402
from app.agent.service import ensure_diagnosis  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.constants import ORACLE_CAUSE_COUNTS, VALUE_PER_LEAD_USD  # noqa: E402
from app.db import connection  # noqa: E402
from app.delivery.service import dispatch  # noqa: E402
from app.schemas import IncidentDetail, Lookup, SlaStatus  # noqa: E402
from app.sla import SLA_TABLE  # noqa: E402

AS_OF = datetime(2026, 9, 30, 23, 59, tzinfo=UTC)

# cause, entity, step, title, severity, first seen
CASES = {
    "1a": ("frm_demo_v2", "mql_created", "v2 demo and contact forms never create an MQL", "critical", "2026-08-05T12:43:00Z"),
    "2b": ("AD-NA-02", "routed", "MQLs routed to AD-NA-02, who left on 2026-09-01", "high", "2026-09-01T00:00:00Z"),
    "3a": ("#mql-emea", "notified", "Alerts to #mql-emea fail with channel_not_found", "critical", "2026-08-18T08:32:40Z"),
}  # fmt: skip


def q(conn, sql, *params):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def evidence(conn, cause: str) -> tuple[list[dict], list[Lookup]]:
    if cause == "1a":
        items = q(
            conn,
            'SELECT s.submission_id AS item_id, s.form_id, s.form_name, s."timestamp" FROM form_submissions s '
            "LEFT JOIN mql_events m ON m.trigger_submission_id = s.submission_id "
            "WHERE s.form_id LIKE '%%\\_v2' AND m.mql_id IS NULL ORDER BY s.\"timestamp\" LIMIT 5",
        )
        look = [
            Lookup(
                name="v2 forms: submissions vs MQLs created", source_table="form_submissions",
                query="submissions on *_v2 forms with no mql_events row",
                result=q(
                    conn,
                    "SELECT s.form_id, count(*) AS submissions, count(m.mql_id) AS mqls FROM form_submissions s "
                    "LEFT JOIN mql_events m ON m.trigger_submission_id = s.submission_id "
                    "WHERE s.form_id LIKE '%%\\_v2' GROUP BY 1",
                ),
            )
        ]  # fmt: skip
    elif cause == "2b":
        items = q(
            conn,
            "SELECT r.mql_id AS item_id, r.assigned_to, r.assigned_at, r.reason FROM routing_log r "
            "WHERE r.assigned_to = 'AD-NA-02' AND r.assigned_at >= '2026-09-01' ORDER BY r.assigned_at LIMIT 5",
        )
        look = [
            Lookup(
                name="team: is the owner active?", source_table="team", query="team WHERE user_id = 'AD-NA-02'",
                result=q(conn, "SELECT user_id, name, role, region, end_date FROM team WHERE user_id = 'AD-NA-02'"),
                note="active as of the MQL date = end_date is null or end_date > date",
            )
        ]  # fmt: skip
    else:
        items = q(
            conn,
            "SELECT notification_id AS item_id, mql_id, channel, sent_at, error FROM notifications_log "
            "WHERE delivered = false ORDER BY sent_at LIMIT 5",
        )
        look = [
            Lookup(
                name="notifications: delivery by channel", source_table="notifications_log",
                query="notifications_log WHERE channel = '#mql-emea' GROUP BY delivered, error",
                result=q(
                    conn,
                    "SELECT delivered, error, count(*) AS n, min(sent_at) AS first_at, max(sent_at) AS last_at "
                    "FROM notifications_log WHERE channel = '#mql-emea' GROUP BY 1, 2",
                ),
            )
        ]  # fmt: skip
    return items, look


def build(conn, cause: str) -> tuple[EvidenceBundle, IncidentDetail]:
    entity, step, title, severity, seen = CASES[cause]
    first = datetime.fromisoformat(seen)
    items, lookups = evidence(conn, cause)
    log = q(
        conn,
        "SELECT date, owner, change FROM marketing_ops_changelog WHERE date BETWEEN %s AND %s ORDER BY date",
        (first - timedelta(days=7)).date(),
        first.date(),
    )
    count = ORACLE_CAUSE_COUNTS[cause]
    value = float(
        count * VALUE_PER_LEAD_USD
    )  # the engine applies the tier A/B/C filter; the oracle value is close
    iid = f"INC-{cause}-{entity.strip('#')}"
    bundle = EvidenceBundle(
        incident_id=iid, cause_id=cause, step=step, entity_key=entity, as_of=AS_OF, first_seen=first,
        last_seen=AS_OF, affected_count=count, value_at_stake_usd=value, sample_items=items, lookups=lookups,
        changelog=log,
    )  # fmt: skip
    sla = SLA_TABLE[severity]
    ack, res = first + timedelta(hours=sla.ack_hours), first + timedelta(hours=sla.resolve_hours)
    incident = IncidentDetail(
        incident_id=iid, cause_id=cause, entity_key=entity, step=step, title=title, severity=severity,
        status="open", opened_at=first, affected_count=count, value_at_stake_usd=value,
        sla=SlaStatus(ack_due_at=ack, resolve_due_at=res, ack_breached=AS_OF > ack, resolve_breached=AS_OF > res),
    )  # fmt: skip
    return bundle, incident


def reset(conn, b: EvidenceBundle, inc: IncidentDetail) -> None:
    conn.execute(
        "DELETE FROM incidents WHERE incident_id = %s", (inc.incident_id,)
    )  # cascades diagnoses, deliveries
    sla = SLA_TABLE[inc.severity]
    conn.execute(
        "INSERT INTO incidents (incident_id, cause_id, entity_key, step, title, severity, opened_at, sla_ack_hours, "
        "sla_resolve_hours) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (inc.incident_id, inc.cause_id, inc.entity_key, inc.step, inc.title, inc.severity, inc.opened_at,
         sla.ack_hours, sla.resolve_hours),
    )  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=list(CASES))
    ap.add_argument("--deliver", action="store_true", help="send for real (needs DELIVERY_MODE=live)")
    ap.add_argument("--followup", action="store_true", help="also send a threaded sla_breach follow-up")
    args = ap.parse_args()
    s = get_settings()
    if s.app_env != "local":
        print("refusing: this script writes incidents and only runs with APP_ENV=local", file=sys.stderr)
        return 2
    print(
        f"agent_mode={s.agent_mode} model={s.openai_model} delivery_mode={s.delivery_mode} deliver={args.deliver}"
    )
    failures = 0
    for cause in [args.only] if args.only else list(CASES):
        with connection() as conn:
            bundle, incident = build(conn, cause)
            reset(conn, bundle, incident)
            t0 = time.monotonic()
            d = ensure_diagnosis(conn, bundle)
            took = time.monotonic() - t0
            incident.diagnosis = d
            print(f"\n=== {cause}  {incident.incident_id}  ({took:.1f}s) ===")
            print(f"source: {d.source}  model: {d.model}  confidence: {d.confidence}")
            print(f"reason:   {d.reason}\nroot:     {d.root_cause}\nsolution: {d.probable_solution}")
            print(f"trace:    {d.trace_url}")
            if d.source != "llm":
                failures += 1
            sent = dispatch(conn, incident, d, "opened", bundle.first_seen, deliver=args.deliver)
            if args.followup:
                sent += dispatch(
                    conn,
                    incident,
                    d,
                    "sla_breach",
                    bundle.first_seen + timedelta(hours=24),
                    deliver=args.deliver,
                )
            for x in sent:
                print(f"delivery: {x.kind:10} {x.channel:5} {x.target:24} {x.status} {x.error or ''}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
