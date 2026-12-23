"""多轮会话上下文（FR-05，M2 实现）。

存储约定（架构 7.1 节）：
- Redis Key：`session:{channel}:{user_id}`；
- 类型：list / json，保存最近若干轮问答；
- TTL：30 分钟滑动过期，每次读写后刷新；
- 隔离：不同渠道使用不同 channel 前缀（当前仅 `web`，预留 `wechat`），互不串台；多实例共享 Redis。

历史裁剪：使用 tiktoken 按 token 预算裁剪（V1 可先粗取最近 10 轮）。
"""

from wuyou_answer_agent.schemas import Query


async def get_history(query: Query) -> list[dict[str, str]]:
    """读取指定会话的历史消息。

    参数：
    - query：统一查询对象，`query.channel` 与 `query.user_id` 组成会话 key。

    返回：
    - 历史消息列表，元素形如 `{"role": "user", "content": "..."}`
      或 `{"role": "assistant", "content": "..."}`；无历史时返回空列表。
    """
    raise NotImplementedError("M2: 实现 Redis 会话历史读取")


async def append_history(query: Query, question: str, answer: str) -> None:
    """追加一轮问答到会话历史并刷新过期时间。

    参数：
    - query：统一查询对象，用于定位会话 key；
    - question：本轮用户问题；
    - answer：本轮 AI 回答。

    说明：写入后需重新设置 30 分钟滑动的 TTL。
    """
    _ = (query, question, answer)
    raise NotImplementedError("M2: 实现 Redis 会话历史写入")
