"""Top-level AgentIR workflow manifest."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from agentir.ir.nodes import WorkflowNode

WorkflowStatus = Literal["draft", "built", "pending_approval", "published", "deprecated"]


class BlockRef(BaseModel):
    """Catalog entry pointing at one block version used by a workflow."""

    block_id: str
    block_version: str
    kind: Literal["agent", "tool", "hitl"]


class WorkflowDefinition(BaseModel):
    """Published or in-progress workflow manifest. This is the source of truth."""

    workflow_id: str = Field(..., min_length=1)
    workflow_version: str = Field(default="1.0.0", min_length=1)
    name: str = Field(..., min_length=1)
    description: str = ""
    status: WorkflowStatus = "draft"
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    output_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    blocks: list[BlockRef] = Field(default_factory=list)
    root: WorkflowNode
