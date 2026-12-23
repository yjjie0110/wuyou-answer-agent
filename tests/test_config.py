"""配置模块单元测试（M0）。"""

import pytest

from wuyou_answer_agent.config import Settings


def test_settings_defaults_without_env_file() -> None:
    """不读取 .env 时应使用安全默认值。"""
    settings = Settings(_env_file=None)
    assert settings.app_port == 8000
    assert settings.ollama_timeout == 120
    assert settings.rag_top_k == 3
    assert settings.admin_token.get_secret_value() == ""


def test_settings_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """环境变量应覆盖默认值。"""
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/1")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "60")
    monkeypatch.setenv("RAG_TOP_K", "5")

    settings = Settings(_env_file=None)
    assert settings.redis_url == "redis://localhost:6379/1"
    assert settings.ollama_timeout == 60
    assert settings.rag_top_k == 5


def test_ollama_compat_detection() -> None:
    """以 /v1 结尾或带 API Key 时走 OpenAI 兼容接口。"""
    native = Settings(
        _env_file=None,
        ollama_base_url="http://localhost:11434",
        ollama_api_key="",
    )
    assert native.ollama_uses_openai_compat is False

    gateway = Settings(
        _env_file=None,
        ollama_base_url="http://192.168.1.10:8000/v1/",
        ollama_api_key="",
    )
    assert gateway.ollama_uses_openai_compat is True

    keyed = Settings(
        _env_file=None,
        ollama_base_url="http://192.168.1.10:8000",
        ollama_api_key="sk-test",
    )
    assert keyed.ollama_uses_openai_compat is True
