"""AI 编排层：LangGraph 状态图、Prompt 与会话上下文。

设计红线：本层与渠道无关，当前阶段服务网站渠道（web），
后续接入微信服务号时复用同一条 RAG 链与 Prompt；
渠道差异只允许出现在渠道适配层（api / 后续的 wechat）。
依赖方向：agent → rag → config / db，不得反向导入 api 或渠道适配层。
"""
