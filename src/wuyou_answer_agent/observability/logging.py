"""结构化日志配置（FR-31，S1-01 实现）。

使用 structlog 输出 JSON 结构化日志，统一携带字段：
- channel：来源渠道（当前阶段为 web；后续预留 wechat）
- session_id：会话 ID
- elapsed_ms：处理耗时（毫秒）
- source：回答来源（rag / fallback / handoff）

安全要求（不可违背）：
- 严禁记录任何密钥、AppSecret、access_token、数据库口令；
- 严禁记录客户联系方式、地址等敏感信息明文；
- 日志级别通过 `Settings.log_level` 控制。

实现说明：
- 所有日志经 `_redact_sensitive` 处理器兜底脱敏：敏感字段名（api_key、token、
  password 等）的值替换为 `***`，字符串中的手机号、邮箱与 `sk-*` 形态密钥
  替换为占位符，避免误记敏感信息；
- `configure_logging` 幂等：应用启动时只配置一次，测试或运行期切换级别时重新配置。
"""

from __future__ import annotations

import logging as stdlib_logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

__all__ = [
    "bind_request_context",
    "clear_request_context",
    "configure_logging",
]

_REDACTED = "***"
"""敏感字段值被替换后的占位文本。"""

_PHONE_PLACEHOLDER = "[手机号已脱敏]"
"""日志中中国大陆手机号的脱敏占位符。"""

_EMAIL_PLACEHOLDER = "[邮箱已脱敏]"
"""日志中邮箱地址的脱敏占位符。"""

_SECRET_PLACEHOLDER = "[密钥已脱敏]"
"""日志中疑似 API Key 文本的脱敏占位符。"""

_DEFAULT_FIELDS = ("channel", "session_id", "elapsed_ms", "source")
"""每条日志统一携带的上下文字段；未绑定时输出 null，保证字段结构稳定。"""

# 字段名命中以下任一关键字即视为敏感字段（大小写不敏感，允许分隔符）
_SENSITIVE_KEY_PATTERN = re.compile(
    r"(secret|password|passwd|token|api[_-]?key|authorization)",
    re.IGNORECASE,
)

# 中国大陆手机号：1 开头、第二位 3-9、共 11 位数字，前后不能是其它数字
_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

# 常见邮箱地址形态（够用即可，不追求 RFC 完备）
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# OpenAI 风格密钥（sk-...），避免异常消息或上下文误带出密钥
_SECRET_TOKEN_PATTERN = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")

_configured_level: int | None = None
"""当前已配置的日志级别数值；用于判断是否需要重复配置。"""


