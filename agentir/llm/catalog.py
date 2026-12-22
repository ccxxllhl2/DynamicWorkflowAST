"""Selectable planner and builder models for each configured vendor."""

from __future__ import annotations

from typing import Any

from agentir.llm.config import LLMConfig, normalize_provider

MODEL_CATALOG: dict[str, list[dict[str, str]]] = {
    "deepseek": [
        {"id": "deepseek-v4-pro", "label": "DeepSeek Pro"},
        {"id": "deepseek-flash", "label": "DeepSeek Flash"},
    ],
    "xai": [
        {"id": "grok-4.7", "label": "Grok 4.7"},
    ],
    "openai": [
        {"id": "gpt-4o", "label": "GPT-4o"},
    ],
    "anthropic": [
        {"id": "claude-sonnet-5", "label": "Claude Sonnet 5"},
    ],
}

PROVIDER_LABELS = {
    "deepseek": "DeepSeek",
    "xai": "Grok",
    "openai": "OpenAI",
    "anthropic": "Claude",
}


def models_for(provider: str, current: str = "") -> list[dict[str, str]]:
    key = normalize_provider(provider)
    items = [dict(item) for item in MODEL_CATALOG.get(key, [])]
    if current and current not in {item["id"] for item in items}:
        items.append({"id": current, "label": current})
    return items


def model_allowed(provider: str, model: str, current: str = "") -> bool:
    return model in {item["id"] for item in models_for(provider, current)}


def provider_config(provider: str, model: str) -> LLMConfig:
    return LLMConfig(provider=normalize_provider(provider), model=model)  # type: ignore[arg-type]


def provider_ready(provider: str) -> bool:
    config = provider_config(provider, "")
    return bool(config.base_url and (config.api_key or config.provider == "ollama"))


def catalog_payload(current_provider: str, current_model: str) -> list[dict[str, Any]]:
    providers = []
    for provider, label in PROVIDER_LABELS.items():
        current = current_model if normalize_provider(current_provider) == provider else ""
        providers.append(
            {
                "id": provider,
                "label": label,
                "ready": provider_ready(provider),
                "models": models_for(provider, current),
            }
        )
    return providers
