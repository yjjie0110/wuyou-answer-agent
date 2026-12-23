"""网站回答接口 `POST /chat`（FR-04，M2 实现）。

架构约束：
- 当前阶段仅提供网站渠道，同步等待模型生成答案后返回；
- 会话使用匿名 `session_id`，Redis key 为 `session:web:{session_id}`；
- 后续若接入微信服务号渠道，复用同一套 RAG 链与 Prompt，保证多口径一致（G3）。
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    """网站聊天请求体，对应接口契约 `{"question": str, "session_id": str}`。"""

    question: str
    """用户提问文本。"""

    session_id: str
    """前端生成并保持的匿名会话 ID，用于区分不同访客的多轮上下文。"""


class ChatResponse(BaseModel):
    """网站聊天响应体，对应接口契约 `{"answer": str, "session_id": str}`。"""

    answer: str
    """AI 生成的答案文本（V2 可改为 SSE 流式返回）。"""

    session_id: str
    """原样返回请求中的 session_id，便于前端关联会话。"""


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """接收网站访客提问，复用统一 RAG 链生成回答。"""
    # TODO(M2): 构造 Query(channel="web", user_id=session_id, text=question, session_id=session_id)
    #           → 调用 agent.graph.answer(query)
    #           → 读取并写回 Redis 会话历史
    #           → 返回 ChatResponse(answer=..., session_id=...)
    # 当前 M0 骨架返回 501，提示接口尚未实现
    _ = request
    raise HTTPException(status_code=501, detail="网站回答接口尚未实现")
