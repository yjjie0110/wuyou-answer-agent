"""应用配置模块（M0 已实现）。

设计原则：
1. 单一配置源：所有运行时配置统一由 `Settings` 从环境变量 / `.env` 读取，
   业务代码只通过 `get_settings()` 获取配置，禁止直接读取 `os.environ`。
2. 密钥保护：AppSecret、API Key、管理 Token 等敏感字段一律用 `SecretStr`，
   打印或写日志时只会显示 `**********`，避免泄露。
3. 契约同步：`Settings` 中每新增一个字段，必须同步更新：
   - 项目根目录 `.env.example`（可提交的模板）
   - `docs/ARCHITECTURE.md` 第 8 节配置清单
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置模型，环境变量名与字段名大小写不敏感地对应。

    例如字段 `app_name` 会读取环境变量 `APP_NAME`。
    变量优先级：当前类默认值 < .env < 操作系统环境变量 < 显式构造参数
    """

    model_config = SettingsConfigDict(
        # 默认读取当前工作目录下的 .env；测试中可传 `_env_file=None` 跳过
        env_file=".env",
        env_file_encoding="utf-8",
        # 忽略 .env 中未在模型中声明的变量，避免历史残留变量导致启动失败
        extra="ignore",
        # 环境变量名不区分大小写（APP_PORT / app_port 均可识别）
        case_sensitive=False,
    )

    # ------------------------------------------------------------------
    # 应用基础配置
    # ------------------------------------------------------------------
    app_name: str = "wuyou-answer-agent"
    """应用名称，用于 FastAPI 文档标题与日志标识。"""

    app_env: Literal["development", "production", "test"] = "development"
    """运行环境：development / production / test，限制取值防止拼写错误。"""

    app_host: str = "0.0.0.0"
    """uvicorn 监听地址；0.0.0.0 表示接受所有网卡访问（生产由 Nginx 反代）。"""

    app_port: int = 8000
    """uvicorn 监听端口；对外提供 HTTPS 入口时由 Nginx / 隧道转发到本端口。"""

    debug: bool = False
    """调试模式；为 True 时 uvicorn 开启热重载，同时传给 FastAPI(debug=...)。"""

    log_level: str = "INFO"
    """日志级别（DEBUG / INFO / WARNING / ERROR），由 observability 模块使用。"""

    # ------------------------------------------------------------------
    # OpenAI / 兼容接口
    # ------------------------------------------------------------------
    openai_api_key: SecretStr = SecretStr("")
    """OpenAI 或其它兼容服务的 API Key，空字符串表示未配置。"""

    openai_base_url: str = "https://api.openai.com/v1"
    """OpenAI 兼容接口的基础地址，通常以 `/v1` 结尾。"""

    openai_model: str = "gpt-4o-mini"
    """OpenAI 接口使用的模型名。"""

    # ------------------------------------------------------------------
    # Ollama 本地模型 / OpenAI 兼容网关（当前项目实际使用的模型入口）
    # ------------------------------------------------------------------
    ollama_base_url: str = "http://localhost:11434"
    """模型服务地址。

    注意：当前 `.env` 可能指向局域网 OpenAI 兼容网关（以 `/v1` 结尾），
    而不是本机 Ollama 的 11434 端口。
    """

    ollama_model: str = "deepseek-r1"
    """模型名称，DeepSeek 系列 reasoning 模型首次加载较慢。"""

    ollama_api_key: SecretStr = SecretStr("")
    """模型网关 API Key；本地 Ollama 原生接口可留空。"""

    ollama_timeout: int = Field(default=120, ge=1)
    """单次模型推理超时（秒）。

    默认 120 秒：DeepSeek reasoning 类模型首次加载常超过几十秒，
    切勿用短超时误判服务不可用。pydantic 校验保证至少 1 秒。
    """

    # ------------------------------------------------------------------
    # LangSmith 追踪（P2，按需开启）
    # ------------------------------------------------------------------
    langchain_tracing_v2: bool = False
    """是否开启 LangSmith 链路追踪，默认关闭以免外发数据。"""

    langchain_api_key: SecretStr = SecretStr("")
    """LangSmith API Key，开启追踪时必填。"""

    langchain_project: str = "wuyou-answer-agent"
    """LangSmith 项目名。"""

    # ------------------------------------------------------------------
    # Qdrant 向量库（知识库检索）
    # ------------------------------------------------------------------
    qdrant_url: str = "http://localhost:6333"
    """Qdrant HTTP 服务地址。"""

    qdrant_api_key: SecretStr = SecretStr("")
    """Qdrant API Key，本地无鉴权部署可留空。"""

    # ------------------------------------------------------------------
    # Redis（会话上下文、缓存与后续渠道共用的短期状态）
    # ------------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    """Redis 连接串（含库编号）。

    多实例部署时以下状态必须放 Redis 共享，不能放进程内存：
    - `session:{channel}:{user_id}` 多轮会话历史（当前阶段渠道为 `web`）
    - 后续渠道接入时按 `f"{channel}:{user_id}"` 统一命名空间隔离
    """

    # ------------------------------------------------------------------
    # PostgreSQL（文档元数据、会话审计日志、未命中问题回流）
    # ------------------------------------------------------------------
    database_url: str = "postgresql+psycopg://user:password@localhost:5432/wuyou"
    """SQLAlchemy 连接串；驱动为 psycopg3，格式 `postgresql+psycopg://...`。"""

    # ------------------------------------------------------------------
    # 业务参数
    # ------------------------------------------------------------------
    rag_top_k: int = Field(default=3, ge=1, le=20)
    """RAG 检索召回的知识片段条数，默认 3；限制 1–20 避免过大上下文拖慢推理。"""

    admin_token: SecretStr = SecretStr("")
    """管理接口（/admin/*）鉴权 Token；P1 启用，空字符串表示未配置。"""

    @property
    def ollama_uses_openai_compat(self) -> bool:
        """判断模型地址应走 OpenAI 兼容接口还是 Ollama 原生接口。

        适配规则（见 CLAUDE.md 第 5 节）：
        - 地址以 `/v1` 结尾，或配置了 `OLLAMA_API_KEY` → 走 OpenAI 兼容接口
          （`langchain_openai.ChatOpenAI`，传 base_url + api_key + model）
        - 否则 → 走 Ollama 原生接口（`/api/tags`、`/api/generate`）
        """
        base_url = self.ollama_base_url.rstrip("/")
        return base_url.endswith("/v1") or bool(self.ollama_api_key.get_secret_value())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """获取全局配置单例。

    使用 `lru_cache` 保证进程内只解析一次 `.env`；
    测试中如需切换环境变量，可调用 `get_settings.cache_clear()` 后重新获取。
    """
    return Settings()
