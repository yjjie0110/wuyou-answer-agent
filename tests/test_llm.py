"""模型客户端封装单元测试（S1-02），不依赖真实模型服务。"""

import asyncio
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage

from wuyou_answer_agent.agent import llm as llm_module
from wuyou_answer_agent.config import Settings


def _close_created_clients(created: dict[str, Any]) -> None:
    """关闭测试中被拦截的真实 httpx 客户端，避免连接池泄漏。"""
    sync_client = created.get("http_client")
    async_client = created.get("http_async_client")
    if isinstance(sync_client, httpx.Client):
        sync_client.close()
    if isinstance(async_client, httpx.AsyncClient):
        asyncio.run(async_client.aclose())


class _FakeChatModel:
    """记录构造参数与调用参数的假模型，用于替换 ChatOpenAI / ChatOllama。"""

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.prompts: list[str] = []
        self.response_content: Any = "你好，我是客服助手。"

    def invoke(self, prompt: str) -> AIMessage:
        """记录提示词并返回预设内容。"""
        self.prompts.append(prompt)
        return AIMessage(content=self.response_content)


def test_build_chat_model_openai_compat_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """地址以 /v1 结尾时走 ChatOpenAI，并传入自定义 httpx 客户端与超时。"""
    created: dict[str, Any] = {}

    def fake_openai(**kwargs: Any) -> _FakeChatModel:
        created.update(kwargs)
        return _FakeChatModel(**kwargs)

    def fake_ollama(**kwargs: Any) -> _FakeChatModel:  # pragma: no cover - 不应被调用
        raise AssertionError("OpenAI 兼容模式不应创建 ChatOllama")

    monkeypatch.setattr(llm_module, "ChatOpenAI", fake_openai)
    monkeypatch.setattr(llm_module, "ChatOllama", fake_ollama)

    settings = Settings(
        _env_file=None,
        ollama_base_url="http://192.168.1.10:3425/v1",
        ollama_model="deepseek-r1",
        ollama_api_key="sk-test-key",
        ollama_timeout=90,
    )
    try:
        llm_module.build_chat_model(settings)

        assert created["model"] == "deepseek-r1"
        assert created["base_url"] == "http://192.168.1.10:3425/v1"
        assert created["api_key"].get_secret_value() == "sk-test-key"
        assert created["timeout"] == 90.0
        assert created["max_retries"] == 0
        assert 0.2 <= created["temperature"] <= 0.4
        assert created["http_client"]._trust_env is False
        assert created["http_async_client"]._trust_env is False
        assert created["http_socket_options"] == ()
    finally:
        _close_created_clients(created)


def test_build_chat_model_does_not_reuse_openai_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OLLAMA_API_KEY 为空时使用占位值，不把 OPENAI_API_KEY 发给兼容网关。"""
    created: dict[str, Any] = {}

    def fake_openai(**kwargs: Any) -> _FakeChatModel:
        created.update(kwargs)
        return _FakeChatModel(**kwargs)

    monkeypatch.setattr(llm_module, "ChatOpenAI", fake_openai)

    settings = Settings(
        _env_file=None,
        ollama_base_url="http://192.168.1.10:3425/v1",
        ollama_model="deepseek-r1",
        ollama_api_key="",
        openai_api_key="sk-openai-should-not-leak",
    )
    try:
        llm_module.build_chat_model(settings)

        assert created["api_key"].get_secret_value() == (
            llm_module._OPENAI_PLACEHOLDER_API_KEY
        )
    finally:
        _close_created_clients(created)


def test_build_chat_model_native_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """无 API Key 且地址非 /v1 时走 ChatOllama，客户端同样禁用 env 代理。"""
    created: dict[str, Any] = {}

    def fake_ollama(**kwargs: Any) -> _FakeChatModel:
        created.update(kwargs)
        return _FakeChatModel(**kwargs)

    def fake_openai(**kwargs: Any) -> _FakeChatModel:  # pragma: no cover - 不应被调用
        raise AssertionError("Ollama 原生模式不应创建 ChatOpenAI")

    monkeypatch.setattr(llm_module, "ChatOllama", fake_ollama)
    monkeypatch.setattr(llm_module, "ChatOpenAI", fake_openai)

    settings = Settings(
        _env_file=None,
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5",
        ollama_api_key="",
        openai_api_key="",
        ollama_timeout=120,
    )
    llm_module.build_chat_model(settings)

    assert created["model"] == "qwen2.5"
    assert created["base_url"] == "http://localhost:11434"
    assert 0.2 <= created["temperature"] <= 0.4
    assert created["client_kwargs"]["trust_env"] is False
    assert created["client_kwargs"]["timeout"] == 120.0
    assert created["async_client_kwargs"]["trust_env"] is False
    assert created["async_client_kwargs"]["timeout"] == 120.0


@pytest.mark.parametrize("temperature", [0.0, 0.19, 0.41, 1.0])
def test_build_chat_model_rejects_temperature_out_of_range(
    temperature: float,
) -> None:
    """temperature 超出 0.2–0.4 区间应抛出 ValueError。"""
    with pytest.raises(ValueError):
        llm_module.build_chat_model(Settings(_env_file=None), temperature=temperature)


def test_sanitize_no_proxy_removes_ipv6_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """清理 NO_PROXY 中的 [::1]，保留其它条目。"""
    monkeypatch.setenv("NO_PROXY", "localhost, [::1] ,127.0.0.1")

    llm_module.sanitize_no_proxy()

    assert "[::1]" not in llm_module.os.environ["NO_PROXY"]
    assert "localhost" in llm_module.os.environ["NO_PROXY"]
    assert "127.0.0.1" in llm_module.os.environ["NO_PROXY"]


def test_verify_connectivity_returns_model_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """连通性验证调用模型一次并返回去除首尾空白的文本，不修改进程环境变量。"""
    monkeypatch.setenv("NO_PROXY", "localhost,[::1]")
    fake_model = _FakeChatModel()
    fake_model.response_content = "  我是无忧客服助手。  "
    monkeypatch.setattr(llm_module, "build_chat_model", lambda _settings: fake_model)

    text = llm_module.verify_connectivity(Settings(_env_file=None), prompt="介绍一下")

    assert text == "我是无忧客服助手。"
    assert fake_model.prompts == ["介绍一下"]
    # NO_PROXY 清理只属于 CLI 入口，库函数不应产生全局副作用
    assert "[::1]" in llm_module.os.environ["NO_PROXY"]


def test_verify_connectivity_closes_clients(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证成功后关闭本次创建的 httpx 同步 / 异步客户端，避免连接池泄漏。"""
    fake_model = _FakeChatModel()
    sync_client = httpx.Client(trust_env=False, timeout=5.0)
    async_client = httpx.AsyncClient(trust_env=False, timeout=5.0)
    fake_model.http_client = sync_client
    fake_model.http_async_client = async_client
    monkeypatch.setattr(llm_module, "build_chat_model", lambda _settings: fake_model)

    llm_module.verify_connectivity(Settings(_env_file=None))

    assert sync_client.is_closed
    assert async_client.is_closed


