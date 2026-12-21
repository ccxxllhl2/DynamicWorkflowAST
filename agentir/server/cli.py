"""CLI entry points."""

from __future__ import annotations

import argparse

import uvicorn

from agentir.server.config import ServerConfig
from agentir.server.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentIR control plane")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    config = ServerConfig.from_env()
    uvicorn.run(
        create_app(config),
        host=args.host or config.host,
        port=args.port or config.port,
    )


if __name__ == "__main__":
    main()
