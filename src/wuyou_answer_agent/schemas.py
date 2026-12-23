"""渠道无关的统一数据结构（对应架构文档 6.3 节）。

设计目的：
- 当前阶段仅实现网站渠道（`web`）；`wechat` 渠道标识作为后续微信服务号接入的预留口子；
- 各渠道适配层将协议细节转换为统一 `Query`，保证复用同一条 RAG 链；
- 返回统一 `Answer`，便于上层按渠道做不同后处理与指标统计。

使用 `@dataclass(frozen=True, slots=True)`：
- frozen：创建后不可修改，避免并发任务共享时被意外改动；
- slots：减少属性字典开销，字段较少时更省内存。
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Query:
    """统一查询对象，由各渠道适配层构造后传入 AI 编排层。"""

    channel: Literal["wechat", "web"]
    """来源渠道：当前阶段为 `web` 网站咨询；`wechat` 为后续微信服务号接入预留。"""

    user_id: str
    """渠道内用户标识：网站侧为匿名 session_id；`wechat` 预留给 OpenID。"""

    text: str
    """用户提问的原始文本。"""

    session_id: str
    """会话 ID；Redis 中会话 key 统一使用 `channel:user_id` 实现渠道隔离。"""


@dataclass(frozen=True, slots=True)
class Answer:
    """统一回答对象，`source` 用于指标统计与验收数据来源。"""

    text: str
    """生成后的回答文本（尚未按具体渠道的长度或格式要求做后处理）。"""

    source: Literal["rag", "fallback", "handoff"]
    """回答来源：
    - `rag`：知识库检索后由模型生成
    - `fallback`：未命中知识库时的兜底话术
    - `handoff`：触发转人工条件，交人工处理
    """

    hit_docs: list[str]
    """命中的知识文档 / 片段标识列表，用于答案溯源与未命中统计。"""

    elapsed_ms: int
    """本次回答总耗时（毫秒），用于耗时指标与日志。"""
