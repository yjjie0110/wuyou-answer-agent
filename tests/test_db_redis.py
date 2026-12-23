"""Redis 连接封装测试（M1-02）。"""

from typing import Any

import pytest
from structlog.testing import capture_logs

from wuyou_answer_agent.config import Settings
from wuyou_answer_agent.db import redis as redis_module


class _FakeRedis:
    """内存版异步 Redis，仅实现封装层用到的 set/get/setex。"""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def set(
        self, key: str, value: str, nx: bool = False, ex: int | None = None
    ) -> bool | None:
        if nx and key in self.store:
            return None
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return True

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def setex(self, key: str, time: int, value: str) -> bool:
        self.store[key] = value
        self.ttls[key] = time
        return True


@pytest.mark.asyncio
async def test_setnx_get_setex_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    """封装函数应正确透传 NX/EX/TTL 语义。"""
    fake = _FakeRedis()
    monkeypatch.setattr(redis_module, "get_redis_client", lambda: fake)

    assert await redis_module.setnx("cache:lock:1", "1", 300) is True
    assert await redis_module.setnx("cache:lock:1", "1", 300) is False
    assert await redis_module.get("cache:lock:1") == "1"
    assert fake.ttls["cache:lock:1"] == 300

    assert await redis_module.setex("session:web:s1", "history", 1800) is True
    assert await redis_module.get("session:web:s1") == "history"
    # 注意 redis-py 的 setex 参数顺序是 (key, time, value)
    assert fake.ttls["session:web:s1"] == 1800
    assert await redis_module.get("not-exist") is None


@pytest.mark.asyncio
async def test_ttl_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    """非法 TTL 直接抛 ValueError，避免写入永不过期的 key。"""
    monkeypatch.setattr(redis_module, "get_redis_client", lambda: _FakeRedis())
    with pytest.raises(ValueError):
        await redis_module.setnx("k", "v", 0)
    with pytest.raises(ValueError):
        await redis_module.setex("k", "v", -1)


@pytest.mark.asyncio
async def test_redis_failure_degrades_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Redis 不可用时返回安全默认值并记录明确日志，不拖垮回调。"""

    def _broken_client() -> Any:
        raise ConnectionError("redis down")

    monkeypatch.setattr(redis_module, "get_redis_client", _broken_client)

    with capture_logs() as logs:
        assert await redis_module.setnx("cache:lock:1", "secret-value", 300) is True
        assert await redis_module.get("session:web:s1") is None
        assert (
            await redis_module.setex("session:web:s1", "secret-history", 1800) is False
        )

    events = [entry["event"] for entry in logs]
    assert events == ["redis_setnx_failed", "redis_get_failed", "redis_setex_failed"]
    for entry in logs:
        assert entry["error_type"] == "ConnectionError"
        assert "secret" not in str(entry)


def test_get_redis_client_uses_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """客户端应从配置读取 REDIS_URL 并开启 decode_responses 与超时。"""
    captured: dict[str, Any] = {}
    sentinel = object()

    def fake_from_url(url: str, **kwargs: Any) -> object:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return sentinel

    monkeypatch.setattr(
        redis_module,
        "get_settings",
        lambda: Settings(_env_file=None, redis_url="redis://example:6380/2"),
    )
    monkeypatch.setattr(redis_module.Redis, "from_url", staticmethod(fake_from_url))
    redis_module.reset_redis_client()
    try:
        assert redis_module.get_redis_client() is sentinel
    finally:
        redis_module.reset_redis_client()

    assert captured["url"] == "redis://example:6380/2"
    assert captured["kwargs"]["decode_responses"] is True
    assert captured["kwargs"]["socket_connect_timeout"] > 0
    assert captured["kwargs"]["socket_timeout"] > 0
