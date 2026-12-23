"""无忧智能客服 Agent 包入口。

启动方式：
- `uv run wuyou-answer-agent`（读取 pyproject.toml 的 [project.scripts] 入口）
- `uv run uvicorn wuyou_answer_agent.main:app --reload`（直接指定 ASGI 对象）
"""


def main() -> None:
    """命令行入口：读取配置并启动 uvicorn 服务。

    使用字符串 `"wuyou_answer_agent.main:app"` 而非导入后的 app 对象，
    这样开启 reload 时 uvicorn 可以在子进程中重新导入应用。
    """
    import uvicorn

    from wuyou_answer_agent.config import get_settings

    # 延迟导入 uvicorn 与配置，避免仅 `import wuyou_answer_agent` 时就加载依赖
    settings = get_settings()
    uvicorn.run(
        "wuyou_answer_agent.main:app",
        host=settings.app_host,
        port=settings.app_port,
        # reload 仅建议在开发调试时开启（DEBUG=true）
        reload=settings.debug,
    )
