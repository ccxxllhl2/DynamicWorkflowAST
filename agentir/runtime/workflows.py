"""Temporal workflow that interprets a published AgentIR manifest.

Control flow is deterministic. Provider calls, tools, and waits happen in activities or signals.
The manifest is passed in at start, so an in-flight run stays pinned to that version.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from agentir.runtime.expressions import evaluate


@workflow.defn(name="AgentIRWorkflow")
class AgentIRWorkflow:
    def __init__(self) -> None:
        self._hitl: dict[str, dict[str, Any]] = {}
        self._current_block = ""
        self._context: dict[str, Any] = {"input": {}, "output": {}, "blocks": {}}

    @workflow.signal
    def submit_hitl(self, payload: dict[str, Any]) -> None:
        block_id = str(payload.get("block_id") or "")
        if block_id:
            self._hitl[block_id] = payload

    @workflow.query
    def current_block(self) -> str:
        return self._current_block

    @workflow.query
    def snapshot(self) -> dict[str, Any]:
        return {
            "current_block": self._current_block,
            "input": self._context.get("input") or {},
            "output": self._context.get("output") or {},
            "blocks": self._context.get("blocks") or {},
        }

    @workflow.run
    async def run(self, request: dict[str, Any]) -> dict[str, Any]:
        manifest = request["manifest"]
        context: dict[str, Any] = {
            "input": request.get("input") or {},
            "output": {},
            "blocks": {},
        }
        self._context = context
        context["output"] = await self._execute(manifest["root"], context, request["run_id"])
        return context

    async def _execute(self, node: dict[str, Any], context: dict[str, Any], run_id: str) -> dict[str, Any]:
        kind = node["type"]
        if kind == "sequence":
            output: dict[str, Any] = {}
            for step in node.get("steps") or []:
                output = await self._execute(step, context, run_id)
                context["output"] = output
            return output
        if kind == "parallel":
            branches = node.get("branches") or []
            results = await asyncio.gather(
                *[self._execute(branch, context, run_id) for branch in branches]
            )
            return {"branches": list(results)}
        if kind == "condition":
            chosen = node["true_branch"] if evaluate(node["expression"], context) else node["false_branch"]
            return await self._execute(chosen, context, run_id)
        if kind == "loop":
            output = {}
            until = str(node.get("until") or "")
            for _ in range(int(node["max_iterations"])):
                output = await self._execute(node["body"], context, run_id)
                context["output"] = output
                if until and evaluate(until, context):
                    break
            return output
        if kind == "subworkflow":
            child = await workflow.execute_child_workflow(
                AgentIRWorkflow.run,
                {
                    "manifest": node["manifest"],
                    "input": context.get("output") or context.get("input") or {},
                    "run_id": f"{run_id}:{node['workflow']}",
                },
                id=f"{run_id}:{node['workflow']}:{workflow.info().attempt}",
            )
            return child.get("output") or {}
        if kind in {"agent", "tool"}:
            return await self._run_leaf(node, context, run_id)
        if kind == "hitl":
            context["blocks"].pop(node["block_id"], None)
            result = await self._wait_hitl(node)
            context["blocks"][node["block_id"]] = result
            context["output"] = result
            return result
        raise ValueError(f"unsupported node type: {kind}")

    async def _run_leaf(self, node: dict[str, Any], context: dict[str, Any], run_id: str) -> dict[str, Any]:
        block_id = node["block_id"]
        self._current_block = block_id
        payload = dict(context.get("input") or {})
        payload.update(context.get("output") or {})
        payload.setdefault("text", str((context.get("input") or {}).get("text") or ""))
        if not payload.get("requirement") and payload.get("text"):
            payload["requirement"] = payload["text"]
        request = {
            "provider": node.get("provider"),
            "tool": node.get("tool"),
            "arguments": node.get("arguments") or {},
            "instruction": node.get("instruction") or "",
            "payload": payload,
            "input_schema": node.get("input_schema") or {"type": "object"},
            "output_schema": node.get("output_schema") or {"type": "object"},
            "idempotency_key": f"{run_id}:{block_id}:{node.get('block_version', '1.0.0')}",
        }
        activity_name = "run_agent_block" if node["type"] == "agent" else "run_tool_block"
        result = await workflow.execute_activity(
            activity_name,
            request,
            start_to_close_timeout=timedelta(seconds=int(node.get("timeout_seconds") or 60)),
            retry_policy=RetryPolicy(maximum_attempts=int(node.get("max_attempts") or 3)),
        )
        context["blocks"][block_id] = result
        context["output"] = result
        return result

    async def _wait_hitl(self, node: dict[str, Any]) -> dict[str, Any]:
        block_id = node["block_id"]
        self._current_block = block_id
        timeout = int(node.get("timeout_seconds") or 86400)
        await workflow.wait_condition(lambda: block_id in self._hitl, timeout=timedelta(seconds=timeout))
        result = dict(self._hitl.pop(block_id))
        result.pop("block_id", None)
        if "review" not in result and isinstance(result.get("approved"), bool):
            result["review"] = "yes" if result["approved"] else "no"
        return result
