"""FastAPI application for the AgentIR control plane."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agentir.control.service import ControlService
from agentir.llm.client import create_llm_callable
from agentir.llm.config import LLMConfig
from agentir.server.config import ServerConfig
from agentir.server.routes import router
from agentir.store.db import ControlStore

LLMCall = Callable[[str], str]


def create_app(
    config: ServerConfig | None = None,
    planner_llm: LLMCall | None = None,
    builder_llm: LLMCall | None = None,
    temporal_client: Any = None,
) -> FastAPI:
    config = config or ServerConfig.from_env()
    store = ControlStore(
        config.schema_path,
        db_path=config.db_path,
        database_url=config.database_url or None,
    )

    override = planner_llm is not None
    if planner_llm is None and config.is_ready():
        planner_llm = create_llm_callable(config.llm)
    if builder_llm is None and planner_llm is not None:
        if config.builder_model and config.builder_model != config.llm.model and config.is_ready():
            builder_cfg = LLMConfig(
                provider=config.llm.provider,
                api_key=config.llm.api_key,
                base_url=config.llm.base_url,
                model=config.builder_model,
                temperature=config.llm.temperature,
                max_tokens=config.llm.max_tokens,
            )
            builder_llm = create_llm_callable(builder_cfg)
        else:
            builder_llm = planner_llm

    def _missing(_: str) -> str:
        raise RuntimeError("LLM is not configured")

    service = ControlService(store, planner_llm or _missing, builder_llm or _missing)
    service.seed_catalog()

    app = FastAPI(title=config.title, description=config.description, version=config.version)
    app.state.config = config
    app.state.store = store
    app.state.service = service
    app.state.temporal_client = temporal_client
    app.state.llm_override = planner_llm if override or planner_llm is not _missing else None
    if planner_llm is None:
        app.state.llm_override = None
    elif override or config.is_ready():
        app.state.llm_override = planner_llm

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": config.title, "version": config.version, "docs": "/docs"}

    return app
