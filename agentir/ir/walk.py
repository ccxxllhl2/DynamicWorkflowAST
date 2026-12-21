"""Tree walk helpers for manifests."""

from __future__ import annotations

from collections.abc import Iterator

from agentir.ir.nodes import (
    AgentNode,
    ConditionNode,
    HitlNode,
    LoopNode,
    ParallelNode,
    SequenceNode,
    SubWorkflowNode,
    ToolNode,
    WorkflowNode,
)

LeafNode = AgentNode | ToolNode | HitlNode


def iter_nodes(node: WorkflowNode, path: str = "root") -> Iterator[tuple[WorkflowNode, str]]:
    yield node, path
    if isinstance(node, SequenceNode):
        for index, step in enumerate(node.steps):
            yield from iter_nodes(step, f"{path}.steps[{index}]")
    elif isinstance(node, ParallelNode):
        for index, branch in enumerate(node.branches):
            yield from iter_nodes(branch, f"{path}.branches[{index}]")
    elif isinstance(node, ConditionNode):
        yield from iter_nodes(node.true_branch, f"{path}.true_branch")
        yield from iter_nodes(node.false_branch, f"{path}.false_branch")
    elif isinstance(node, LoopNode):
        yield from iter_nodes(node.body, f"{path}.body")


def iter_leaves(node: WorkflowNode) -> Iterator[tuple[LeafNode, str]]:
    for current, path in iter_nodes(node):
        if isinstance(current, (AgentNode, ToolNode, HitlNode)):
            yield current, path


def replace_leaf(node: WorkflowNode, block_id: str, replacement: LeafNode) -> WorkflowNode:
    """Return a new tree with the matching leaf replaced. Does not mutate input."""
    if isinstance(node, (AgentNode, ToolNode, HitlNode)):
        return replacement if node.block_id == block_id else node
    if isinstance(node, SequenceNode):
        return node.model_copy(
            update={"steps": [replace_leaf(step, block_id, replacement) for step in node.steps]}
        )
    if isinstance(node, ParallelNode):
        return node.model_copy(
            update={
                "branches": [replace_leaf(branch, block_id, replacement) for branch in node.branches]
            }
        )
    if isinstance(node, ConditionNode):
        return node.model_copy(
            update={
                "true_branch": replace_leaf(node.true_branch, block_id, replacement),
                "false_branch": replace_leaf(node.false_branch, block_id, replacement),
            }
        )
    if isinstance(node, LoopNode):
        return node.model_copy(update={"body": replace_leaf(node.body, block_id, replacement)})
    if isinstance(node, SubWorkflowNode):
        return node
    raise TypeError(f"unsupported node: {type(node)!r}")
