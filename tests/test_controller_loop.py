from __future__ import annotations

from pydantic import BaseModel, Field

from egga.controller import GraphController
from egga.contracts import ClaimValue, NodeContract
from egga.gate import DefaultVerificationGate, GateDecision
from egga.node import AgentNode
from egga.projections import FrozenStateProjection
from egga.repair import RepairPolicy


class StartInput(BaseModel):
    task: str


class StartOutput(BaseModel):
    claim: ClaimValue[str]


class FollowInput(BaseModel):
    task: str
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)
    retry_count: dict[str, int] = Field(default_factory=dict)


class FollowOutput(BaseModel):
    claim: ClaimValue[str]


START_CONTRACT = NodeContract(
    node_id="start",
    input_schema=StartInput,
    output_schema=StartOutput,
    claim_fields=("claim",),
)

FOLLOW_CONTRACT = NodeContract(
    node_id="follow",
    input_schema=FollowInput,
    output_schema=FollowOutput,
    claim_fields=("claim",),
    required_evidence_for=("claim",),
)


class StartNode(AgentNode):
    contract = START_CONTRACT

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        return StartOutput(claim=ClaimValue[str](value="start"))


class FollowNode(AgentNode):
    contract = FOLLOW_CONTRACT

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        start_id = state_view.get("claim_index.start.claim")
        return FollowOutput(claim=ClaimValue[str](value="follow", evidence_links=(start_id,)))


class RepairThenPassNode(AgentNode):
    contract = FOLLOW_CONTRACT

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        retries = state_view.get("retry_count").get("follow", 0)
        links: tuple[str, ...] = ()
        if retries > 0:
            links = (state_view.get("claim_index.start.claim"),)
        return FollowOutput(claim=ClaimValue[str](value="follow", evidence_links=links))


def controller(follow_node: AgentNode) -> GraphController:
    return GraphController(
        nodes={"start": StartNode(), "follow": follow_node},
        edges={"start": "follow", "follow": None},
        entry_node="start",
        gate=DefaultVerificationGate(),
        repair_policy=RepairPolicy(max_retries=2),
    )


def test_controller_runs_pass_chain_to_terminal_success() -> None:
    result = controller(FollowNode()).run("demo")

    assert result.terminal_decision == GateDecision.PASS
    assert result.stop_reason == "terminal edge reached"
    assert len(result.ledger.entries) == 2
    assert result.state.claim_index["start"]["claim"] in result.state.claims
    assert result.state.claim_index["follow"]["claim"] in result.state.claims


def test_controller_repairs_then_passes() -> None:
    result = controller(RepairThenPassNode()).run("demo")

    assert result.terminal_decision == GateDecision.PASS
    assert result.state.retry_count["follow"] == 1
    assert [entry.decision for entry in result.state.history] == [
        GateDecision.PASS,
        GateDecision.REPAIR,
        GateDecision.PASS,
    ]
    assert len(result.rejections) == 1
    assert result.rejections[0].decision == GateDecision.REPAIR
