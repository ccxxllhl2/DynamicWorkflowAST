"""Start and signal Temporal workflow executions.

The control plane talks to Temporal over gRPC. Workflow and activity execution
belongs to the TypeScript worker in temporal/worker.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from temporalio.client import Client
from temporalio.service import RPCError

T = TypeVar("T")

WORKFLOW_TYPE = "AgentIRWorkflow"


def task_queue() -> str:
    return os.getenv("AGENTIR_TEMPORAL_TASK_QUEUE", "agentir-runtime")


async def _retry(action: Callable[[], Awaitable[T]], attempts: int = 8) -> T:
    delay = 0.4
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return await action()
        except RPCError as exc:
            last_error = exc
            message = str(exc).lower()
            if "shard status unknown" not in message and "busy" not in message and "unavailable" not in message:
                raise
            await asyncio.sleep(delay)
            delay = min(delay * 2, 4)
    assert last_error is not None
    raise last_error


async def connect() -> Client:
    address = os.getenv("TEMPORAL_ADDRESS", "localhost:7233")
    return await Client.connect(address, namespace=os.getenv("TEMPORAL_NAMESPACE", "default"))


async def start_run(client: Client, record: dict[str, Any]) -> None:
    async def _start() -> None:
        await client.start_workflow(
            WORKFLOW_TYPE,
            {
                "manifest": record["manifest"],
                "input": record.get("input") or {},
                "run_id": record["run_id"],
            },
            id=record["temporal_workflow_id"],
            task_queue=task_queue(),
        )

    await _retry(_start)


async def signal_hitl(client: Client, temporal_workflow_id: str, payload: dict[str, Any]) -> None:
    handle = client.get_workflow_handle(temporal_workflow_id)
    await _retry(lambda: handle.signal("submit_hitl", payload))


async def query_current_block(client: Client, temporal_workflow_id: str) -> str:
    handle = client.get_workflow_handle(temporal_workflow_id)
    return await _retry(lambda: handle.query("current_block"))


async def query_snapshot(client: Client, temporal_workflow_id: str) -> dict[str, Any]:
    handle = client.get_workflow_handle(temporal_workflow_id)
    return await _retry(lambda: handle.query("snapshot"))


async def fetch_result(client: Client, temporal_workflow_id: str) -> dict[str, Any]:
    handle = client.get_workflow_handle(temporal_workflow_id)
    return await handle.result()
