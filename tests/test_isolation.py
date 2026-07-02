from __future__ import annotations

import inspect
from typing import get_type_hints

import pytest
from pydantic import BaseModel

from egga.node import AgentNode
from egga.projections import FrozenStateProjection
from egga.state import SharedState


class ProjectionInput(BaseModel):
    task: str
    plan: list[str]
    retry_count: dict[str, int]
    claim_index: dict[str, dict[str, str]]


def test_frozen_state_projection_blocks_mutation() -> None:
    state = SharedState(
        task="demo",
        plan=["inspect"],
        retry_count={"node": 1},
        claim_index={"source": {"claim": "entry-1"}},
    )

    view = FrozenStateProjection(state, ProjectionInput)

    assert view.get("task") == "demo"
    assert view.get("plan") == ("inspect",)
    assert view.get("claim_index.source.claim") == "entry-1"

    with pytest.raises(AttributeError):
        view.task = "changed"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        view.get("plan").append("changed")  # type: ignore[attr-defined]

    with pytest.raises(TypeError):
        view.get("retry_count")["node"] = 2


def test_agent_node_run_signature_only_accepts_projection() -> None:
    signature = inspect.signature(AgentNode.run)
    parameters = list(signature.parameters.values())

    assert [parameter.name for parameter in parameters] == ["self", "state_view"]
    assert get_type_hints(AgentNode.run)["state_view"] is FrozenStateProjection
