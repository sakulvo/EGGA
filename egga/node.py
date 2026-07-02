from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel

from egga.contracts import NodeContract
from egga.projections import FrozenStateProjection


class AgentNode(ABC):
    contract: NodeContract

    @abstractmethod
    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        """Return a candidate output conforming to the node contract."""

        raise NotImplementedError
