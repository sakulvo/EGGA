from __future__ import annotations

import pathlib
import sys

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from egga.controller import GraphController, RunResult
from egga.gate import DefaultVerificationGate
from egga.repair import RepairPolicy

from examples.software_maintenance.nodes import (
    ImpactAnalysisNode,
    IssueIntakeNode,
    PatchPlanningNode,
    RepositoryRetrievalNode,
    ReviewNode,
    TestPlanningNode,
)


def build_controller() -> GraphController:
    nodes = {
        "issue_intake": IssueIntakeNode(),
        "repository_retrieval": RepositoryRetrievalNode(),
        "impact_analysis": ImpactAnalysisNode(),
        "patch_planning": PatchPlanningNode(),
        "test_planning": TestPlanningNode(),
        "review": ReviewNode(),
    }
    edges = {
        "issue_intake": "repository_retrieval",
        "repository_retrieval": "impact_analysis",
        "impact_analysis": "patch_planning",
        "patch_planning": "test_planning",
        "test_planning": "review",
        "review": None,
    }
    return GraphController(
        nodes=nodes,
        edges=edges,
        entry_node="issue_intake",
        gate=DefaultVerificationGate(),
        repair_policy=RepairPolicy(max_retries=3),
    )


def print_result(result: RunResult) -> None:
    print("== Terminal ==")
    print(f"decision: {result.terminal_decision.value}")
    print(f"reason: {result.stop_reason}")

    print("\n== History ==")
    for entry in result.state.history:
        print(
            f"{entry.ts.isoformat()} | {entry.node_id} | "
            f"{entry.decision.value} | retry={entry.retry_count} | {entry.reason}"
        )

    print("\n== Rejections ==")
    if not result.rejections:
        print("none")
    for rejection in result.rejections:
        fields = [claim.field_path for claim in rejection.claim_candidates]
        print(
            f"{rejection.node_id} | {rejection.decision.value} | "
            f"{rejection.reason} | fields={fields}"
        )

    print("\n== Final State ==")
    print(result.state.model_dump(mode="json", warnings=False))

    print("\n== Evidence Ledger ==")
    for entry in result.ledger.entries:
        print(
            f"{entry.id} | {entry.node_id}.{entry.field_path} | "
            f"{entry.status.value} | evidence={list(entry.evidence_links)} | {entry.content}"
        )


def main() -> None:
    controller = build_controller()
    result = controller.run("Fix bug in payment module")
    print_result(result)


if __name__ == "__main__":
    main()
