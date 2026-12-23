"""AgentIR workflow nodes.

Leaf nodes are versioned blocks. Control-flow nodes carry no model calls.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class BlockFields(BaseModel):
    """Shared identity and contract for an executable block."""

    block_id: str = Field(..., min_length=1, description="Stable block id inside a workflow")
    block_version: str = Field(default="1.0.0", min_length=1)
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    output_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    idempotency_key: str = Field(
        default="{run_id}:{block_id}:{block_version}",
        description="Template used by Activities to suppress duplicate side effects",
    )
    timeout_seconds: int = Field(default=60, gt=0)
    max_attempts: int = Field(default=3, gt=0)


class AgentNode(BlockFields):
    """Invoke a registered Agent Provider."""

    type: Literal["agent"] = "agent"
    provider: str = Field(..., min_length=1, description="Registered provider id")
    instruction: str = Field(default="", description="Block instruction for this invocation")


class ToolNode(BlockFields):
    """Invoke a whitelisted tool."""

    type: Literal["tool"] = "tool"
    tool: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class HitlNode(BlockFields):
    """Wait for a human decision. Executed as a Temporal signal, not a model call."""

    type: Literal["hitl"] = "hitl"
    prompt: str = Field(..., min_length=1)


class SequenceNode(BaseModel):
    type: Literal["sequence"] = "sequence"
    steps: list[WorkflowNode] = Field(default_factory=list)


class ParallelNode(BaseModel):
    type: Literal["parallel"] = "parallel"
    branches: list[WorkflowNode] = Field(default_factory=list)


class ConditionNode(BaseModel):
    type: Literal["condition"] = "condition"
    expression: str = Field(..., description="Deterministic expression over the run context")
    true_branch: WorkflowNode
    false_branch: WorkflowNode


class LoopNode(BaseModel):
    type: Literal["loop"] = "loop"
    max_iterations: int = Field(..., gt=0)
    until: str = Field(default="", description="Stop the loop when this expression is true")
    body: WorkflowNode


class SubWorkflowNode(BaseModel):
    type: Literal["subworkflow"] = "subworkflow"
    workflow: str = Field(..., min_length=1, description="Published workflow id")
    workflow_version: str = Field(default="", description="Pinned version; empty means latest published")
    params: dict[str, str] = Field(default_factory=dict)


WorkflowNode = Annotated[
    AgentNode
    | ToolNode
    | HitlNode
    | SequenceNode
    | ParallelNode
    | ConditionNode
    | LoopNode
    | SubWorkflowNode,
    Field(discriminator="type"),
]

SequenceNode.model_rebuild()
ParallelNode.model_rebuild()
ConditionNode.model_rebuild()
LoopNode.model_rebuild()

LEAF_TYPES = (AgentNode, ToolNode, HitlNode)
