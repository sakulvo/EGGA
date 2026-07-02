from __future__ import annotations

import copy
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel


def _deep_freeze(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _deep_freeze(value.model_dump(mode="python"))
    if isinstance(value, MappingProxyType):
        return value
    if isinstance(value, Mapping):
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if isinstance(value, list | tuple):
        return tuple(_deep_freeze(item) for item in value)
    if isinstance(value, set | frozenset):
        return frozenset(_deep_freeze(item) for item in value)
    return value


class FrozenStateProjection:
    """Read-only, schema-filtered snapshot of SharedState for node execution."""

    __slots__ = ("_data", "_input_schema")

    def __init__(self, state: BaseModel, input_schema: type[BaseModel]) -> None:
        raw_state = state.model_dump(mode="python")
        subset = {
            field_name: copy.deepcopy(raw_state[field_name])
            for field_name in input_schema.model_fields
            if field_name in raw_state
        }
        missing = set(input_schema.model_fields) - set(subset)
        if missing:
            raise KeyError(f"state projection missing fields required by input schema: {sorted(missing)}")
        validated = input_schema.model_validate(subset)
        object.__setattr__(self, "_data", _deep_freeze(validated.model_dump(mode="python")))
        object.__setattr__(self, "_input_schema", input_schema)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("FrozenStateProjection is read-only")

    def __getitem__(self, field: str) -> Any:
        return self.get(field)

    def __getattr__(self, field: str) -> Any:
        try:
            return self.get(field)
        except KeyError as exc:
            raise AttributeError(field) from exc

    def get(self, field: str) -> Any:
        current: Any = self._data
        for part in field.split("."):
            if isinstance(current, Mapping):
                if part not in current:
                    raise KeyError(f"state projection has no field path '{field}'")
                current = current[part]
            elif isinstance(current, tuple) and part.isdigit():
                index = int(part)
                try:
                    current = current[index]
                except IndexError as exc:
                    raise KeyError(f"state projection has no field path '{field}'") from exc
            else:
                raise KeyError(f"state projection has no field path '{field}'")
        return current

    def model_dump(self) -> dict[str, Any]:
        return dict(self._data)
