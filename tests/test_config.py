"""配置模块单元测试（M0）。"""

import pytest
from pydantic import ValidationError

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


def test_embedding_settings_defaults() -> None:
    """未配置 EMBEDDING_* 时应使用 nomic-embed-text / 768 维并复用 Ollama 入口。"""
    settings = Settings(_env_file=None)

    assert settings.embedding_model == "nomic-embed-text"
    assert settings.embedding_dim == 768
    assert settings.embedding_base_url == ""
    assert settings.embedding_api_key.get_secret_value() == ""
    assert settings.embedding_api_base_url == "http://localhost:11434/v1"
    assert settings.resolved_embedding_api_key == ""


def test_embedding_settings_reads_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """EMBEDDING_* 环境变量应覆盖默认值，并规范化 /v1 后缀。"""
    monkeypatch.setenv("EMBEDDING_MODEL", "bge-m3")
    monkeypatch.setenv("EMBEDDING_BASE_URL", "http://embedding.local:8080/")
    monkeypatch.setenv("EMBEDDING_API_KEY", "sk-embed")
    monkeypatch.setenv("EMBEDDING_DIM", "1024")

    settings = Settings(_env_file=None)

    assert settings.embedding_model == "bge-m3"
    assert settings.embedding_dim == 1024
    assert settings.embedding_base_url == "http://embedding.local:8080/"
    assert settings.embedding_api_base_url == "http://embedding.local:8080/v1"
    assert settings.resolved_embedding_api_key == "sk-embed"


def test_embedding_reuses_ollama_gateway_when_base_url_empty() -> None:
    """未单独配置 EMBEDDING_BASE_URL 时，地址与 Key 均复用 Ollama 网关配置。"""
    settings = Settings(
        _env_file=None,
        ollama_base_url="http://192.168.1.10:3425/v1/",
        ollama_api_key="sk-llm",
    )

    assert settings.embedding_api_base_url == "http://192.168.1.10:3425/v1"
    assert settings.resolved_embedding_api_key == "sk-llm"


def test_embedding_does_not_leak_ollama_key_to_other_host() -> None:
    """指向独立 embedding 主机且未配置 EMBEDDING_API_KEY 时，不复用 Ollama 密钥。"""
    settings = Settings(
        _env_file=None,
        ollama_api_key="sk-llm",
        embedding_base_url="http://embedding.local:8080/v1",
    )

    assert settings.resolved_embedding_api_key == ""


def test_embedding_settings_validation() -> None:
    """非法维度、空白模型名与非 http(s) 地址应被 pydantic 校验拒绝。"""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embedding_dim=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embedding_model="   ")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embedding_base_url="ftp://embedding.local")
