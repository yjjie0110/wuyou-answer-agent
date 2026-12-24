"""模型客户端封装（S1-02，架构决策 A3 / A8）。

职责：
- 根据 `Settings.ollama_uses_openai_compat` 自动选择模型后端：
  - OpenAI 兼容网关：`ChatOpenAI(base_url, api_key, model)`
  - Ollama 原生接口：`ChatOllama(base_url, model)`
- 统一推理超时（取 `OLLAMA_TIMEOUT`，默认 120 秒）与采样温度（0.2–0.4，默认 0.3）；
- 规避本机环境坑：Windows `NO_PROXY` 含 `[::1]` 会导致 `httpx.Client` 初始化报
  `InvalidURL`，因此所有 httpx 客户端均显式 `trust_env=False`；
- 提供一次真实推理的连通性验证（CLI 与函数两种用法），以及释放模型底层连接池的
  `close_chat_model()`。

业务模块应通过 `build_chat_model()` 获取模型实例，不要在业务代码里直接构造
`ChatOpenAI` / `ChatOllama`，以便统一超时与网络适配策略。

手动连通性验证：
    uv run python -m wuyou_answer_agent.agent.llm
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx
import structlog
from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from wuyou_answer_agent.config import Settings, get_settings

logger = structlog.get_logger(__name__)

DEFAULT_TEMPERATURE = 0.3
"""默认采样温度，落在 0.2–0.4 区间：兼顾回答稳定性与口语自然度。"""

MIN_TEMPERATURE = 0.2
"""允许的最低采样温度。"""

MAX_TEMPERATURE = 0.4
"""允许的最高采样温度。"""

DEFAULT_VERIFY_PROMPT = "请用一句话简单介绍你自己。"
"""连通性验证使用的默认提示词。"""

_OPENAI_PLACEHOLDER_API_KEY = "not-needed"
"""本地 OpenAI 兼容网关未配置 Key 时的占位值：OpenAI SDK 要求 api_key 非空。"""


def sanitize_no_proxy() -> None:
    """清理 `NO_PROXY` / `no_proxy` 中会导致 httpx 解析失败的 `[::1]` 条目。

    为什么需要：当前 Windows 宿主环境变量 `NO_PROXY` 含 `[::1]`，httpx 在创建
    客户端时会尝试解析该条目并抛 `InvalidURL`。本模块创建的 httpx 客户端已用
    `trust_env=False` 规避，此函数供手动连通性脚本与命令行入口进一步清理进程环境，
    避免其它第三方 SDK 读取该变量时踩坑。

    副作用：原地修改 `os.environ` 中的 `NO_PROXY` / `no_proxy`，保留其它条目。
    """
    for name in ("NO_PROXY", "no_proxy"):
        raw = os.environ.get(name)
        if not raw:
            continue
        entries = [part.strip() for part in raw.split(",") if part.strip()]
        cleaned = [entry for entry in entries if entry != "[::1]"]
        if len(cleaned) != len(entries):
            os.environ[name] = ",".join(cleaned)


def _build_http_clients(timeout: float) -> tuple[httpx.Client, httpx.AsyncClient]:
    """创建禁止读取环境代理变量的同步 / 异步 httpx 客户端。

    为什么需要：当前 Windows 宿主 `NO_PROXY` 含 `[::1]`，httpx 默认会读取环境代理
    变量（`trust_env=True`），在初始化时解析 `[::1]` 会抛 `InvalidURL`；同时禁用
    环境代理也保证了模型调用的网络行为不受宿主代理配置影响。

    参数：
    - timeout：连接与读写超时（秒），必须为正数；调用方 `Settings` 已校验下限。

    返回：
    - `(sync_client, async_client)`，两者均 `trust_env=False`，不解析
      `HTTP_PROXY` / `NO_PROXY` 等环境变量。

    异常：
    - ValueError / TypeError：httpx 在构造客户端时校验 timeout 失败。
    """
    httpx_timeout = httpx.Timeout(timeout)
    return (
        httpx.Client(trust_env=False, timeout=httpx_timeout),
        httpx.AsyncClient(trust_env=False, timeout=httpx_timeout),
    )


def build_chat_model(
    settings: Settings | None = None,
    *,
    temperature: float = DEFAULT_TEMPERATURE,
) -> BaseChatModel:
    """按配置创建对话模型实例。

    参数：
    - settings：配置对象；为 None 时使用 `get_settings()` 全局配置。
    - temperature：采样温度，允许范围 0.2–0.4，默认 0.3。

    返回：
    - `ChatOpenAI`（地址以 `/v1` 结尾或配置了 `OLLAMA_API_KEY`）或
      `ChatOllama`（本地 Ollama 原生接口）实例。

    异常：
    - ValueError：`temperature` 超出 `[0.2, 0.4]`。

    副作用：
    - OpenAI 兼容模式会创建并持有 `httpx.Client` / `httpx.AsyncClient`
      连接池；长期复用的单例模型无需关闭，一次性实例用完后应调用
      `close_chat_model()` 释放。

    说明：
    - OpenAI 兼容模式显式设置 `max_retries=0`：OpenAI SDK 默认重试 2 次，
      会把 120s 推理超时放大到数分钟；重试策略交由编排层统一控制，两个后端
      行为保持一致。
    """
    if not MIN_TEMPERATURE <= temperature <= MAX_TEMPERATURE:
        raise ValueError(
            f"temperature 必须在 {MIN_TEMPERATURE}–{MAX_TEMPERATURE} 之间，收到 {temperature}"
        )

    cfg = settings or get_settings()
    timeout = float(cfg.ollama_timeout)

    if cfg.ollama_uses_openai_compat:
        # 只允许使用模型网关自己的密钥：不复用 OPENAI_API_KEY，避免把 OpenAI
        # 密钥发送到局域网/第三方兼容网关；未配置时用占位值（本地无鉴权网关）
        api_key = cfg.ollama_api_key.get_secret_value() or _OPENAI_PLACEHOLDER_API_KEY
        http_client, http_async_client = _build_http_clients(timeout)
        try:
            model: BaseChatModel = ChatOpenAI(
                model=cfg.ollama_model,
                base_url=cfg.ollama_base_url,
                api_key=SecretStr(api_key),
                temperature=temperature,
                timeout=timeout,
                http_client=http_client,
                http_async_client=http_async_client,
                # 显式禁用 ChatOpenAI 的 TCP socket transport 注入，网络行为
                # 完全由上面的自定义 httpx 客户端控制
                http_socket_options=(),
                max_retries=0,
            )
        except Exception:
            # 构造失败时释放已创建的连接池，避免每次失败都泄漏连接资源
            _close_httpx_clients([http_client], [http_async_client])
            raise
        logger.debug(
            "llm_client_created",
            backend="openai_compat",
            model=cfg.ollama_model,
            timeout_seconds=timeout,
        )
        return model

    # ChatOllama 的 client_kwargs 会透传给 ollama.Client / httpx，trust_env=False
    # 同样用于规避 NO_PROXY 含 [::1] 的问题
    client_kwargs: dict[str, Any] = {"trust_env": False, "timeout": timeout}
    model = ChatOllama(
        model=cfg.ollama_model,
        base_url=cfg.ollama_base_url,
        temperature=temperature,
        client_kwargs=client_kwargs,
        async_client_kwargs=client_kwargs,
    )
    logger.debug(
        "llm_client_created",
        backend="ollama_native",
        model=cfg.ollama_model,
        timeout_seconds=timeout,
    )
    return model


def _iter_httpx_clients(
    model: BaseChatModel,
) -> tuple[list[httpx.Client], list[httpx.AsyncClient]]:
    """从模型实例中提取由 `build_chat_model()` 创建、需要显式关闭的 httpx 客户端。

    LangChain 1.x 的 `BaseChatModel` 没有统一的 `close()` 接口，这里按后端做防御式
    提取（取不到或类型不符就跳过）：
    - `ChatOpenAI`：直接读取构造时传入的 `http_client` / `http_async_client`；
    - `ChatOllama`：内部 `ollama.Client` / `ollama.AsyncClient` 的 `_client` 属性
      持有 httpx 客户端（属于私有属性，仅用于资源回收，失败不影响主流程）。

    参数：
    - model：`build_chat_model()` 返回的模型实例，也可能是测试中的假模型。

    返回：
    - `(sync_clients, async_clients)`，已去重；无对应客户端时为空列表。
    """
    sync_clients: list[httpx.Client] = []
    async_clients: list[httpx.AsyncClient] = []
    seen: set[int] = set()

    candidates: list[Any] = [
        getattr(model, "http_client", None),
        getattr(model, "http_async_client", None),
        getattr(getattr(model, "_client", None), "_client", None),
        getattr(getattr(model, "_async_client", None), "_client", None),
    ]
    for candidate in candidates:
        if isinstance(candidate, httpx.Client) and id(candidate) not in seen:
            seen.add(id(candidate))
            sync_clients.append(candidate)
        elif isinstance(candidate, httpx.AsyncClient) and id(candidate) not in seen:
            seen.add(id(candidate))
            async_clients.append(candidate)
    return sync_clients, async_clients


def _close_httpx_clients(
    sync_clients: list[httpx.Client],
    async_clients: list[httpx.AsyncClient],
) -> None:
    """关闭给定的 httpx 客户端，异步客户端在无事件循环时用 `asyncio.run` 关闭。

    参数：
    - sync_clients：待关闭的同步客户端列表。
    - async_clients：待关闭的异步客户端列表。

    副作用：
    - 关闭客户端连接池；已关闭的客户端会跳过。

    说明：
    - 若当前线程已有运行中的事件循环，同步函数不能阻塞 `asyncio.run()`，此时
      跳过异步客户端并记录警告（`verify_connectivity` 本就不应在事件循环中调用，
      该分支只用于兜底，避免抛出新异常掩盖原始错误）。
    """
    for sync_client in sync_clients:
        if not sync_client.is_closed:
            sync_client.close()

    pending_async = [client for client in async_clients if not client.is_closed]
    if not pending_async:
        return

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        loop_running = False
    else:
        loop_running = True

    if loop_running:
        logger.warning(
            "llm_close_async_skipped",
            client_count=len(pending_async),
            reason="running_event_loop",
        )
        return

    async def _aclose_all() -> None:
        """并发关闭所有异步客户端。"""
        await asyncio.gather(*(client.aclose() for client in pending_async))

    asyncio.run(_aclose_all())


def close_chat_model(model: BaseChatModel) -> None:
    """释放 `build_chat_model()` 创建的底层 HTTP 连接池（同步 + 异步）。

    适用于连通性验证等一次性模型实例；长期复用的单例模型无需调用。

    参数：
    - model：`build_chat_model()` 返回的模型实例（也兼容无底层客户端的假模型）。

    返回：
    - 无返回值。

    副作用：
    - 关闭连接池后该模型实例不可再复用（继续 `invoke` / `ainvoke` 会报错）；
    - 若无事件循环，会在内部执行 `asyncio.run()` 关闭异步客户端。
    """
    sync_clients, async_clients = _iter_httpx_clients(model)
    _close_httpx_clients(sync_clients, async_clients)


def _extract_text(content: Any) -> str:
    """从模型响应内容中提取纯文本。

    参数：
    - content：`AIMessage.content`，可能是字符串，也可能是内容块列表
      （如 `[{"type": "text", "text": "..."}]`）。

    返回：
    - 拼接后的纯文本；无法识别的类型退化为 `str(content)`。
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "".join(parts)
    return str(content)


