"""数据层：SQLAlchemy 模型、会话与 Alembic 迁移。

表结构（架构 7.3 节）：
- `knowledge_doc`：文档元数据与版本
- `conversation_log`：会话审计与复盘（落库前按需脱敏，不存联系方式明文）
- `unanswered_question`：未命中问题回流

V1 可先只启用 Redis + Qdrant，PostgreSQL 表结构与迁移在后续阶段启用。
"""
