"""Deterministic LLM stand-ins for control-plane tests."""

from __future__ import annotations

import json
import re


def fake_planner(prompt: str) -> str:
    framework = {
        "name": "review_pipeline",
        "description": "Analyze text, optionally wait for approval, then write.",
        "clauses": ["analyze the input", "ask for approval", "write the result"],
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        "output_schema": {"type": "object"},
        "slots": [
            {
                "block_id": "analyze",
                "kind": "agent",
                "clause": "analyze the input",
                "provider_hint": "local.analyst",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
            },
            {
                "block_id": "approve",
                "kind": "hitl",
                "clause": "ask for approval",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
            },
            {
                "block_id": "write",
                "kind": "agent",
                "clause": "write the result",
                "provider_hint": "local.writer",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
            },
        ],
        "root": {
            "type": "sequence",
            "steps": [
                {"type": "ref", "block_id": "analyze"},
                {"type": "ref", "block_id": "approve"},
                {"type": "ref", "block_id": "write"},
            ],
        },
    }
    return json.dumps(framework)


def fake_builder(prompt: str) -> str:
    slot_match = re.search(r'"block_id": "([^"]+)"', prompt)
    kind_match = re.search(r'"kind": "([^"]+)"', prompt)
    block_id = slot_match.group(1) if slot_match else "unknown"
    kind = kind_match.group(1) if kind_match else "agent"
    clarification = ""
    if "User clarification:" in prompt:
        clarification = prompt.split("User clarification:", 1)[1].split("Registered providers:", 1)[0].strip()

    if block_id == "write" and "clarification-ok" not in clarification and "rewrite" not in clarification:
        return "not-json"

    if kind == "hitl":
        return json.dumps(
            {
                "type": "hitl",
                "block_id": block_id,
                "block_version": "1.0.0",
                "prompt": "Approve this analysis?",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
                "timeout_seconds": 30,
                "max_attempts": 1,
            }
        )
    provider = "local.writer" if block_id == "write" else "local.analyst"
    instruction = "Write the approved result." if block_id == "write" else "Analyze the input text."
    if "rewrite" in clarification:
        instruction = "Rewrite the result in plain language."
    return json.dumps(
        {
            "type": "agent",
            "block_id": block_id,
            "block_version": "1.0.0",
            "provider": provider,
            "instruction": instruction,
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
            "timeout_seconds": 30,
            "max_attempts": 2,
        }
    )
