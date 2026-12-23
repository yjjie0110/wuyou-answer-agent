"""Redis 连接封装（M1-02）：统一异步客户端与 key 命名规范。

设计目标：
1. 单一客户端：所有业务模块通过本模块获取 Redis 客户端，`REDIS_URL` 只从
   `Settings` 读取，不在业务代码中硬编码连接串。
2. key 命名规范（由调用方传入完整 key）：
   - `session:{channel}:{user_id}`：多轮会话历史（当前阶段 `channel=web`，30 分钟滑动）
   - 后续新增渠道或缓存时沿用 `{domain}:{id}` 冒号分隔约定，避免跨业务冲突
3. 故障降级：Redis 不可达时**不得**让网站接口或后续渠道回调抛异常。
   封装函数捕获异常、记录结构化日志（不含 key 的 value，避免泄露敏感值）
   并返回安全默认值：
   - `get`   → `None`（调用方按缓存未命中处理）
   - `setnx` → `True`（fail-open 放行，宁可重复处理也不丢用户消息）
   - `setex` → `False`（缓存写入失败，不影响主流程）
"""

from functools import lru_cache

import structlog
from redis.asyncio import Redis

from wuyou_answer_agent.config import get_settings

logger = structlog.get_logger(__name__)

_CONNECT_TIMEOUT_SECONDS = 2.0
"""连接与读写超时（秒）。

网站接口与后续渠道回调都要求快速响应，Redis 故障时必须快速失败并降级，
不能因默认的无限等待拖垮请求处理。
"""


@lru_cache(maxsize=1)
def get_redis_client() -> Redis:
    """创建并缓存全局异步 Redis 客户端。

    `Redis.from_url` 本身不建立网络连接（懒加载），因此导入或首次获取客户端
    不会因 Redis 未启动而失败；真正的连接错误会在执行命令时抛出并在线程封装函数中处理。

    返回：配置了 `decode_responses=True` 的异步 Redis 客户端单例。
    """
    settings = get_settings()
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=_CONNECT_TIMEOUT_SECONDS,
        socket_timeout=_CONNECT_TIMEOUT_SECONDS,
    )


def reset_redis_client() -> None:
    """清除缓存的 Redis 客户端。

    供测试替换配置（如切换 `REDIS_URL`）或需要重建连接池时调用。
    """
    get_redis_client.cache_clear()


async def setnx(key: str, value: str, ttl_seconds: int) -> bool:
    """原子写入 `SET key value NX EX ttl_seconds`，用于幂等去重。

    参数：
    - key：完整 key（例如 `session:web:{session_id}`）；
    - value：写入值（不会出现在日志中）；
    - ttl_seconds：过期秒数，必须为正整数。

    返回：
    - True：写入成功（key 原先不存在）；或 Redis 不可用时的降级放行；
    - False：key 已存在。

    异常：
    - ValueError：`ttl_seconds <= 0`。
    """
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds 必须为正整数")
    try:
        # redis-py 在 NX 条件下设置成功返回 True，已存在返回 None
        result = await get_redis_client().set(key, value, nx=True, ex=ttl_seconds)
    except Exception as exc:  # noqa: BLE001 - Redis 故障需降级放行，不能拖垮请求处理
        logger.warning(
            "redis_setnx_failed",
            key=key,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        # fail-open：无法确认是否重复时优先保证请求被处理
        return True
    return bool(result)


async def get(key: str) -> str | None:
    """读取字符串缓存。

    参数：
    - key：完整 key（例如 `session:web:{session_id}`）。

    返回：key 存在时返回字符串值，不存在或 Redis 不可用时返回 None。
    """
    try:
        value = await get_redis_client().get(key)
    except Exception as exc:  # noqa: BLE001 - Redis 故障时按缓存未命中降级
        logger.warning(
            "redis_get_failed",
            key=key,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return None
    if value is None:
        return None
    return value if isinstance(value, str) else str(value)


async def setex(key: str, value: str, ttl_seconds: int) -> bool:
    """写入带过期时间的字符串缓存（`SETEX`）。

    参数：
    - key：完整 key（例如 `session:web:{session_id}`）；
    - value：写入值（不会出现在日志中）；
    - ttl_seconds：过期秒数，必须为正整数。

    返回：True 表示写入成功；False 表示 Redis 不可用或写入失败。

    异常：
    - ValueError：`ttl_seconds <= 0`。
    """
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds 必须为正整数")
    try:
        # 注意 redis-py 的 setex 参数顺序为 (name, time, value)，与封装函数顺序不同
        result = await get_redis_client().setex(key, ttl_seconds, value)
    except Exception as exc:  # noqa: BLE001 - 缓存写入失败不应中断主流程
        logger.warning(
            "redis_setex_failed",
            key=key,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return False
    return bool(result)
