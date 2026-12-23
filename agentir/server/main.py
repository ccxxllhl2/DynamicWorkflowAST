"""FastAPI application for the AgentIR control plane."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agentir.auth import hash_password, hash_token, session_expired
from agentir.control.service import ControlService
from agentir.llm.client import create_llm_callable
from agentir.llm.config import LLMConfig
from agentir.server.config import ServerConfig
from agentir.server.routes import router
from agentir.server.runtime_llm import load_saved_models
from agentir.store.db import ControlStore

LLMCall = Callable[[str], str]

OPEN_PATHS = {
    "/",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/v1/health",
    "/api/v1/auth/login",
}


def _seed_admin(store: ControlStore, config: ServerConfig) -> None:
    username = (config.admin_username or "admin").strip()
    password = config.admin_password
    if not username or not password:
        return
    if store.get_user_by_username(username) is None:
        store.create_user(username, hash_password(password), "admin")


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
    _seed_admin(store, config)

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
    if planner_llm is None:
        app.state.llm_override = None
    elif override or config.is_ready():
        app.state.llm_override = planner_llm if override else None
    else:
        app.state.llm_override = None
    load_saved_models(app)

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or path in OPEN_PATHS or not path.startswith("/api/v1"):
            return await call_next(request)
        if path.startswith("/api/v1/internal/"):
            expected = config.worker_token
            given = request.headers.get("x-agentir-worker") or ""
            if not expected or given != expected:
                return JSONResponse({"detail": "worker token required"}, status_code=401)
            return await call_next(request)
        header = request.headers.get("authorization") or ""
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        if not token:
            return JSONResponse({"detail": "login required"}, status_code=401)
        session = store.get_session_user(hash_token(token))
        if session is None or session_expired(str(session.get("expires_at") or "")):
            if session is not None:
                store.delete_session(hash_token(token))
            return JSONResponse({"detail": "login required"}, status_code=401)
        request.state.user = {
            "user_id": session["user_id"],
            "username": session["username"],
            "user_group": session["user_group"],
        }
        request.state.token = token
        if path.startswith("/api/v1/admin") and session["user_group"] != "admin":
            return JSONResponse({"detail": "admin only"}, status_code=403)
        return await call_next(request)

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
