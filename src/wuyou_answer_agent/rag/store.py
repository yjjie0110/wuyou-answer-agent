"""Qdrant 向量库读写与检索（M2 实现）。

数据组织（架构 7.2 节）：
- Collection 默认 `wuyou_faq`，V1 使用单个 collection 即可；
- Payload 至少包含：`doc_id`、`chunk_index`、`source`、`title`、`updated_at`，
  以便答案溯源与文档增量更新；
- 向量化可使用本地嵌入模型或网关提供的 embedding 接口（与 `config` 中
  模型入口保持一致）。

实现注意：
- 连接地址与 API Key 来自 `Settings.qdrant_url` / `Settings.qdrant_api_key`；
- 检索条数默认取 `Settings.rag_top_k`（默认 3）。
"""

from wuyou_answer_agent.schemas import Query


async def upsert_chunks(doc_id: str, chunks: list[str], source: str, title: str) -> int:
    """向量化并写入知识片段。

    参数：
    - doc_id：文档唯一标识；
    - chunks：`rag.splitter.split_document` 生成的文本片段；
    - source：文档来源（文件名或 URL）；
    - title：文档标题，用于回答引用与检索提示。

    返回：
    - 实际写入 Qdrant 的片段数量。
    """
    _ = (doc_id, chunks, source, title)
    raise NotImplementedError("M2: 实现向量化入库")


async def search(query: Query, top_k: int | None = None) -> list[str]:
    """按查询文本召回最相关的知识片段。

    参数：
    - query：统一查询对象（这里只使用 `query.text` 做检索）；
    - top_k：召回条数，为 None 时取配置 `RAG_TOP_K`。

    返回：
    - 按相关度排序的知识片段文本列表（至少包含 payload 中的文本内容）。
    """
    _ = (query, top_k)
    raise NotImplementedError("M2: 实现向量检索")
