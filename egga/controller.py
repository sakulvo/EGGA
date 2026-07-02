from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from egga.contracts import ClaimCandidate
from egga.gate import GateDecision, GateEvaluation, VerificationGate
from egga.ledger import ClaimStatus, EvidenceLedger, LedgerEntry
from egga.node import AgentNode
from egga.projections import FrozenStateProjection
from egga.repair import RepairPolicy
from egga.state import HistoryEntry, SharedState


def _now() -> datetime:
    return datetime.now(timezone.utc)


class RejectionRecord(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    node_id: str
    decision: GateDecision
    reason: str
    ts: datetime
    claim_candidates: tuple[ClaimCandidate, ...] = Field(default_factory=tuple)
    error: str | None = None


class RunResult(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    state: SharedState
    ledger: EvidenceLedger
    terminal_decision: GateDecision
    stop_reason: str = ""
    human_review_required: bool = False
    rejections: tuple[RejectionRecord, ...] = Field(default_factory=tuple)


class GraphController:
    """Reference monitor for EGGA.

    Durable persistence is out of scope for this in-memory prototype.
    """

    def __init__(
        self,
        nodes: Mapping[str, AgentNode],
        edges: Mapping[str, str | None],
        entry_node: str,
        gate: VerificationGate,
        repair_policy: RepairPolicy,
    ) -> None:
        self.nodes = dict(nodes)
        self.edges = dict(edges)
        self.entry_node = entry_node
        self.gate = gate
        self.repair_policy = repair_policy
        self._validate_graph()

    def _validate_graph(self) -> None:
        if self.entry_node not in self.nodes:
            raise ValueError(f"entry node is not defined: {self.entry_node}")

        node_ids = set(self.nodes)
        edge_keys = set(self.edges)
        if edge_keys != node_ids:
            missing = sorted(node_ids - edge_keys)
            unknown = sorted(edge_keys - node_ids)
            raise ValueError(f"edges must match nodes; missing={missing}, unknown={unknown}")

        contract_ids: set[str] = set()
        for node_id, node in self.nodes.items():
            if node.contract.node_id != node_id:
                raise ValueError(
                    f"node key '{node_id}' does not match contract id '{node.contract.node_id}'"
                )
            if node.contract.node_id in contract_ids:
                raise ValueError(f"duplicate contract id: {node.contract.node_id}")
            contract_ids.add(node.contract.node_id)

        for source, target in self.edges.items():
            if target is not None and target not in self.nodes:
                raise ValueError(f"edge from '{source}' points to missing node '{target}'")

        visited: set[str] = set()
        current: str | None = self.entry_node
        while current is not None:
            if current in visited:
                raise ValueError(f"single-successor graph contains a cycle at '{current}'")
            visited.add(current)
            current = self.edges[current]

        unreachable = sorted(node_ids - visited)
        if unreachable:
            raise ValueError(f"nodes are unreachable from entry node: {unreachable}")

    def run(self, task: str) -> RunResult:
        state = SharedState(task=task)
        ledger = EvidenceLedger()
        rejections: list[RejectionRecord] = []
        current_node_id: str | None = self.entry_node

        while current_node_id is not None:
            node = self.nodes[current_node_id]
            contract = node.contract
            claim_candidates: list[ClaimCandidate] = []
            error: str | None = None

            try:
                state_view = FrozenStateProjection(state, contract.input_schema)
                raw_candidate = node.run(state_view)
                if not isinstance(raw_candidate, BaseModel):
                    candidate = contract.output_schema.model_validate(raw_candidate)
                else:
                    candidate = contract.output_schema.model_validate(
                        raw_candidate.model_dump(warnings=False)
                    )
                claim_candidates = contract.extract_claims(candidate)
                gate_state_view = FrozenStateProjection(state, SharedState)
                evaluation = self.gate.evaluate(
                    gate_state_view,
                    candidate,
                    claim_candidates,
                    contract,
                    ledger.active_entries(),
                )
            except Exception as exc:
                evaluation = GateEvaluation(
                    decision=GateDecision.REPAIR,
                    reason=f"node execution or validation failed: {exc}",
                )
                error = repr(exc)

            if evaluation.decision == GateDecision.PASS:
                self._commit(current_node_id, candidate, claim_candidates, state, ledger)
                state.history.append(
                    HistoryEntry(
                        node_id=current_node_id,
                        decision=GateDecision.PASS,
                        ts=_now(),
                        reason=evaluation.reason,
                        retry_count=state.retry_count.get(current_node_id, 0),
                    )
                )
                current_node_id = self.edges[current_node_id]
                continue

            if evaluation.decision == GateDecision.REPAIR:
                current_retries = state.retry_count.get(current_node_id, 0)
                if current_retries >= self.repair_policy.max_retries:
                    reason = "retry budget exhausted"
                    state.history.append(
                        HistoryEntry(
                            node_id=current_node_id,
                            decision=GateDecision.STOP,
                            ts=_now(),
                            reason=reason,
                            retry_count=current_retries,
                        )
                    )
                    rejections.append(
                        RejectionRecord(
                            node_id=current_node_id,
                            decision=GateDecision.STOP,
                            reason=reason,
                            ts=_now(),
                            claim_candidates=tuple(claim_candidates),
                            error=error,
                        )
                    )
                    return RunResult(
                        state=state,
                        ledger=ledger,
                        terminal_decision=GateDecision.STOP,
                        stop_reason=reason,
                        rejections=tuple(rejections),
                    )

                next_retry = current_retries + 1
                state.retry_count[current_node_id] = next_retry
                state.history.append(
                    HistoryEntry(
                        node_id=current_node_id,
                        decision=GateDecision.REPAIR,
                        ts=_now(),
                        reason=evaluation.reason,
                        retry_count=next_retry,
                    )
                )
                rejections.append(
                    RejectionRecord(
                        node_id=current_node_id,
                        decision=GateDecision.REPAIR,
                        reason=evaluation.reason,
                        ts=_now(),
                        claim_candidates=tuple(claim_candidates),
                        error=error,
                    )
                )
                continue

            state.history.append(
                HistoryEntry(
                    node_id=current_node_id,
                    decision=evaluation.decision,
                    ts=_now(),
                    reason=evaluation.reason,
                    retry_count=state.retry_count.get(current_node_id, 0),
                )
            )
            rejections.append(
                RejectionRecord(
                    node_id=current_node_id,
                    decision=evaluation.decision,
                    reason=evaluation.reason,
                    ts=_now(),
                    claim_candidates=tuple(claim_candidates),
                    error=error,
                )
            )
            return RunResult(
                state=state,
                ledger=ledger,
                terminal_decision=evaluation.decision,
                stop_reason=evaluation.reason,
                human_review_required=evaluation.decision == GateDecision.ESCALATE,
                rejections=tuple(rejections),
            )

        return RunResult(
            state=state,
            ledger=ledger,
            terminal_decision=GateDecision.PASS,
            stop_reason="terminal edge reached",
            rejections=tuple(rejections),
        )

    def _commit(
        self,
        node_id: str,
        candidate: BaseModel,
        claim_candidates: list[ClaimCandidate],
        state: SharedState,
        ledger: EvidenceLedger,
    ) -> None:
        state.node_outputs[node_id] = candidate.model_dump(mode="json", warnings=False)
        for claim in claim_candidates:
            entry = LedgerEntry(
                id=str(uuid4()),
                content=claim.content,
                node_id=node_id,
                field_path=claim.field_path,
                value=claim.value,
                evidence_links=claim.evidence_links,
                source_type=claim.source_type,
                status=claim.status,
                ts=_now(),
            )
            ledger.add_entry(entry)
            if entry.status == ClaimStatus.ASSUMPTION:
                state.assumptions.append(entry.id)
            else:
                state.claims.append(entry.id)
            state.claim_index.setdefault(node_id, {})[entry.field_path] = entry.id
