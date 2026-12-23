"""SQLAlchemy 模型（对应架构文档 7.3 节）。

三张表分别承担：
1. `knowledge_doc`：记录上传文档的名称、类型、版本与切片数量，支持增量更新；
2. `conversation_log`：会话审计与复盘，含渠道、用户、提问、答案、来源、耗时；
3. `unanswered_question`：未命中问题回流，供运营补充知识库。

安全注意：会话日志涉及客户信息，落库前按需脱敏；
日志与结构化输出中不得出现明文联系方式、地址等敏感信息。
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from wuyou_answer_agent.db.base import Base


class KnowledgeDoc(Base):
    """文档元数据与版本。"""

    __tablename__ = "knowledge_doc"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    """自增主键。"""

    name: Mapped[str] = mapped_column(String(255))
    """文档名称（文件名或标题）。"""

    source_type: Mapped[str] = mapped_column(String(32))
    """来源类型：pdf / docx / xlsx / html 等。"""

    version: Mapped[str] = mapped_column(String(32), default="1")
    """文档版本号，重新上传时递增，便于增量更新与回溯。"""

    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    """切分后写入 Qdrant 的片段数量。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    """创建时间，由数据库服务器生成。"""


class ConversationLog(Base):
    """会话审计与复盘日志。"""

    __tablename__ = "conversation_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    """自增主键。"""

    channel: Mapped[str] = mapped_column(String(16), index=True)
    """渠道：当前阶段为 web；后续预留 wechat，建索引便于按渠道统计。"""

    user_id: Mapped[str] = mapped_column(String(128), index=True)
    """渠道内用户标识：网站匿名 session_id（后续微信渠道预留给 OpenID）。"""

    session_id: Mapped[str] = mapped_column(String(128), index=True)
    """会话 ID，用于串联同一会话的多轮记录。"""

    question: Mapped[str] = mapped_column(Text)
    """用户提问原文（按需脱敏后存储）。"""

    answer: Mapped[str] = mapped_column(Text)
    """AI 回答文本。"""

    source: Mapped[str] = mapped_column(String(16))
    """回答来源：rag / fallback / handoff，用于自助解决率与未命中率统计。"""

    elapsed_ms: Mapped[int] = mapped_column(Integer, default=0)
    """回答耗时（毫秒），用于性能分析。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    """记录创建时间。"""


class UnansweredQuestion(Base):
    """未命中问题回流。"""

    __tablename__ = "unanswered_question"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    """自增主键。"""

    channel: Mapped[str] = mapped_column(String(16), index=True)
    """提出该问题的渠道。"""

    question: Mapped[str] = mapped_column(Text)
    """未命中的问题文本（可做归一化聚合）。"""

    count: Mapped[int] = mapped_column(Integer, default=1)
    """累计出现次数，用于导出 TOP 未命中问题。"""

    last_seen_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    """最近一次出现时间。"""

    status: Mapped[str] = mapped_column(String(16), default="open")
    """处理状态：open（待补充）/ resolved（已补充进知识库）等。"""
