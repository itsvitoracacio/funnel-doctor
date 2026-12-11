"""Learning loop API: checks and proposals (SPEC 12). Owner: Session 2 (storage, approve, reject, confirm).

Approve, reject and confirm stamp the simulation frontier (virtual time) like acknowledge and resolve do, and send no
alert. Without DATABASE_URL (CI) the lists are empty and the actions answer 501.
"""

from datetime import UTC, datetime

import psycopg
from fastapi import APIRouter, HTTPException

from app.engine import read
from app.learning import loop, store
from app.pipeline.source import load_snapshot
from app.routers.events import CONN
from app.schemas import Check, Proposal, ProposalConfirm, ProposalDecision

router = APIRouter(prefix="/api", tags=["learning"])


def _at(as_of: datetime | None, conn: psycopg.Connection) -> datetime:
    if as_of is None:
        return read.frontier(conn)
    return as_of.replace(tzinfo=UTC) if as_of.tzinfo is None else as_of.astimezone(UTC)


@router.get("/checks", response_model=list[Check])
def list_checks(as_of: datetime | None = None, conn: psycopg.Connection | None = CONN) -> list[Check]:
    if conn is None:
        return []
    at = _at(as_of, conn)
    return store.list_checks(conn, at, load_snapshot(conn, at))


@router.get("/proposals", response_model=list[Proposal])
def list_proposals(
    as_of: datetime | None = None,
    status: str | None = None,
    incident_id: str | None = None,
    conn: psycopg.Connection | None = CONN,
) -> list[Proposal]:
    if conn is None:
        return []
    return store.list_(conn, _at(as_of, conn), status, incident_id)


@router.get("/proposals/{proposal_id}", response_model=Proposal)
def get_proposal(
    proposal_id: str, as_of: datetime | None = None, conn: psycopg.Connection | None = CONN
) -> Proposal:
    p = store.get(conn, proposal_id, _at(as_of, conn)) if conn is not None else None
    if p is None:
        raise HTTPException(404, "proposal not found at this as_of")
    return p


def _act(conn: psycopg.Connection | None, fn, *args) -> Proposal:
    if conn is None:
        raise HTTPException(501, "needs a database")
    try:
        return fn(conn, *args)
    except loop.LoopError as e:
        raise HTTPException(e.status, e.message) from e


@router.post("/proposals/{proposal_id}/approve", response_model=Proposal)
def approve(proposal_id: str, body: ProposalDecision, conn: psycopg.Connection | None = CONN) -> Proposal:
    return _act(conn, lambda c: loop.approve(c, proposal_id, body.actor, read.frontier(c), body.part))


@router.post("/proposals/{proposal_id}/reject", response_model=Proposal)
def reject(proposal_id: str, body: ProposalDecision, conn: psycopg.Connection | None = CONN) -> Proposal:
    return _act(
        conn, lambda c: loop.reject(c, proposal_id, body.actor, body.reason, read.frontier(c), body.part)
    )


@router.post("/proposals/{proposal_id}/confirm", response_model=Proposal)
def confirm(proposal_id: str, body: ProposalConfirm, conn: psycopg.Connection | None = CONN) -> Proposal:
    return _act(conn, lambda c: loop.confirm(c, proposal_id, body.actor, body.part, read.frontier(c)))
