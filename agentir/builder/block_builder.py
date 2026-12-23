"""Block Builder: implement one framework slot with a cheaper model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import json

from agentir.planner.framework import extract_json

LLMCall = Callable[[str], str]

_BUILD_PROMPT = """You are a Block Builder. Implement exactly one workflow block.
Return ONLY JSON for that block.

Slot:
{slot}

User clarification:
{clarification}

Registered providers: {providers}
Registered tools: {tools}

Tool skills for this block:
{tool_skills}

For kind=agent return:
{{"type":"agent","block_id":"...","block_version":"1.0.0","provider":"...","instruction":"...","input_schema":{{}},"output_schema":{{}},"timeout_seconds":60,"max_attempts":3}}

For kind=tool return:
{{"type":"tool","block_id":"...","block_version":"1.0.0","tool":"...","arguments":{{}},"input_schema":{{}},"output_schema":{{}},"timeout_seconds":30,"max_attempts":2}}
REST and MCP tools are called directly by the workflow. Do not turn them into agent nodes.
Fill arguments from the loaded tool skill. Argument values may be literals or {{{{field}}}} copied from the block input.
calculator arguments may be empty; the expression comes from the block input.

For kind=hitl return:
{{"type":"hitl","block_id":"...","block_version":"1.0.0","prompt":"...","input_schema":{{}},"output_schema":{{"type":"object","properties":{{"approved":{{"type":"boolean"}},"review":{{"type":"string"}}}},"required":["approved"]}},"timeout_seconds":86400,"max_attempts":1}}
HITL output includes approved and review. review is 'yes' or 'no'.
"""


@dataclass
class BlockBuildResult:
    success: bool
    definition: dict[str, Any] | None = None
    error: str = ""
    question: str = ""


class BlockBuilder:
    def __init__(self, llm: LLMCall) -> None:
        self.llm = llm

    def build(
        self,
        slot: dict[str, Any],
        clarification: str = "",
        providers: list[str] | None = None,
        tools: list[str] | None = None,
        tool_skills: str = "",
    ) -> BlockBuildResult:
        prompt = _BUILD_PROMPT.format(
            slot=json.dumps(slot, ensure_ascii=False),
            clarification=clarification or "(none)",
            providers=", ".join(providers or []),
            tools=", ".join(tools or []),
            tool_skills="__TOOL_SKILLS__",
        )
        prompt = prompt.replace("__TOOL_SKILLS__", tool_skills or "(none)")
        try:
            definition = extract_json(self.llm(prompt))
        except Exception as exc:  # noqa: BLE001
            return BlockBuildResult(
                success=False,
                error=f"builder output is not JSON: {exc}",
                question=f"Block {slot.get('block_id')} could not be built. What should this block do?",
            )
        error = _check_definition(slot, definition, set(providers or []), set(tools or []))
        if error:
            return BlockBuildResult(
                success=False,
                definition=definition,
                error=error,
                question=f"Block {slot.get('block_id')} failed: {error}. Please clarify this block only.",
            )
        return BlockBuildResult(success=True, definition=definition)


def _check_definition(
    slot: dict[str, Any],
    definition: dict[str, Any],
    providers: set[str],
    tools: set[str],
) -> str:
    if definition.get("block_id") != slot.get("block_id"):
        return "builder returned a different block_id"
    if definition.get("type") != slot.get("kind"):
        return "builder returned a different block kind"
    if definition.get("type") == "agent":
        if definition.get("provider") not in providers:
            return f"provider '{definition.get('provider')}' is not registered"
        if not str(definition.get("instruction") or "").strip():
            return "agent block instruction is empty"
    if definition.get("type") == "tool" and definition.get("tool") not in tools:
        return f"tool '{definition.get('tool')}' is not registered"
    if definition.get("type") == "hitl" and not str(definition.get("prompt") or "").strip():
        return "hitl prompt is empty"
    return ""
