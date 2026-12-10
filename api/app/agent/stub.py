"""Deterministic stand-ins so the rest of the system runs without an LLM. Session 3 keeps these as the fallback."""

from app.agent.interface import AlertKind, AlertMessage, EvidenceBundle
from app.schemas import Diagnosis, IncidentDetail

_CANNED = {
    "1a": (
        "Submissions on the v2 demo and contact forms are not creating MQLs.",
        "The CMS migration rebuilt the forms with new IDs and the MQL rule still matches the v1 IDs.",
        "Add frm_demo_v2 and frm_contact_v2 to the MQL creation rule, then backfill the submissions that were missed.",
    ),
    "2b": (
        "MQLs are being routed to account directors who have left.",
        "The routing table still points moved accounts at their old AD after the FY27 territory change.",
        "Update the routing table from territory_changes and reassign the open MQLs.",
    ),
    "3a": (
        "MQL alerts to #mql-emea are not being delivered.",
        "The channel was archived and Slack returns channel_not_found.",
        "Restore or replace the channel and repoint the alert destination.",
    ),
}


class StubDiagnoser:
    def diagnose(self, bundle: EvidenceBundle) -> Diagnosis:
        reason, root, fix = _CANNED.get(
            bundle.cause_id,
            (
                f"{bundle.affected_count} items failed at step '{bundle.step}'.",
                "Unclassified. No known rule explains this failure yet.",
                "Investigate the sample items and add a rule if it recurs.",
            ),
        )
        return Diagnosis(
            reason=reason, root_cause=root, probable_solution=fix, confidence=None, source="template"
        )


class StubAlertWriter:
    def compose(self, incident: IncidentDetail, diagnosis: Diagnosis, kind: AlertKind) -> AlertMessage:
        subject = f"[{incident.severity.upper()}] {incident.title}"
        body = (
            f"{diagnosis.reason}\nRoot cause: {diagnosis.root_cause}\nFix: {diagnosis.probable_solution}\n"
            f"Affected: {incident.affected_count} (about ${incident.value_at_stake_usd:,.0f})\n"
            f"Fix by: {incident.sla.resolve_due_at:%Y-%m-%d %H:%M} UTC"
        )
        return AlertMessage(
            subject=subject,
            slack_text=f"{subject}\n{body}",
            slack_blocks=[],
            email_text=body,
            email_html="<pre>" + body + "</pre>",
        )
