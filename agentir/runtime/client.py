"""Start and signal Temporal workflow executions."""

from __future__ import annotations

import os
from typing import Any

from temporalio.client import Client

from agentir.runtime.workflows import AgentIRWorkflow

TASK_QUEUE = os.getenv("AGENTIR_TEMPORAL_TASK_QUEUE", "agentir-runtime")


async def connect() -> Client:
    address = os.getenv("TEMPORAL_ADDRESS", "localhost:7233")
    return await Client.connect(address)


async def start_run(client: Client, record: dict[str, Any]) -> None:
    await client.start_workflow(
        AgentIRWorkflow.run,
        {
            "manifest": record["manifest"],
            "input": record.get("input") or {},
            "run_id": record["run_id"],
        },
        id=record["temporal_workflow_id"],
        task_queue=TASK_QUEUE,
    )


async def signal_hitl(client: Client, temporal_workflow_id: str, payload: dict[str, Any]) -> None:
    handle = client.get_workflow_handle(temporal_workflow_id)
    await handle.signal(AgentIRWorkflow.submit_hitl, payload)


async def query_current_block(client: Client, temporal_workflow_id: str) -> str:
    handle = client.get_workflow_handle(temporal_workflow_id)
    return await handle.query(AgentIRWorkflow.current_block)


async def fetch_result(client: Client, temporal_workflow_id: str) -> dict[str, Any]:
    handle = client.get_workflow_handle(temporal_workflow_id)
    return await handle.result()
