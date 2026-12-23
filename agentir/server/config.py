"""Server configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agentir.llm.config import LLMConfig


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for path in (Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"):
        if path.is_file():
            load_dotenv(path)
            return


@dataclass
class ServerConfig:
    llm: LLMConfig = field(default_factory=LLMConfig.from_env)
    builder_model: str = ""
    host: str = "0.0.0.0"
    port: int = 8000
    db_path: Path = field(default_factory=lambda: Path.cwd() / "data" / "control.db")
    database_url: str = ""
    schema_path: Path = field(
        default_factory=lambda: Path(__file__).resolve().parents[2] / "database" / "001_init.sql"
    )
    temporal_address: str = "localhost:7233"
    admin_username: str = "admin"
    admin_password: str = ""
    worker_token: str = ""
    title: str = "AgentIR Control Plane"
    description: str = "Build, approve, and run deterministic AgentIR workflows."
    version: str = "0.2.0"

    @classmethod
    def from_env(cls, **overrides: Any) -> ServerConfig:
        _load_dotenv()
        llm = LLMConfig.from_env()
        db = os.getenv("AGENTIR_DB_PATH", "")
        database_url = str(
            overrides.get(
                "database_url",
                os.getenv("DATABASE_URL") or os.getenv("AGENTIR_DATABASE_URL") or "",
            )
        )
        repo = Path(__file__).resolve().parents[2]
        default_schema = repo / ("database" if database_url else "sql") / "001_init.sql"
        return cls(
            llm=llm,
            builder_model=os.getenv("AGENTIR_BUILDER_MODEL", llm.model),
            host=str(overrides.get("host", os.getenv("AGENTIR_HOST", "0.0.0.0"))),
            port=int(overrides.get("port", os.getenv("AGENTIR_PORT", "8000"))),
            db_path=Path(overrides.get("db_path", db or (Path.cwd() / "data" / "control.db"))),
            database_url=database_url,
            schema_path=Path(overrides.get("schema_path", default_schema)),
            temporal_address=str(overrides.get("temporal_address", os.getenv("TEMPORAL_ADDRESS", "localhost:7233"))),
            admin_username=str(overrides.get("admin_username", os.getenv("AGENTIR_ADMIN_USERNAME", "admin"))),
            admin_password=str(overrides.get("admin_password", os.getenv("AGENTIR_ADMIN_PASSWORD", ""))),
            worker_token=str(overrides.get("worker_token", os.getenv("AGENTIR_WORKER_TOKEN", ""))),
        )

    def is_ready(self) -> bool:
        return bool(self.llm.base_url and self.llm.model and (self.llm.api_key or self.llm.provider == "ollama"))
