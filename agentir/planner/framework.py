"""Framework Planner: split a requirement into a workflow skeleton with block contracts."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

LLMCall = Callable[[str], str]

_FRAMEWORK_PROMPT = """You are the Framework Planner for a regulated workflow control plane.
Split the requirement into clauses, then design a workflow framework.
Do NOT write block implementations or long instructions.

Return ONLY JSON:
{{
  "name": "snake_case_name",
  "description": "short description",
  "clauses": ["clause"],
  "input_schema": {{"type": "object", "properties": {{}}, "required": []}},
  "output_schema": {{"type": "object", "properties": {{}}, "required": []}},
  "slots": [
    {{
      "block_id": "stable_id",
      "kind": "agent" | "tool" | "hitl",
      "clause": "which clause this block serves",
      "provider_hint": "local.analyst or empty",
      "tool_hint": "calculator or empty",
      "input_schema": {{"type": "object"}},
      "output_schema": {{"type": "object"}}
    }}
  ],
  "root": {{ control-flow tree using sequence/parallel/condition/loop/subworkflow and leaf refs {{"type":"ref","block_id":"..."}} }}
}}

Loop nodes must include "max_iterations" and may include "until": a deterministic expression such as output.review == 'yes'.
Condition expressions may compare strings, for example output.review == 'yes'.
HITL decisions expose approved (boolean) and review ('yes' or 'no').

Rules:
- Every executable leaf in root must be a ref to a slot block_id.
- Use hitl when a human must approve or decide.
- When a human rejection must rewrite an earlier block, wrap those blocks in a loop with an until expression.
- Registered providers: {providers}
- Registered tools: {tools}

{tool_catalog}

Connector rules:
- Do not choose the concrete connector tool.
- If a clause may need a connector, set that slot kind to tool and append:
  May be need tool:
  * Tool Name, load this tool skill at the listed path
- The Builder reads those skills and fills the tool id and arguments.
- REST endpoints and MCP tools are called directly by the workflow tool block.

Requirement:
{requirement}

Attached file text:
{file_text}
"""


@dataclass
class FrameworkResult:
    success: bool
    framework: dict[str, Any] | None = None
    errors: list[str] = field(default_factory=list)


def extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).removesuffix("```").strip()
    return json.loads(cleaned)


class FrameworkPlanner:
    def __init__(self, llm: LLMCall) -> None:
        self.llm = llm

    def plan(
        self,
        requirement: str,
        file_text: str = "",
        providers: list[str] | None = None,
        tools: list[str] | None = None,
        tool_catalog: str = "",
    ) -> FrameworkResult:
        prompt = _FRAMEWORK_PROMPT.format(
            requirement=requirement,
            file_text=file_text or "(none)",
            providers=", ".join(providers or []),
            tools=", ".join(tools or []),
            tool_catalog=tool_catalog or "## API Tool\n* (none)\n\n## MCP Tool\n* (none)",
        )
        try:
            framework = extract_json(self.llm(prompt))
        except Exception as exc:  # noqa: BLE001 - surface planner failures to the build record
            return FrameworkResult(success=False, errors=[f"planner output is not JSON: {exc}"])
        errors = validate_framework(framework)
        if errors:
            return FrameworkResult(success=False, framework=framework, errors=errors)
        return FrameworkResult(success=True, framework=framework)


def validate_framework(framework: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in ("name", "slots", "root", "input_schema", "output_schema"):
        if key not in framework:
            errors.append(f"framework missing {key}")
    slots = framework.get("slots") or []
    if not isinstance(slots, list) or not slots:
        errors.append("framework must contain at least one slot")
        return errors
    ids: set[str] = set()
    for slot in slots:
        block_id = slot.get("block_id")
        if not block_id:
            errors.append("slot missing block_id")
            continue
        if block_id in ids:
            errors.append(f"duplicate slot {block_id}")
        ids.add(block_id)
        if slot.get("kind") not in {"agent", "tool", "hitl"}:
            errors.append(f"slot {block_id} has invalid kind")
        if not isinstance(slot.get("input_schema"), dict) or not isinstance(slot.get("output_schema"), dict):
            errors.append(f"slot {block_id} must include input_schema and output_schema")
    refs = _collect_refs(framework.get("root"))
    missing = [ref for ref in refs if ref not in ids]
    unused = sorted(ids - set(refs))
    if missing:
        errors.append("root references unknown blocks: " + ", ".join(missing))
    if unused:
        errors.append("slots not referenced by root: " + ", ".join(unused))
    if not refs:
        errors.append("root does not reference any block")
    return errors


def _collect_refs(node: Any) -> list[str]:
    if not isinstance(node, dict):
        return []
    kind = node.get("type")
    if kind == "ref":
        block_id = node.get("block_id")
        return [block_id] if isinstance(block_id, str) else []
    refs: list[str] = []
    if kind == "sequence":
        for step in node.get("steps") or []:
            refs.extend(_collect_refs(step))
    elif kind == "parallel":
        for branch in node.get("branches") or []:
            refs.extend(_collect_refs(branch))
    elif kind == "condition":
        refs.extend(_collect_refs(node.get("true_branch")))
        refs.extend(_collect_refs(node.get("false_branch")))
    elif kind == "loop":
        refs.extend(_collect_refs(node.get("body")))
    return refs
