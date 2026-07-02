from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from egga.contracts import ClaimValue, NodeContract


class IssueIntakeInput(BaseModel):
    task: str


class IssueIntakeOutput(BaseModel):
    issue_summary: ClaimValue[str]


class RepositoryRetrievalInput(BaseModel):
    task: str
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)


class RepositoryRetrievalOutput(BaseModel):
    repository_context: ClaimValue[str]


class ImpactAnalysisInput(BaseModel):
    task: str
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)
    retry_count: dict[str, int] = Field(default_factory=dict)


class ImpactAnalysisOutput(BaseModel):
    affected_components: ClaimValue[list[str]]


class PatchPlanningInput(BaseModel):
    task: str
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)


class PatchPlanningOutput(BaseModel):
    patch_plan: ClaimValue[list[str]]


class TestPlanningInput(BaseModel):
    task: str
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)


class TestPlanningOutput(BaseModel):
    test_plan: ClaimValue[list[str]]


class ReviewInput(BaseModel):
    task: str
    node_outputs: dict[str, Any] = Field(default_factory=dict)
    claim_index: dict[str, dict[str, str]] = Field(default_factory=dict)


class ReviewOutput(BaseModel):
    review_summary: ClaimValue[str]


ISSUE_INTAKE_CONTRACT = NodeContract(
    node_id="issue_intake",
    input_schema=IssueIntakeInput,
    output_schema=IssueIntakeOutput,
    claim_fields=("issue_summary",),
)

REPOSITORY_RETRIEVAL_CONTRACT = NodeContract(
    node_id="repository_retrieval",
    input_schema=RepositoryRetrievalInput,
    output_schema=RepositoryRetrievalOutput,
    claim_fields=("repository_context",),
)

IMPACT_ANALYSIS_CONTRACT = NodeContract(
    node_id="impact_analysis",
    input_schema=ImpactAnalysisInput,
    output_schema=ImpactAnalysisOutput,
    claim_fields=("affected_components",),
    required_evidence_for=("affected_components",),
)

PATCH_PLANNING_CONTRACT = NodeContract(
    node_id="patch_planning",
    input_schema=PatchPlanningInput,
    output_schema=PatchPlanningOutput,
    claim_fields=("patch_plan",),
    required_evidence_for=("patch_plan",),
)

TEST_PLANNING_CONTRACT = NodeContract(
    node_id="test_planning",
    input_schema=TestPlanningInput,
    output_schema=TestPlanningOutput,
    claim_fields=("test_plan",),
    required_evidence_for=("test_plan",),
)

REVIEW_CONTRACT = NodeContract(
    node_id="review",
    input_schema=ReviewInput,
    output_schema=ReviewOutput,
    claim_fields=("review_summary",),
    required_evidence_for=("review_summary",),
)
