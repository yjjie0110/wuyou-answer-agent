"""RAG 检索问答链（FR-20，M2 实现）：检索 → Prompt → 模型生成 → 兜底判定。

流程说明：
1. 从 `agent.session` 读取该会话的多轮历史（按 channel:user_id 隔离）；
2. 调用 `rag.store.search` 召回知识片段；
3. 使用 `agent.prompt` 构造的 Prompt 拼装上下文；
4. 调用模型（OpenAI 兼容网关用 ChatOpenAI，Ollama 原生接口用 ChatOllama）；
5. 根据检索结果与模型输出判定 source：
   - 命中知识 → `rag`
   - 未命中 → 返回固定兜底话术，source=`fallback`
   - 命中转人工条件 → source=`handoff`（由 agent.graph 统一判定更合适）

注意：推理属于阻塞调用，异步环境中应通过 `asyncio.to_thread` 丢线程池，
不要阻塞 FastAPI 事件循环。
"""

from wuyou_answer_agent.schemas import Answer, Query


async def answer_query(query: Query) -> Answer:
    """执行完整 RAG 问答流程并返回统一 Answer。

    参数：
    - query：渠道适配层转换后的统一查询对象。

    返回：
    - Answer：包含回答文本、来源类型、命中文档列表与耗时（毫秒）。

    异常处理：
    - 模型超时（默认 120 秒）或依赖不可达时，应返回带下一步动作的兜底话术，
      而不是把异常直接抛给接口调用方（网站前端，FR-15）。
    """
    raise NotImplementedError("M2: 实现 RAG 检索问答链")
