"""LangGraph 状态图（FR-14 / FR-25，M2 实现）：意图分流、转人工判定与统一编排入口。

使用 LangGraph 1.x 的状态图（StateGraph），不要使用 0.x 的 AgentExecutor / LLMChain。

预期状态字段（M2 定义）：
- query：统一 Query 对象
- history：会话历史
- intent：意图分类结果（问答 / 转人工 / 业务查询）
- answer：最终 Answer 对象

转人工触发条件（FR-14）：
- 命中关键词：「投诉」「退款」「人工」等；
- 连续两轮未命中知识库；
- 情绪激烈或重复发送同一问题。
命中后停止 AI 抢答，给出预期话术并交人工处理。
"""

from wuyou_answer_agent.schemas import Answer, Query


def build_graph() -> object:
    """构建并编译 LangGraph 状态图。

    返回编译后的图对象；具体节点（意图分流、检索问答、转人工判定）在 M2 补充。
    """
    # TODO(M2): 定义状态（query / history / intent / answer / source）
    #   - 关键词与连续未命中 → handoff
    #   - 其余走 RAG 问答
    raise NotImplementedError("M2: 实现 LangGraph 状态图")


async def answer(query: Query) -> Answer:
    """AI 编排层统一入口：渠道无关，当前阶段由网站渠道调用。

    参数：
    - query：渠道适配层转换后的统一查询对象。

    返回：
    - Answer：回答文本、来源类型（rag / fallback / handoff）、命中文档与耗时。
    """
    _ = (query, build_graph)
    raise NotImplementedError("M2: 实现 AI 编排入口")
