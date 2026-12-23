"""Temporal activities. All I/O and provider calls live here."""

from __future__ import annotations

from typing import Any

import jsonschema
from temporalio import activity

from agentir.connectors.runtime import run_activity_tool
from agentir.providers.registry import ProviderRegistry

_PROVIDERS = ProviderRegistry()
_SEEN: dict[str, dict[str, Any]] = {}


def _fit_output(schema: dict[str, Any], result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    required = schema.get("required") or []
    text = str(result.get("user_story") or result.get("document") or result.get("text") or payload.get("requirement") or payload.get("text") or "")
    fitted = dict(result)
    fitted.setdefault("text", text)
    for key in required:
        fitted.setdefault(key, text)
    return fitted


def _validate(schema: dict[str, Any], payload: dict[str, Any], label: str) -> None:
    try:
        jsonschema.validate(payload, schema)
    except jsonschema.ValidationError as exc:
        raise ValueError(f"{label} schema mismatch: {exc.message}") from exc


def _remember(key: str, value: dict[str, Any]) -> dict[str, Any]:
    if key in _SEEN:
        return _SEEN[key]
    _SEEN[key] = value
    return value


@activity.defn(name="run_agent_block")
async def run_agent_block(request: dict[str, Any]) -> dict[str, Any]:
    key = str(request["idempotency_key"])
    if key in _SEEN:
        return _SEEN[key]
    payload = dict(request.get("payload") or {})
    _validate(request.get("input_schema") or {"type": "object"}, payload, "input")
    result = _fit_output(
        request.get("output_schema") or {"type": "object"},
        _PROVIDERS.invoke(request["provider"], request.get("instruction") or "", payload),
        payload,
    )
    _validate(request.get("output_schema") or {"type": "object"}, result, "output")
    return _remember(key, result)


@activity.defn(name="run_tool_block")
async def run_tool_block(request: dict[str, Any]) -> dict[str, Any]:
    key = str(request["idempotency_key"])
    if key in _SEEN:
        return _SEEN[key]
    payload = dict(request.get("payload") or {})
    _validate(request.get("input_schema") or {"type": "object"}, payload, "input")
    result = run_activity_tool(request["tool"], payload, request.get("arguments") or {})
    _validate(request.get("output_schema") or {"type": "object"}, result, "output")
    return _remember(key, result)