def verify_connectivity(
    settings: Settings | None = None,
    *,
    prompt: str = DEFAULT_VERIFY_PROMPT,
) -> str:
    """发起一次真实推理，验证模型服务在线且可生成内容。

    参数：
    - settings：配置对象；为 None 时使用全局配置。
    - prompt：验证用提示词，默认让模型简单自我介绍。

    返回：
    - 去除首尾空白后的模型输出文本（非空）。

    异常：
    - ValueError：`prompt` 为空白串。
    - RuntimeError：模型返回内容为空（视为不可用）。
    - `openai.APIConnectionError` / `openai.APITimeoutError`（OpenAI 兼容模式）或
      `httpx.HTTPError`（Ollama 原生模式）等模型调用异常：网络不可达、鉴权失败或
      推理超时等，由调用方决定重试或降级。

    副作用：
    - 发起一次同步阻塞推理调用，不要在异步事件循环中直接调用；
    - 调用结束（无论成功与否）都会关闭本次创建的底层 HTTP 连接池；
    - 不修改进程环境变量（`NO_PROXY` 清理仅在 CLI 入口 `main()` 中执行）。
    """
    if not prompt.strip():
        raise ValueError("prompt 不能为空")
    cfg = settings or get_settings()
    model = build_chat_model(cfg)
    started = time.perf_counter()
    try:
        response = model.invoke(prompt)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
    finally:
        close_chat_model(model)
    text = _extract_text(response.content).strip()
    if not text:
        raise RuntimeError("模型返回内容为空，连通性验证失败")
    logger.info(
        "llm_connectivity_ok",
        model=cfg.ollama_model,
        elapsed_ms=elapsed_ms,
        answer_chars=len(text),
    )
    return text


def main() -> int:
    """命令行连通性验证入口，返回进程退出码。

    返回：0 表示推理成功，1 表示失败（异常已转为可读提示，不抛出）。

    副作用：清理当前进程 `NO_PROXY` 中的 `[::1]`，避免手动排查脚本时其它 SDK
    读取该环境变量踩坑；库函数 `verify_connectivity` 不做此修改。
    """
    sanitize_no_proxy()
    settings = get_settings()
    backend = (
        "OpenAI 兼容接口" if settings.ollama_uses_openai_compat else "Ollama 原生接口"
    )
    print(f"服务地址: {settings.ollama_base_url}")
    print(f"目标模型: {settings.ollama_model}")
    print(f"接口模式: {backend}")
    try:
        text = verify_connectivity(settings)
    except Exception as exc:  # noqa: BLE001 - CLI 需要统一转成退出码
        print(f"[错误] 模型连通性验证失败: {type(exc).__name__}: {exc}")
        return 1
    print("[✓] 模型连通，输出如下：")
    print("-" * 40)
    print(text)
    print("-" * 40)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
