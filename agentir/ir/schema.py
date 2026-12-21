"""Serialization helpers for AgentIR manifests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentir.ir.models import WorkflowDefinition
from agentir.ir.nodes import WorkflowNode


def workflow_to_dict(workflow: WorkflowDefinition) -> dict[str, Any]:
    return workflow.model_dump(mode="python")


def workflow_to_json(workflow: WorkflowDefinition, indent: int = 2) -> str:
    return workflow.model_dump_json(indent=indent)


def workflow_from_dict(data: dict[str, Any]) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(data)


def workflow_from_json(json_str: str) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate_json(json_str)


def workflow_from_file(path: str | Path) -> WorkflowDefinition:
    return workflow_from_json(Path(path).read_text(encoding="utf-8"))


def workflow_to_file(workflow: WorkflowDefinition, path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(workflow_to_json(workflow), encoding="utf-8")


def node_to_dict(node: WorkflowNode) -> dict[str, Any]:
    return node.model_dump(mode="python")


def generate_json_schema() -> dict[str, Any]:
    return WorkflowDefinition.model_json_schema()


def bump_patch(version: str) -> str:
    parts = version.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise ValueError(f"version must be MAJOR.MINOR.PATCH, got {version!r}")
    major, minor, patch = (int(part) for part in parts)
    return f"{major}.{minor}.{patch + 1}"
