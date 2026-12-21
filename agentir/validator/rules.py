"""Deterministic validation rules for AgentIR manifests."""

from __future__ import annotations

from dataclasses import dataclass

from agentir.ir.models import WorkflowDefinition
from agentir.ir.nodes import (
    AgentNode,
    ConditionNode,
    HitlNode,
    SequenceNode,
    ParallelNode,
    SubWorkflowNode,
    ToolNode,
)
from agentir.ir.walk import iter_leaves, iter_nodes


@dataclass
class ValidationError:
    code: str
    message: str
    path: str = ""

    def __str__(self) -> str:
        loc = f" at '{self.path}'" if self.path else ""
        return f"[{self.code}]{loc}: {self.message}"


def validate_structure(workflow: WorkflowDefinition) -> list[ValidationError]:
    errors: list[ValidationError] = []
    for node, path in iter_nodes(workflow.root):
        if isinstance(node, SequenceNode) and not node.steps:
            errors.append(ValidationError("EMPTY_SEQUENCE", "Sequence node has no steps", path))
        if isinstance(node, ParallelNode) and len(node.branches) < 1:
            errors.append(ValidationError("EMPTY_PARALLEL", "Parallel node has no branches", path))
        if isinstance(node, ConditionNode) and not node.expression.strip():
            errors.append(ValidationError("EMPTY_EXPRESSION", "Condition expression must not be empty", path))
    return errors


def validate_block_catalog(workflow: WorkflowDefinition) -> list[ValidationError]:
    errors: list[ValidationError] = []
    seen: set[str] = set()
    catalog = {(item.block_id, item.block_version, item.kind) for item in workflow.blocks}
    for leaf, path in iter_leaves(workflow.root):
        if leaf.block_id in seen:
            errors.append(ValidationError("DUPLICATE_BLOCK", f"block_id '{leaf.block_id}' is duplicated", path))
        seen.add(leaf.block_id)
        key = (leaf.block_id, leaf.block_version, leaf.type)
        if key not in catalog:
            errors.append(
                ValidationError(
                    "BLOCK_NOT_CATALOGUED",
                    f"block '{leaf.block_id}' version '{leaf.block_version}' is missing from blocks[]",
                    path,
                )
            )
        if isinstance(leaf, AgentNode) and not leaf.instruction.strip():
            errors.append(ValidationError("EMPTY_INSTRUCTION", "Agent block requires an instruction", path))
        if isinstance(leaf, HitlNode) and not leaf.prompt.strip():
            errors.append(ValidationError("EMPTY_PROMPT", "HITL block requires a prompt", path))
    return errors


def validate_bindings(
    workflow: WorkflowDefinition,
    providers: set[str] | None,
    tools: set[str] | None,
) -> list[ValidationError]:
    errors: list[ValidationError] = []
    for leaf, path in iter_leaves(workflow.root):
        if isinstance(leaf, AgentNode) and providers is not None and leaf.provider not in providers:
            errors.append(ValidationError("PROVIDER_NOT_FOUND", f"Provider '{leaf.provider}' is not registered", path))
        if isinstance(leaf, ToolNode) and tools is not None and leaf.tool not in tools:
            errors.append(ValidationError("TOOL_NOT_FOUND", f"Tool '{leaf.tool}' is not registered", path))
    return errors


def validate_subworkflows(
    workflow: WorkflowDefinition,
    published_ids: set[str] | None,
) -> list[ValidationError]:
    if published_ids is None:
        return []
    errors: list[ValidationError] = []
    for node, path in iter_nodes(workflow.root):
        if isinstance(node, SubWorkflowNode) and node.workflow not in published_ids:
            errors.append(
                ValidationError("SUBWORKFLOW_NOT_FOUND", f"Sub-workflow '{node.workflow}' is not published", path)
            )
    return errors


def validate_depth(workflow: WorkflowDefinition, max_depth: int = 20) -> list[ValidationError]:
    def depth(node: object) -> int:
        from agentir.ir.nodes import LoopNode

        if isinstance(node, SequenceNode):
            return 1 + max((depth(step) for step in node.steps), default=0)
        if isinstance(node, ParallelNode):
            return 1 + max((depth(branch) for branch in node.branches), default=0)
        if isinstance(node, ConditionNode):
            return 1 + max(depth(node.true_branch), depth(node.false_branch))
        if isinstance(node, LoopNode):
            return 1 + depth(node.body)
        return 1

    value = depth(workflow.root)
    if value > max_depth:
        return [ValidationError("MAX_DEPTH_EXCEEDED", f"Workflow depth {value} exceeds maximum {max_depth}")]
    return []
