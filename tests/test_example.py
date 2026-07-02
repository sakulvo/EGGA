from __future__ import annotations

from egga.gate import GateDecision
from examples.software_maintenance.run import build_controller


def test_software_maintenance_example_repairs_then_completes() -> None:
    result = build_controller().run("Fix bug in payment module")

    assert result.terminal_decision == GateDecision.PASS
    assert len(result.ledger.entries) == 6
    assert any(
        entry.node_id == "impact_analysis" and entry.decision == GateDecision.REPAIR
        for entry in result.state.history
    )
    assert any(rejection.node_id == "impact_analysis" for rejection in result.rejections)
