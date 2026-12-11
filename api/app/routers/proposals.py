"""Learning loop API: checks and proposals. Owner: Session 2 (storage, approve and confirm), Session 3 (the agent that writes proposals).

The director ships these as stubs so the contract and the frontend types exist. Lists are empty and actions answer 501
until the owner replaces the bodies. Do not change the response models: ask the director.
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.schemas import Check, Proposal, ProposalConfirm, ProposalDecision

router = APIRouter(prefix="/api", tags=["learning"])


@router.get("/checks", response_model=list[Check])
def list_checks(as_of: datetime | None = None) -> list[Check]:
    return []


@router.get("/proposals", response_model=list[Proposal])
def list_proposals(
    as_of: datetime | None = None, status: str | None = None, incident_id: str | None = None
) -> list[Proposal]:
    return []


@router.get("/proposals/{proposal_id}", response_model=Proposal)
def get_proposal(proposal_id: str, as_of: datetime | None = None) -> Proposal:
    raise HTTPException(404, "proposal not found")


@router.post("/proposals/{proposal_id}/approve", response_model=Proposal)
def approve(proposal_id: str, body: ProposalDecision) -> Proposal:
    raise HTTPException(501, "not implemented yet")


@router.post("/proposals/{proposal_id}/reject", response_model=Proposal)
def reject(proposal_id: str, body: ProposalDecision) -> Proposal:
    raise HTTPException(501, "not implemented yet")


@router.post("/proposals/{proposal_id}/confirm", response_model=Proposal)
def confirm(proposal_id: str, body: ProposalConfirm) -> Proposal:
    raise HTTPException(501, "not implemented yet")