def _add_default_fields(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """为每条日志补齐统一上下文字段（缺失时填 None）。

    说明：该处理器位于 `merge_contextvars` 之后，因此通过
    `bind_request_context` 绑定的值会优先保留。
    """
    _ = (logger, method_name)
    for field in _DEFAULT_FIELDS:
        event_dict.setdefault(field, None)
    return event_dict


def _is_sensitive_key(key: str) -> bool:
    """判断字段名是否属于敏感字段（如 api_key / token / password）。"""
    return bool(_SENSITIVE_KEY_PATTERN.search(key))


def _redact_text(value: str) -> str:
    """对字符串中的手机号、邮箱与疑似密钥进行脱敏替换。"""
    value = _PHONE_PATTERN.sub(_PHONE_PLACEHOLDER, value)
    value = _EMAIL_PATTERN.sub(_EMAIL_PLACEHOLDER, value)
    return _SECRET_TOKEN_PATTERN.sub(_SECRET_PLACEHOLDER, value)


def _redact_value(value: Any) -> Any:
    """递归脱敏任意值（字符串、字典、列表/元组），其它类型原样返回。"""
    if isinstance(value, str):
        return _redact_text(value)
    # 字典分支：逐项脱敏；键名命中敏感字段（如 token/password）时值直接替换为 ***，否则递归处理其值
    if isinstance(value, dict):
        return {
            key: _REDACTED if _is_sensitive_key(str(key)) else _redact_value(item)
            for key, item in value.items()
        }
    # 列表/元组分支：逐元素递归脱敏，统一返回 list（tuple 也会被转成 list）
    if isinstance(value, (list, tuple)):
        return [_redact_value(item) for item in value]
    # 其它类型（数字、None 等）：无需脱敏，原样返回
    return value


# 脱敏处理器：作为 JSON 渲染前的最后一道兜底，遍历日志字段逐个脱敏后再交给下游渲染
def _redact_sensitive(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """脱敏处理器：遮蔽敏感字段值并清理字符串中的联系方式/密钥。

    作为 JSON 渲染前的最后一道兜底，即使调用方误把密钥或手机号放进日志
    参数，也不会以明文落盘。
    """
    _ = (logger, method_name)
    for key, value in list(event_dict.items()):
        if _is_sensitive_key(str(key)):
            event_dict[key] = _REDACTED
        else:
            event_dict[key] = _redact_value(value)
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    """初始化 structlog 全局配置。

    配置内容：上下文合并、统一字段补齐、级别字段、ISO 时间戳、敏感信息脱敏、
    异常栈格式化与 JSON 渲染，并按 `level` 过滤。

    参数：
    - level：日志级别名称（DEBUG / INFO / WARNING / ERROR / CRITICAL，大小写不敏感）
      或对应数字（如 `"20"`），通常传入 `Settings.log_level`。

    返回值：
    - 无（None）：只完成全局日志配置，不返回任何值。

    异常：
    - ValueError：`level` 不是受支持的日志级别。

    副作用：
    - 修改 structlog 全局配置与标准库 root logger 级别；
    - 幂等：同一级别重复调用直接返回，不重复挂载 handler；级别变化时重新配置，
      使已创建的惰性 logger（如模块级 `structlog.get_logger(__name__)`）生效。
    """
    global _configured_level
    # 归一化入参：去除首尾空白并转大写，兼容 "info"、" 20 " 等写法
    normalized = level.strip().upper()
    numeric_level: int | None
    # 支持两种入参：纯数字（如 "20"）直接解析为数值级别，否则按级别名称查表
    if normalized.isdigit():
        numeric_level = int(normalized)
    else:
        numeric_level = stdlib_logging.getLevelNamesMapping().get(normalized)
    # 无法识别的级别：明确抛错，避免静默落入错误配置
    if numeric_level is None:
        raise ValueError(f"不支持的日志级别: {level!r}")
    # 幂等短路：级别与上次配置相同则直接返回，避免重复挂载 handler
    if _configured_level == numeric_level:
        return

    structlog.configure(
        processors=[
            # 先合并 contextvars 绑定的 channel / session_id 等上下文
            structlog.contextvars.merge_contextvars,
            # 为每条日志补齐 channel/session_id/elapsed_ms/source 默认字段
            _add_default_fields,
            # 注入日志级别字段（level）
            structlog.processors.add_log_level,
            # 注入 UTC 的 ISO 格式时间戳，字段名为 timestamp
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            # JSON 渲染前兜底脱敏，防止密钥、手机号等敏感信息落盘
            _redact_sensitive,
            # 将异常栈格式化为字符串字段，便于结构化检索
            structlog.processors.format_exc_info,
            # 最终以 JSON 渲染输出（ensure_ascii=False 保留中文原样）
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        # 低于阈值的日志在调用入口即被丢弃，避免不必要的处理开销
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(),
        # 关闭 logger 缓存，保证级别变化重新配置后立即生效
        cache_logger_on_first_use=False,
    )

    # 同步标准库 logging（uvicorn / sqlalchemy 等），仅在未配置 handler 时加默认 handler，
    # 避免重复调用造成日志重复输出
    root_logger = stdlib_logging.getLogger()
    root_logger.setLevel(numeric_level)
    if not root_logger.handlers:
        stdlib_logging.basicConfig(
            level=numeric_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
    # 记录本次已生效级别，作为下次调用幂等判断的依据
    _configured_level = numeric_level


def bind_request_context(
    *, channel: str | None = None, session_id: str | None = None
) -> None:
    """将渠道与会话上下文绑定到当前异步上下文，后续日志自动携带。

    参数：
    - channel：来源渠道（当前阶段为 `web`），为 None 时不绑定；
    - session_id：会话 ID，为 None 时不绑定。

    返回值：
    - 无（None）：仅完成上下文绑定，不返回任何值。

    说明：基于 `structlog.contextvars`，绑定值在请求处理结束时应调用
    `clear_request_context` 清理，避免上下文串到其它请求。
    """
    # 用元组对直接遍历，省去临时 dict 的构造；跳过 None 以免用空值覆盖已绑定的上下文
    values = {
        name: value
        for name, value in (("channel", channel), ("session_id", session_id))
        if value is not None
    }
    # 全部为 None 时无需绑定，避免一次无意义的 contextvars 调用
    if values:
        structlog.contextvars.bind_contextvars(**values)


def clear_request_context() -> None:
    """清除当前异步上下文绑定的全部日志字段（防止跨请求串台）。"""
    structlog.contextvars.clear_contextvars()
