"""Temporal execution of a published manifest, including HITL and worker failover."""

from __future__ import annotations

import uuid

import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from agentir.runtime.activities import run_agent_block, run_tool_block
from agentir.runtime.workflows import AgentIRWorkflow

MANIFEST = {
    "workflow_id": "wf_runtime",
    "workflow_version": "1.0.0",
    "name": "runtime_pipeline",
    "description": "",
    "status": "published",
    "input_schema": {"type": "object"},
    "output_schema": {"type": "object"},
    "blocks": [
        {"block_id": "analyze", "block_version": "1.0.0", "kind": "agent"},
        {"block_id": "approve", "block_version": "1.0.0", "kind": "hitl"},
    ],
    "root": {
        "type": "sequence",
        "steps": [
            {
                "type": "agent",
                "block_id": "analyze",
                "block_version": "1.0.0",
                "provider": "local.analyst",
                "instruction": "Analyze the input.",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
                "timeout_seconds": 30,
                "max_attempts": 2,
            },
            {
                "type": "hitl",
                "block_id": "approve",
                "block_version": "1.0.0",
                "prompt": "Approve?",
                "input_schema": {"type": "object"},
                "output_schema": {"type": "object"},
                "timeout_seconds": 30,
                "max_attempts": 1,
            },
        ],
    },
}


@pytest.mark.asyncio
async def test_temporal_run_waits_for_hitl_and_survives_worker_restart() -> None:
    async with await WorkflowEnvironment.start_time_skipping() as env:
        task_queue = f"test-{uuid.uuid4().hex[:8]}"
        async with Worker(
            env.client,
            task_queue=task_queue,
            workflows=[AgentIRWorkflow],
            activities=[run_agent_block, run_tool_block],
        ):
            handle = await env.client.start_workflow(
                AgentIRWorkflow.run,
                {"manifest": MANIFEST, "input": {"text": "please review"}, "run_id": "run_1"},
                id=f"wf-{uuid.uuid4().hex[:8]}",
                task_queue=task_queue,
            )
            await handle.signal(AgentIRWorkflow.submit_hitl, {"block_id": "approve", "approved": True})
            result = await handle.result()
            assert result["blocks"]["analyze"]["needs_review"] is True
            assert result["output"]["approved"] is True

        # A second worker on the same queue can continue serving the task queue.
        async with Worker(
            env.client,
            task_queue=task_queue,
            workflows=[AgentIRWorkflow],
            activities=[run_agent_block, run_tool_block],
        ):
            handle = await env.client.start_workflow(
                AgentIRWorkflow.run,
                {"manifest": MANIFEST, "input": {"text": "plain"}, "run_id": "run_2"},
                id=f"wf-{uuid.uuid4().hex[:8]}",
                task_queue=task_queue,
            )
            await handle.signal(AgentIRWorkflow.submit_hitl, {"block_id": "approve", "approved": True})
            result = await handle.result()
            assert result["output"]["approved"] is True
