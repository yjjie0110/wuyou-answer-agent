"""知识库文本切片（FR-23，M2 实现）：按 300–500 字语义边界切分，一片讲清一件事。

设计要点（架构 7.2 节）：
- 每片 300–500 字，优先在语义边界（段落、句子）切分；
- 明显属于同一问答对的内容（如「发货时间 + 运费规则」）应合并在一片；
- 使用 `langchain_text_splitters` 的文本分割器，并保留少量重叠（overlap）避免语义截断。
"""


def split_document(text: str, chunk_size: int = 500, chunk_overlap: int = 50) -> list[str]:
    """将纯文本切分为知识片段。

    参数：
    - text：解析后的完整文档文本；
    - chunk_size：每片目标字符数，建议 300–500；
    - chunk_overlap：相邻片段重叠字符数，默认 50，用于保持上下文连续。

    返回：
    - 非空的文本片段列表；空白片段应过滤掉。
    """
    _ = (text, chunk_size, chunk_overlap)
    raise NotImplementedError("M2: 实现文本切片")
