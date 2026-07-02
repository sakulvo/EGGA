from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from egga.contracts import ClaimValue
from egga.ledger import EvidenceSourceType
from egga.node import AgentNode
from egga.projections import FrozenStateProjection

from examples.software_maintenance.contracts import (
    IMPACT_ANALYSIS_CONTRACT,
    ISSUE_INTAKE_CONTRACT,
    PATCH_PLANNING_CONTRACT,
    REPOSITORY_RETRIEVAL_CONTRACT,
    REVIEW_CONTRACT,
    TEST_PLANNING_CONTRACT,
    ImpactAnalysisOutput,
    IssueIntakeOutput,
    PatchPlanningOutput,
    RepositoryRetrievalOutput,
    ReviewOutput,
    TestPlanningOutput,
)


class IssueIntakeNode(AgentNode):
    contract = ISSUE_INTAKE_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        task = state_view.get("task")
        return IssueIntakeOutput(
            issue_summary=ClaimValue[str](
                value=f"Bug report normalized for task: {task}",
                statement="The task describes a payment-module bug fix request.",
            )
        )


class RepositoryRetrievalNode(AgentNode):
    contract = REPOSITORY_RETRIEVAL_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        issue_id = state_view.get("claim_index.issue_intake.issue_summary")
        return RepositoryRetrievalOutput(
            repository_context=ClaimValue[str](
                value="payment.py contains PaymentProcessor and payment retry logic.",
                statement="Repository retrieval found payment retry logic in payment.py.",
                evidence_links=(issue_id,),
                source_type=EvidenceSourceType.RETRIEVAL,
            )
        )


class ImpactAnalysisNode(AgentNode):
    contract = IMPACT_ANALYSIS_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        retry_count = state_view.get("retry_count").get("impact_analysis", 0)
        evidence_links: tuple[str, ...] = ()
        if retry_count > 0:
            evidence_links = (state_view.get("claim_index.repository_retrieval.repository_context"),)

        return ImpactAnalysisOutput(
            affected_components=ClaimValue[list[str]](
                value=["payment"],
                statement="The payment component is affected by the reported bug.",
                evidence_links=evidence_links,
            )
        )


class PatchPlanningNode(AgentNode):
    contract = PATCH_PLANNING_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        impact_id = state_view.get("claim_index.impact_analysis.affected_components")
        return PatchPlanningOutput(
            patch_plan=ClaimValue[list[str]](
                value=["update PaymentProcessor retry handling", "preserve existing payment API"],
                statement="Patch planning should update retry handling without changing the public payment API.",
                evidence_links=(impact_id,),
            )
        )


class TestPlanningNode(AgentNode):
    contract = TEST_PLANNING_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        patch_id = state_view.get("claim_index.patch_planning.patch_plan")
        return TestPlanningOutput(
            test_plan=ClaimValue[list[str]](
                value=["unit test retry failure", "regression test successful payment"],
                statement="Tests should cover retry failure and successful payment regression paths.",
                evidence_links=(patch_id,),
            )
        )


class ReviewNode(AgentNode):
    contract = REVIEW_CONTRACT

    def __init__(self, llm_client: Callable[..., Any] | None = None) -> None:
        self.llm_client = llm_client

    def run(self, state_view: FrozenStateProjection) -> BaseModel:
        test_plan_id = state_view.get("claim_index.test_planning.test_plan")
        return ReviewOutput(
            review_summary=ClaimValue[str](
                value="Ready for human code review after payment retry tests pass.",
                statement="The planned patch is reviewable once the payment retry tests pass.",
                evidence_links=(test_plan_id,),
            )
        )
