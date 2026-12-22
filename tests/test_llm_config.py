"""LLM provider aliases and environment resolution."""

from __future__ import annotations

from agentir.llm.config import LLMConfig, normalize_provider


def test_provider_aliases() -> None:
    assert normalize_provider("grok") == "xai"
    assert normalize_provider("CLAUDE") == "anthropic"
    assert normalize_provider("deepseek") == "deepseek"


def test_grok_reads_vendor_env(monkeypatch) -> None:
    monkeypatch.setenv("AGENTIR_LLM_PROVIDER", "grok")
    monkeypatch.delenv("AGENTIR_LLM_MODEL", raising=False)
    monkeypatch.delenv("AGENTIR_LLM_API_KEY", raising=False)
    monkeypatch.delenv("AGENTIR_LLM_BASE_URL", raising=False)
    monkeypatch.setenv("GROK_API_KEY", "grok-test-key")
    monkeypatch.setenv("GROK_MODEL", "grok-4.7")
    monkeypatch.setenv("GROK_BASE_URL", "https://api.x.ai/v1")

    config = LLMConfig.from_env()
    assert config.provider == "xai"
    assert config.api_key == "grok-test-key"
    assert config.model == "grok-4.7"
    assert config.base_url == "https://api.x.ai/v1"


def test_deepseek_and_claude_keys(monkeypatch) -> None:
    monkeypatch.delenv("AGENTIR_LLM_API_KEY", raising=False)
    monkeypatch.delenv("AGENTIR_LLM_MODEL", raising=False)
    monkeypatch.setenv("AGENTIR_LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "deepseek-test-key")
    deepseek = LLMConfig.from_env()
    assert deepseek.provider == "deepseek"
    assert deepseek.api_key == "deepseek-test-key"
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    deepseek = LLMConfig.from_env()
    assert deepseek.model == "deepseek-flash"

    monkeypatch.setenv("AGENTIR_LLM_PROVIDER", "claude")
    monkeypatch.setenv("CLAUDE_API_KEY", "claude-test-key")
    claude = LLMConfig.from_env()
    assert claude.provider == "anthropic"
    assert claude.api_key == "claude-test-key"
    assert claude.model == "claude-sonnet-5"