def test_verify_connectivity_closes_clients_when_invoke_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型调用抛异常时也必须关闭连接池，避免资源泄漏。"""
    fake_model = _FakeChatModel()
    sync_client = httpx.Client(trust_env=False, timeout=5.0)
    async_client = httpx.AsyncClient(trust_env=False, timeout=5.0)
    fake_model.http_client = sync_client
    fake_model.http_async_client = async_client

    def _raise(_prompt: str) -> AIMessage:
        raise RuntimeError("推理失败")

    fake_model.invoke = _raise  # type: ignore[method-assign]
    monkeypatch.setattr(llm_module, "build_chat_model", lambda _settings: fake_model)

    with pytest.raises(RuntimeError, match="推理失败"):
        llm_module.verify_connectivity(Settings(_env_file=None))

    assert sync_client.is_closed
    assert async_client.is_closed


def test_verify_connectivity_rejects_blank_prompt() -> None:
    """空白 prompt 应在创建模型前直接抛出 ValueError。"""
    with pytest.raises(ValueError):
        llm_module.verify_connectivity(Settings(_env_file=None), prompt="   ")


def test_close_chat_model_supports_native_ollama_clients() -> None:
    """ChatOllama 内部嵌套的 httpx 客户端同样能被 close_chat_model 释放。"""

    class _OllamaClientHolder:
        """模拟 ollama.Client 持有 httpx 客户端的结构。"""

        def __init__(self, inner: Any) -> None:
            self._client = inner

    fake_model = _FakeChatModel()
    sync_client = httpx.Client(trust_env=False, timeout=5.0)
    async_client = httpx.AsyncClient(trust_env=False, timeout=5.0)
    fake_model._client = _OllamaClientHolder(sync_client)
    fake_model._async_client = _OllamaClientHolder(async_client)

    llm_module.close_chat_model(fake_model)

    assert sync_client.is_closed
    assert async_client.is_closed


def test_main_sanitizes_no_proxy_before_verify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI 入口负责清理 NO_PROXY 中的 [::1]。"""
    monkeypatch.setenv("NO_PROXY", "localhost,[::1]")
    monkeypatch.setattr(llm_module, "get_settings", lambda: Settings(_env_file=None))
    monkeypatch.setattr(llm_module, "verify_connectivity", lambda _settings: "ok")

    assert llm_module.main() == 0
    assert "[::1]" not in llm_module.os.environ["NO_PROXY"]


def test_verify_connectivity_supports_content_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型返回内容块列表时也能正确拼接文本。"""
    fake_model = _FakeChatModel()
    fake_model.response_content = [
        {"type": "text", "text": "片段一"},
        {"type": "text", "text": "片段二"},
    ]
    monkeypatch.setattr(llm_module, "build_chat_model", lambda _settings: fake_model)

    assert llm_module.verify_connectivity(Settings(_env_file=None)) == "片段一片段二"


def test_verify_connectivity_rejects_empty_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型返回空内容视为连通性验证失败。"""
    fake_model = _FakeChatModel()
    fake_model.response_content = "   "
    monkeypatch.setattr(llm_module, "build_chat_model", lambda _settings: fake_model)

    with pytest.raises(RuntimeError):
        llm_module.verify_connectivity(Settings(_env_file=None))


def test_build_http_clients_disable_env_trust() -> None:
    """内部 httpx 客户端显式关闭环境代理读取。"""
    sync_client, async_client = llm_module._build_http_clients(5.0)
    try:
        assert isinstance(sync_client, httpx.Client)
        assert isinstance(async_client, httpx.AsyncClient)
        assert sync_client._trust_env is False
        assert async_client._trust_env is False
    finally:
        sync_client.close()
