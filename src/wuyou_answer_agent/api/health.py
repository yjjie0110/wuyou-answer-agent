"""健康检查路由（FR-33）。"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """存活探针。

    当前 M0 只返回固定 ok，保证服务启动后即可探测；
    M3 再补充对模型网关、Redis 等关键依赖的可达性检查，
    依赖不可达时返回 503，避免 Nginx 或隧道把流量转发到异常实例。
    """
    # TODO(M3): 探测模型网关与 Redis 可达性，异常时返回 503
    return {"status": "ok"}
