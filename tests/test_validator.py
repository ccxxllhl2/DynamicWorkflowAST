"""Manifest validation."""

from agentir.ir.schema import workflow_from_dict
from agentir.validator import validate_workflow

MANIFEST = {
    "workflow_id": "wf_1",
    "workflow_version": "1.0.0",
    "name": "demo",
    "status": "built",
    "blocks": [{"block_id": "analyze", "block_version": "1.0.0", "kind": "agent"}],
    "root": {
        "type": "agent",
        "block_id": "analyze",
        "block_version": "1.0.0",
        "provider": "local.analyst",
        "instruction": "Analyze",
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
    },
}


def test_valid_manifest() -> None:
    report = validate_workflow(
        workflow_from_dict(MANIFEST),
        providers={"local.analyst"},
        tools=set(),
    )
    assert report.is_valid


def test_unknown_provider_is_rejected() -> None:
    report = validate_workflow(
        workflow_from_dict(MANIFEST),
        providers=set(),
        tools=set(),
    )
    assert not report.is_valid
    assert report.errors[0].code == "PROVIDER_NOT_FOUND"
