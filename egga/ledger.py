from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvidenceSourceType(str, Enum):
    RETRIEVAL = "retrieval"
    TOOL_OUTPUT = "tool_output"
    PRIOR_STATE = "prior_state"
    MODEL_INFERENCE = "model_inference"


class ClaimStatus(str, Enum):
    VERIFIED = "verified"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    ASSUMPTION = "assumption"
    NEEDS_REVIEW = "needs_review"


def _deep_freeze(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _deep_freeze(value.model_dump(mode="python"))
    if isinstance(value, MappingProxyType):
        return value
    if isinstance(value, dict):
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if isinstance(value, list | tuple):
        return tuple(_deep_freeze(item) for item in value)
    if isinstance(value, set | frozenset):
        return frozenset(_deep_freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class ContradictionRule:
    """Structured incompatibility rule for machine-readable ledger values."""

    field_path: str
    comparator: Callable[[Any, Any], bool]
    node_ids: tuple[str, ...] | None = None


class LedgerEntry(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    id: str
    content: str
    node_id: str
    field_path: str
    value: Any
    evidence_links: tuple[str, ...] = Field(default_factory=tuple)
    source_type: EvidenceSourceType
    status: ClaimStatus
    ts: datetime
    supersedes: str | None = None

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "value", _deep_freeze(self.value))
        object.__setattr__(self, "evidence_links", tuple(self.evidence_links))


def find_contradictions(
    entries: Sequence[Any],
    rules: Sequence[ContradictionRule],
) -> list[tuple[Any, Any]]:
    """Find structured contradictions only.

    This helper compares declared `field_path` values using explicit comparator
    functions. Semantic contradiction detection over natural language is out of
    scope; producers should mark such cases as NEEDS_REVIEW instead.
    """

    contradictions: list[tuple[Any, Any]] = []
    for rule in rules:
        scoped = [
            entry
            for entry in entries
            if getattr(entry, "field_path", None) == rule.field_path
            and (rule.node_ids is None or getattr(entry, "node_id", None) in rule.node_ids)
        ]
        for left_index, left in enumerate(scoped):
            for right in scoped[left_index + 1 :]:
                if getattr(left, "id", None) == getattr(right, "id", None):
                    continue
                if rule.comparator(getattr(left, "value"), getattr(right, "value")):
                    contradictions.append((left, right))
    return contradictions


class EvidenceLedger:
    """Append-only in-memory evidence ledger."""

    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []
        self._superseded_ids: set[str] = set()

    @property
    def entries(self) -> tuple[LedgerEntry, ...]:
        return tuple(self._entries)

    @property
    def superseded_ids(self) -> frozenset[str]:
        return frozenset(self._superseded_ids)

    def add_entry(self, entry: LedgerEntry) -> LedgerEntry:
        if any(existing.id == entry.id for existing in self._entries):
            raise ValueError(f"ledger entry id already exists: {entry.id}")
        self._entries.append(entry)
        return entry

    def supersede(self, old_id: str, new_entry: LedgerEntry) -> LedgerEntry:
        if old_id in self._superseded_ids:
            raise ValueError(f"ledger entry is already superseded: {old_id}")
        if not any(entry.id == old_id for entry in self._entries):
            raise ValueError(f"cannot supersede missing ledger entry: {old_id}")
        updated = new_entry.model_copy(update={"supersedes": old_id})
        self.add_entry(updated)
        self._superseded_ids.add(old_id)
        return updated

    def entries_by_node(self, node_id: str) -> tuple[LedgerEntry, ...]:
        return tuple(entry for entry in self._entries if entry.node_id == node_id)

    def unsupported(self) -> tuple[LedgerEntry, ...]:
        return tuple(
            entry
            for entry in self._entries
            if entry.status == ClaimStatus.UNSUPPORTED and entry.id not in self._superseded_ids
        )

    def active_entries(self) -> tuple[LedgerEntry, ...]:
        return tuple(entry for entry in self._entries if entry.id not in self._superseded_ids)

    def contradictions(
        self,
        rules: Sequence[ContradictionRule],
    ) -> list[tuple[LedgerEntry, LedgerEntry]]:
        """Return structured contradictions among active entries.

        Semantic contradiction detection over free-text content is intentionally
        out of scope for EGGA. Natural-language uncertainty should be represented
        by NEEDS_REVIEW status before admission.
        """

        return find_contradictions(self.active_entries(), rules)
