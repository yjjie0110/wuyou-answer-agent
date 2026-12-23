"""RAG 层：文档解析、切片、向量入库与检索链。

职责：基于维护一份知识库，为所有渠道提供一致的检索问答能力。
依赖：pypdf / python-docx / openpyxl / beautifulsoup4 / langchain-text-splitters / qdrant-client。
"""
