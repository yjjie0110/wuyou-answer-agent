"""FastAPI 应用装配（M0 骨架）。

分层约定：
- 路由模块只负责 HTTP 协议适配与参数校验；
- 业务逻辑放在 `agent` / `rag` 等下层模块；
- 依赖方向：`api` → `agent` → `rag` → `config` / `db`，下层不得反向导入上层。

当前阶段仅提供「网站在线咨询」链路；微信服务号渠道为后续阶段，
`wechat/` 包仅保留占位说明，不注册任何路由。
"""

from fastapi import FastAPI

from wuyou_answer_agent.api import admin, chat, health
from wuyou_answer_agent.config import get_settings
from wuyou_answer_agent.observability.logging import configure_logging


def create_app() -> FastAPI:
    """创建并装配 FastAPI 应用。

    拆成工厂函数便于测试中按需创建独立实例。
    启动时按 `LOG_LEVEL` 初始化一次结构化日志（`configure_logging` 幂等，
    多次创建应用不会重复配置）。
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, debug=settings.debug)

    # 健康检查：供 Nginx / 隧道做存活探测
    app.include_router(health.router)
    # 网站聊天接口：V1 同步返回答案（当前阶段唯一业务渠道）
    app.include_router(chat.router)
    # 管理入口：P1，需鉴权且不对公网暴露
    app.include_router(admin.router)
    # 预留口子：后续阶段接入微信服务号时，在此挂载 `wechat.router.router`
    return app


# uvicorn 通过模块级变量 `app` 加载应用
app = create_app()
