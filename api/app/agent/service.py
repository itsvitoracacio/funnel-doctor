"""OWNER: Session 3. Persistence around the agent: cache by evidence hash, mode switch, template fallback."""

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor

import psycopg

from app.agent.interface import EvidenceBundle, get_diagnoser
from app.agent.stub import StubDiagnoser
from app.config import get_settings
from app.schemas import Diagnosis

log = logging.getLogger("funnel_doctor.agent")

AGENT_TIMEOUT_S = 10

# Counts, value and clock describe how big or how late the incident is, not what broke; code owns them.
_HASH_EXCLUDE = {"incident_id", "as_of", "last_seen", "affected_count", "value_at_stake_usd"}

_COLS = "reason, root_cause, probable_solution, confidence, source, model, trace_url"


def context_hash(bundle: EvidenceBundle) -> str:
    payload = bundle.model_dump(mode="json", exclude=_HASH_EXCLUDE)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _to_diagnosis(row: dict, *, cached: bool) -> Diagnosis:
    d = Diagnosis(
        reason=row["reason"],
        root_cause=row["root_cause"],
        probable_solution=row["probable_solution"],
        confidence=row["confidence"],
        source=row["source"],
        model=row["model"],
        trace_url=row["trace_url"],
    )
    if cached and d.source == "llm":
        d.source = "cache"
    return d


def _call_live(bundle: EvidenceBundle) -> Diagnosis:
    ex = ThreadPoolExecutor(max_workers=1)
    try:
        return ex.submit(get_diagnoser().diagnose, bundle).result(timeout=AGENT_TIMEOUT_S)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


def _store(conn: psycopg.Connection, bundle: EvidenceBundle, h: str, d: Diagnosis) -> None:
    try:
        with conn.transaction():
            conn.execute(
                "INSERT INTO diagnoses (incident_id, context_hash, reason, root_cause, probable_solution, "
                "confidence, source, model, trace_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (incident_id, context_hash) DO UPDATE SET reason = EXCLUDED.reason, "
                "root_cause = EXCLUDED.root_cause, probable_solution = EXCLUDED.probable_solution, "
                "confidence = EXCLUDED.confidence, source = EXCLUDED.source, model = EXCLUDED.model, "
                "trace_url = EXCLUDED.trace_url, created_at = now() WHERE diagnoses.source = 'template'",
                (
                    bundle.incident_id,
                    h,
                    d.reason,
                    d.root_cause,
                    d.probable_solution,
                    d.confidence,
                    "llm" if d.source == "llm" else "template",
                    d.model,
                    d.trace_url,
                ),
            )
    except psycopg.Error:
        log.exception("could not store diagnosis for %s", bundle.incident_id)


def ensure_diagnosis(conn: psycopg.Connection, bundle: EvidenceBundle) -> Diagnosis:
    """Idempotent. Hash the bundle; return the cached row if present, else call the diagnoser, store, return.

    Never raises for model problems: any failure or a 10 s timeout yields the template diagnosis.
    """
    mode = get_settings().agent_mode
    h = context_hash(bundle)
    row = conn.execute(
        f"SELECT {_COLS} FROM diagnoses WHERE incident_id = %s AND context_hash = %s", (bundle.incident_id, h)
    ).fetchone()
    # A stored template row is a fallback from a failed call: retry the model, except when no model is in use.
    if row and (row["source"] != "template" or mode != "live"):
        return _to_diagnosis(row, cached=True)

    if mode == "cache_only":
        latest = latest_diagnosis(conn, bundle.incident_id)
        if latest is None:
            return StubDiagnoser().diagnose(bundle)
        return latest.model_copy(update={"source": "cache" if latest.source == "llm" else latest.source})

    if mode == "stub":
        diagnosis = StubDiagnoser().diagnose(bundle)
    else:
        try:
            diagnosis = _call_live(bundle)
        except Exception as e:
            log.warning(
                "agent failed for %s (%s: %s); using template", bundle.incident_id, type(e).__name__, e
            )
            diagnosis = StubDiagnoser().diagnose(bundle)
    _store(conn, bundle, h, diagnosis)
    return diagnosis


def latest_diagnosis(conn: psycopg.Connection, incident_id: str) -> Diagnosis | None:
    row = conn.execute(
        f"SELECT {_COLS} FROM diagnoses WHERE incident_id = %s ORDER BY diagnosis_id DESC LIMIT 1",
        (incident_id,),
    ).fetchone()
    return _to_diagnosis(row, cached=False) if row else None
