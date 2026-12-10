"""OWNER: Session 3. Persistence around the agent. Scaffold stubs: no database yet."""

import psycopg

from app.agent.interface import EvidenceBundle, get_diagnoser
from app.schemas import Diagnosis


def ensure_diagnosis(conn: psycopg.Connection, bundle: EvidenceBundle) -> Diagnosis:
    """Idempotent. Hash the bundle; return the cached row if present, else call the diagnoser, store, return."""
    return get_diagnoser().diagnose(bundle)


def latest_diagnosis(conn: psycopg.Connection, incident_id: str) -> Diagnosis | None:
    return None
