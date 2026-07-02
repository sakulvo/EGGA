from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RepairPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_retries: int = Field(default=3, ge=0)
