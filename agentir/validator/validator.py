"""Deterministic manifest validator. No LLM."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import ValidationError as PydanticValidationError

from agentir.ir.models import WorkflowDefinition
from agentir.ir.schema import workflow_from_dict
from agentir.validator.rules import (
    ValidationError,
    validate_bindings,
    validate_block_catalog,
    validate_depth,
    validate_structure,
    validate_subworkflows,
)


@dataclass
class ValidationReport:
    is_valid: bool
    errors: list[ValidationError] = field(default_factory=list)
    warnings: list[ValidationError] = field(default_factory=list)


def validate_workflow(
    workflow: WorkflowDefinition,
    providers: set[str] | None = None,
    tools: set[str] | None = None,
    published_ids: set[str] | None = None,
    max_depth: int = 20,
) -> ValidationReport:
    errors: list[ValidationError] = []
    errors.extend(validate_structure(workflow))
    errors.extend(validate_block_catalog(workflow))
    errors.extend(validate_bindings(workflow, providers, tools))
    errors.extend(validate_subworkflows(workflow, published_ids))
    errors.extend(validate_depth(workflow, max_depth))
    return ValidationReport(is_valid=not errors, errors=errors)


def validate_workflow_dict(
    data: dict,
    providers: set[str] | None = None,
    tools: set[str] | None = None,
    published_ids: set[str] | None = None,
) -> ValidationReport:
    try:
        workflow = workflow_from_dict(data)
    except PydanticValidationError as exc:
        errors = [
            ValidationError("SCHEMA_ERROR", err["msg"], ".".join(str(part) for part in err["loc"]))
            for err in exc.errors()
        ]
        return ValidationReport(is_valid=False, errors=errors)
    return validate_workflow(workflow, providers, tools, published_ids)
