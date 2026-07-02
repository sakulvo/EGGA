from __future__ import annotations

from collections.abc import Sequence
from types import MappingProxyType, UnionType
from typing import Any, Generic, TypeVar, get_args, get_origin

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from egga.ledger import ClaimStatus, EvidenceSourceType

T = TypeVar("T")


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


def _json_thaw(value: Any) -> Any:
    if isinstance(value, MappingProxyType):
        return {key: _json_thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_thaw(item) for item in value]
    if isinstance(value, frozenset):
        return sorted(_json_thaw(item) for item in value)
    return value


class ClaimValue(BaseModel, Generic[T]):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    value: T
    statement: str | None = None
    evidence_links: tuple[str, ...] = Field(default_factory=tuple)
    source_type: EvidenceSourceType = EvidenceSourceType.MODEL_INFERENCE
    status: ClaimStatus | None = None

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "value", _deep_freeze(self.value))
        object.__setattr__(self, "evidence_links", tuple(self.evidence_links))

    @field_serializer("value", when_used="json")
    def _serialize_value(self, value: Any) -> Any:
        return _json_thaw(value)


class ClaimCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    content: str
    field_path: str
    value: Any
    is_assumption: bool
    evidence_links: tuple[str, ...] = Field(default_factory=tuple)
    source_type: EvidenceSourceType
    status: ClaimStatus
    node_id: str | None = None

    def model_post_init(self, __context: Any) -> None:
        object.__setattr__(self, "value", _deep_freeze(self.value))
        object.__setattr__(self, "evidence_links", tuple(self.evidence_links))


def _unwrap_model_type(annotation: Any) -> Any:
    origin = get_origin(annotation)
    if origin in {UnionType, getattr(__import__("typing"), "Union")}:
        non_none = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(non_none) == 1:
            return _unwrap_model_type(non_none[0])
    return origin or annotation


def _field_annotation(schema: type[BaseModel], path: str) -> Any:
    current: Any = schema
    annotation: Any = None
    for part in path.split("."):
        current = _unwrap_model_type(current)
        if not isinstance(current, type) or not issubclass(current, BaseModel):
            raise ValueError(f"field path '{path}' cannot be resolved through non-model field")
        if part not in current.model_fields:
            raise ValueError(f"field path '{path}' does not exist on {current.__name__}")
        annotation = current.model_fields[part].annotation
        current = annotation
    return annotation


def _is_claim_value_annotation(annotation: Any) -> bool:
    origin = get_origin(annotation)
    target = origin or annotation
    return isinstance(target, type) and issubclass(target, ClaimValue)


def _resolve_attr_path(model: BaseModel, path: str) -> Any:
    current: Any = model
    for part in path.split("."):
        if isinstance(current, BaseModel):
            if not hasattr(current, part):
                raise ValueError(f"field path '{path}' does not exist on output")
            current = getattr(current, part)
        elif isinstance(current, dict):
            if part not in current:
                raise ValueError(f"field path '{path}' does not exist on output")
            current = current[part]
        else:
            raise ValueError(f"field path '{path}' cannot be resolved through {type(current).__name__}")
    return current


class NodeContract(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    node_id: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    allowed_tools: tuple[str, ...] = Field(default_factory=tuple)
    claim_fields: tuple[str, ...] = Field(default_factory=tuple)
    assumption_fields: tuple[str, ...] = Field(default_factory=tuple)
    required_evidence_for: tuple[str, ...] = Field(default_factory=tuple)
    retry_policy_id: str = "default"

    @model_validator(mode="after")
    def _validate_paths(self) -> NodeContract:
        overlap = set(self.claim_fields) & set(self.assumption_fields)
        if overlap:
            raise ValueError(f"fields cannot be both claims and assumptions: {sorted(overlap)}")

        unknown_required = set(self.required_evidence_for) - set(self.claim_fields)
        if unknown_required:
            raise ValueError(
                "required_evidence_for must reference claim_fields only: "
                f"{sorted(unknown_required)}"
            )

        for path in (*self.claim_fields, *self.assumption_fields):
            annotation = _field_annotation(self.output_schema, path)
            if not _is_claim_value_annotation(annotation):
                raise ValueError(f"declared claim field '{path}' must be a ClaimValue[...]")
        return self

    def extract_claims(self, output: BaseModel) -> list[ClaimCandidate]:
        validated = self.output_schema.model_validate(output.model_dump(warnings=False))
        candidates: list[ClaimCandidate] = []

        for path in self.claim_fields:
            candidates.append(self._candidate_from_path(validated, path, is_assumption=False))
        for path in self.assumption_fields:
            candidates.append(self._candidate_from_path(validated, path, is_assumption=True))

        return candidates

    def _candidate_from_path(
        self,
        output: BaseModel,
        path: str,
        *,
        is_assumption: bool,
    ) -> ClaimCandidate:
        value = _resolve_attr_path(output, path)
        if not isinstance(value, ClaimValue):
            raise ValueError(f"declared field '{path}' must contain a ClaimValue instance")

        status = ClaimStatus.ASSUMPTION if is_assumption else value.status or ClaimStatus.VERIFIED
        content = value.statement or f"{path}={value.value!r}"
        return ClaimCandidate(
            content=content,
            field_path=path,
            value=value.value,
            is_assumption=is_assumption,
            evidence_links=value.evidence_links,
            source_type=value.source_type,
            status=status,
            node_id=self.node_id,
        )
