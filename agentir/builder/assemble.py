"""Assemble a framework skeleton and built blocks into a manifest."""

from __future__ import annotations

from typing import Any

from agentir.ir.models import BlockRef, WorkflowDefinition
from agentir.ir.nodes import AgentNode, HitlNode, ToolNode
from agentir.ir.schema import workflow_from_dict


def assemble_workflow(
    workflow_id: str,
    framework: dict[str, Any],
    definitions: dict[str, dict[str, Any]],
    workflow_version: str = "1.0.0",
    status: str = "pending_approval",
) -> WorkflowDefinition:
    root = _materialize(framework["root"], definitions)
    blocks = [
        BlockRef(
            block_id=definition["block_id"],
            block_version=definition.get("block_version", "1.0.0"),
            kind=definition["type"],
        )
        for definition in definitions.values()
    ]
    payload = {
        "workflow_id": workflow_id,
        "workflow_version": workflow_version,
        "name": framework["name"],
        "description": framework.get("description", ""),
        "status": status,
        "input_schema": framework.get("input_schema") or {"type": "object"},
        "output_schema": framework.get("output_schema") or {"type": "object"},
        "blocks": [item.model_dump() for item in blocks],
        "root": root,
    }
    return workflow_from_dict(payload)


def _materialize(node: dict[str, Any], definitions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    kind = node.get("type")
    if kind == "ref":
        block_id = node["block_id"]
        if block_id not in definitions:
            raise KeyError(f"block {block_id} has not been built")
        return definitions[block_id]
    if kind == "sequence":
        return {"type": "sequence", "steps": [_materialize(step, definitions) for step in node.get("steps") or []]}
    if kind == "parallel":
        return {
            "type": "parallel",
            "branches": [_materialize(branch, definitions) for branch in node.get("branches") or []],
        }
    if kind == "condition":
        return {
            "type": "condition",
            "expression": node["expression"],
            "true_branch": _materialize(node["true_branch"], definitions),
            "false_branch": _materialize(node["false_branch"], definitions),
        }
    if kind == "loop":
        return {
            "type": "loop",
            "max_iterations": int(node.get("max_iterations") or 5),
            "until": node.get("until") or "",
            "body": _materialize(node["body"], definitions),
        }
    if kind == "subworkflow":
        return node
    # Already a concrete leaf.
    if kind in {"agent", "tool", "hitl"}:
        model = {"agent": AgentNode, "tool": ToolNode, "hitl": HitlNode}[kind]
        return model.model_validate(node).model_dump()
    raise ValueError(f"unsupported framework node: {kind}")
