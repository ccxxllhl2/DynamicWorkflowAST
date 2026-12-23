"""Open the control store from process environment for activity workers."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from agentir.connectors.gateway import invoke_connector
from agentir.providers.registry import run_tool
from agentir.store.db import ControlStore


def _schema_path(database_url: str) -> Path:
    repo = Path(__file__).resolve().parents[2]
    return repo / ("database" if database_url else "sql") / "001_init.sql"


@lru_cache(maxsize=1)
def activity_store() -> ControlStore | None:
    database_url = (os.getenv("DATABASE_URL") or os.getenv("AGENTIR_DATABASE_URL") or "").strip()
    db_path = os.getenv("AGENTIR_DB_PATH", "").strip()
    if not database_url and not db_path:
        return None
    return ControlStore(
        _schema_path(database_url),
        db_path=None if database_url else Path(db_path),
        database_url=database_url or None,
    )


def run_activity_tool(tool_id: str, payload: dict, arguments: dict | None = None) -> dict:
    if tool_id == "calculator":
        return run_tool(tool_id, payload)
    store = activity_store()
    if store is None:
        raise ValueError(f"tool '{tool_id}' needs the control-plane database")
    return invoke_connector(store, tool_id, payload, arguments)
