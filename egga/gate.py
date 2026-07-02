from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from egga.contracts import ClaimCandidate, NodeContract
from egga.ledger import ClaimStatus, ContradictionRule, LedgerEntry, find_contradictions
from egga.projections import FrozenStateProjection


class GateDecision(str, Enum):
    PASS = "pass"
    REPAIR = "repair"
    ESCALATE = "escalate"
    STOP = "stop"


class GateEvaluation(BaseModel):
    model_config = ConfigDict(frozen=True)

    decision: GateDecision
    reason: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class VerificationGate(ABC):
    @abstractmethod
    def evaluate(
        self,
        state_view: FrozenStateProjection,
        candidate: BaseModel,
        claim_candidates: Sequence[ClaimCandidate],
        contract: NodeContract,
        active_entries: Sequence[LedgerEntry],
    ) -> GateEvaluation:
        raise NotImplementedError


class DefaultVerificationGate(VerificationGate):
    def __init__(self, rules: Sequence[ContradictionRule] = ()) -> None:
        self._rules = tuple(rules)

    @property
    def rules(self) -> tuple[ContradictionRule, ...]:
        return self._rules

    def evaluate(
        self,
        state_view: FrozenStateProjection,
        candidate: BaseModel,
        claim_candidates: Sequence[ClaimCandidate],
        contract: NodeContract,
        active_entries: Sequence[LedgerEntry],
    ) -> GateEvaluation:
        del state_view
        try:
            contract.output_schema.model_validate(candidate.model_dump(warnings=False))
        except Exception as exc:
            return GateEvaluation(
                decision=GateDecision.REPAIR,
                reason=f"candidate does not conform to output schema: {exc}",
            )

        for claim in claim_candidates:
            if claim.status == ClaimStatus.UNSUPPORTED:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"claim '{claim.field_path}' is marked unsupported",
                )
            if claim.status in {ClaimStatus.CONTRADICTED, ClaimStatus.NEEDS_REVIEW}:
                return GateEvaluation(
                    decision=GateDecision.ESCALATE,
                    reason=f"claim '{claim.field_path}' requires human review",
                )

        active_ids = {entry.id for entry in active_entries}
        candidates_by_path = {claim.field_path: claim for claim in claim_candidates}
        for field_path in contract.required_evidence_for:
            claim = candidates_by_path.get(field_path)
            if claim is None:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"required evidence field '{field_path}' produced no claim",
                )
            if not claim.evidence_links:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"claim '{field_path}' is missing required evidence links",
                )
            missing = [link for link in claim.evidence_links if link not in active_ids]
            if missing:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"claim '{field_path}' references unknown evidence ids: {missing}",
                )

        assumption_paths = set(contract.assumption_fields)
        for claim in claim_candidates:
            if claim.field_path in assumption_paths and claim.status != ClaimStatus.ASSUMPTION:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"assumption field '{claim.field_path}' was not tagged as ASSUMPTION",
                )
            if claim.field_path not in assumption_paths and claim.status == ClaimStatus.ASSUMPTION:
                return GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"claim field '{claim.field_path}' was incorrectly tagged as ASSUMPTION",
                )

        contradictions = find_contradictions([*active_entries, *claim_candidates], self._rules)
        if contradictions:
            return GateEvaluation(
                decision=GateDecision.ESCALATE,
                reason="structured contradiction detected",
                details={"count": len(contradictions)},
            )

        return GateEvaluation(decision=GateDecision.PASS, reason="all structural checks passed")
