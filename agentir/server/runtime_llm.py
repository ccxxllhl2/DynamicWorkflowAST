"""Apply saved planner and builder model choices to the running control plane."""

from __future__ import annotations

from typing import Any

from agentir.control.service import ControlService
from agentir.llm.catalog import model_allowed, provider_config, provider_ready
from agentir.llm.client import create_llm_callable
from agentir.llm.config import normalize_provider
from agentir.server.config import ServerConfig
from agentir.store.db import ControlStore


def current_models(store: ControlStore, config: ServerConfig) -> dict[str, str]:
    saved = store.get_settings()
    provider = normalize_provider(saved.get("llm_provider") or config.llm.provider)
    planner = saved.get("planner_model") or config.llm.model
    builder = saved.get("builder_model") or config.builder_model or planner
    return {"provider": provider, "planner_model": planner, "builder_model": builder}


def apply_models(app: Any, provider: str, planner_model: str, builder_model: str) -> dict[str, str]:
    config: ServerConfig = app.state.config
    store: ControlStore = app.state.store
    provider = normalize_provider(provider)
    current = current_models(store, config)
    if not provider_ready(provider):
        raise ValueError(f"{provider} is not configured")
    if not model_allowed(provider, planner_model, current["planner_model"] if current["provider"] == provider else ""):
        raise ValueError(f"unknown planner model: {planner_model}")
    if not model_allowed(provider, builder_model, current["builder_model"] if current["provider"] == provider else ""):
        raise ValueError(f"unknown builder model: {builder_model}")

    planner_cfg = provider_config(provider, planner_model)
    builder_cfg = provider_config(provider, builder_model)

    config.llm = planner_cfg
    config.builder_model = builder_model
    store.set_setting("llm_provider", provider)
    store.set_setting("planner_model", planner_model)
    store.set_setting("builder_model", builder_model)

    if app.state.llm_override is None:
        planner_llm = create_llm_callable(planner_cfg)
        builder_llm = planner_llm if builder_model == planner_model else create_llm_callable(builder_cfg)
        service: ControlService = app.state.service
        service.planner = type(service.planner)(planner_llm)
        service.builder = type(service.builder)(builder_llm)
    return current_models(store, config)


def load_saved_models(app: Any) -> None:
    if app.state.llm_override is not None:
        return
    store: ControlStore = app.state.store
    config: ServerConfig = app.state.config
    saved = store.get_settings()
    if not saved.get("llm_provider") and not saved.get("planner_model"):
        return
    models = current_models(store, config)
    try:
        apply_models(app, models["provider"], models["planner_model"], models["builder_model"])
    except Exception:
        return
