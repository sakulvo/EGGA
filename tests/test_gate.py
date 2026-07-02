from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel

from egga.contracts import ClaimValue, NodeContract
from egga.gate import DefaultVerificationGate, GateDecision
from egga.ledger import ClaimStatus, ContradictionRule, EvidenceSourceType, LedgerEntry
from egga.projections import FrozenStateProjection
from egga.state import SharedState


class InputSchema(BaseModel):
    task: str


class OutputSchema(BaseModel):
    claim: ClaimValue[str]


def contract(*, required: bool = False) -> NodeContract:
    return NodeContract(
        node_id="node",
        input_schema=InputSchema,
        output_schema=OutputSchema,
        claim_fields=("claim",),
        required_evidence_for=("claim",) if required else (),
    )


def entry(entry_id: str, value: str) -> LedgerEntry:
    return LedgerEntry(
        id=entry_id,
        content=value,
        node_id="source",
        field_path="claim",
        value=value,
        evidence_links=(),
        source_type=EvidenceSourceType.MODEL_INFERENCE,
        status=ClaimStatus.VERIFIED,
        ts=datetime.now(timezone.utc),
    )


def state_view() -> FrozenStateProjection:
    return FrozenStateProjection(SharedState(task="demo"), InputSchema)


def test_default_gate_repairs_missing_required_evidence() -> None:
    node_contract = contract(required=True)
    candidate = OutputSchema(claim=ClaimValue[str](value="new claim"))
    claims = node_contract.extract_claims(candidate)

    evaluation = DefaultVerificationGate().evaluate(
        state_view(),
        candidate,
        claims,
        node_contract,
        active_entries=(),
    )

    assert evaluation.decision == GateDecision.REPAIR
    assert "missing required evidence" in evaluation.reason


def test_default_gate_escalates_structured_contradiction() -> None:
    node_contract = contract()
    candidate = OutputSchema(claim=ClaimValue[str](value="new value"))
    claims = node_contract.extract_claims(candidate)
    gate = DefaultVerificationGate(
        rules=(ContradictionRule(field_path="claim", comparator=lambda left, right: left != right),)
    )

    evaluation = gate.evaluate(
        state_view(),
        candidate,
        claims,
        node_contract,
        active_entries=(entry("accepted", "old value"),),
    )

    assert evaluation.decision == GateDecision.ESCALATE


def test_default_gate_passes_clean_candidate() -> None:
    node_contract = contract(required=True)
    accepted = entry("accepted", "support")
    candidate = OutputSchema(
        claim=ClaimValue[str](value="new value", evidence_links=("accepted",))
    )
    claims = node_contract.extract_claims(candidate)

    evaluation = DefaultVerificationGate().evaluate(
        state_view(),
        candidate,
        claims,
        node_contract,
        active_entries=(accepted,),
    )

    assert evaluation.decision == GateDecision.PASS
