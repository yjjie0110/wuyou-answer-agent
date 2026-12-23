"""ASGI 入口：`uvicorn wuyou_answer_agent.main:app`。

真正的路由装配逻辑在 `api/app.py`，这里只做转发，
保证启动命令与 CLAUDE.md 约定一致。
"""

from wuyou_answer_agent.api.app import app

__all__ = ["app"]
