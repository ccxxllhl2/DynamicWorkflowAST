"""Temporal worker process. Interprets published manifests; does not generate code."""

from __future__ import annotations

import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from agentir.runtime.activities import run_agent_block, run_tool_block
from agentir.runtime.workflows import AgentIRWorkflow

TASK_QUEUE = os.getenv("AGENTIR_TEMPORAL_TASK_QUEUE", "agentir-runtime")


async def run_worker() -> None:
    address = os.getenv("TEMPORAL_ADDRESS", "localhost:7233")
    client = await Client.connect(address)
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[AgentIRWorkflow],
        activities=[run_agent_block, run_tool_block],
    )
    await worker.run()


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
