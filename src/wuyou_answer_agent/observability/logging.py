"""结构化日志配置（FR-31，M3 实现）。

使用 structlog 输出 JSON 结构化日志，统一携带字段：
- channel：来源渠道（当前阶段为 web；后续预留 wechat）
- session_id：会话 ID
- elapsed_ms：处理耗时（毫秒）
- source：回答来源（rag / fallback / handoff）

安全要求（不可违背）：
- 严禁记录任何密钥、AppSecret、access_token、数据库口令；
- 严禁记录客户联系方式、地址等敏感信息明文；
- 日志级别通过 `Settings.log_level` 控制。
"""


def configure_logging(level: str = "INFO") -> None:
    """初始化 structlog 全局配置。

    参数：
    - level：日志级别，通常传入 `Settings.log_level`（如 INFO / DEBUG）。

    说明：应在应用启动时调用一次；M3 实现 JSON 渲染、时间戳与级别过滤。
    """
    _ = level
    # TODO(M3): 配置 structlog（时间戳、日志级别、JSON 输出、按 LOG_LEVEL 过滤）
    raise NotImplementedError("M3: 实现结构化日志配置")
