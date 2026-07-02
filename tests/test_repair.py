from __future__ import annotations

from pydantic import BaseModel

from egga.controller import GraphController
from egga.contracts import ClaimValue, NodeContract
from egga.gate import DefaultVerificationGate, GateDecision
from egga.node import AgentNode
from egga.projections import FrozenStateProjection
from egga.repair import RepairPolicy


class InputSchema(BaseModel):
    task: str


class OutputSchema(BaseModel):
    claim: ClaimValue[str]


CONTRACT = NodeContract(
    node_id="bad",
    input_schema=InputSchema,
    output_schema=OutputSchema,
    claim_fields=("claim",),
    required_evidence_for=("claim",),
)


class AlwaysUnsupportedNode(AgentNode):
    contract = CONTRACT

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        return OutputSchema(claim=ClaimValue[str](value="unsupported"))


def test_retry_counter_increments_and_exhaustion_stops_loop() -> None:
    controller = GraphController(
        nodes={"bad": AlwaysUnsupportedNode()},
        edges={"bad": None},
        entry_node="bad",
        gate=DefaultVerificationGate(),
        repair_policy=RepairPolicy(max_retries=1),
    )

    result = controller.run("demo")

    assert result.terminal_decision == GateDecision.STOP
    assert result.stop_reason == "retry budget exhausted"
    assert result.state.retry_count["bad"] == 1
    assert [entry.decision for entry in result.state.history] == [
        GateDecision.REPAIR,
        GateDecision.STOP,
    ]
