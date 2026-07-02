from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from egga.gate import GateDecision


class HistoryEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str
    decision: GateDecision
    ts: datetime
    reason: str = ""
    retry_count: int | None = None


class SharedState(BaseModel):
    task: str
    plan: list[str] = Field(default_factory=list)
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    tool_outputs: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)
    retry_count: dict[str, int] = Field(default_factory=dict)
    history: list[HistoryEntry] = Field(default_factory=list)
