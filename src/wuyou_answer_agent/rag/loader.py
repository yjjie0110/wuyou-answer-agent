"""知识库文档解析（FR-23，M2 实现）：支持 PDF / DOCX / XLSX / HTML。

计划使用：
- pypdf：解析 PDF
- python-docx：解析 Word 文档
- openpyxl：解析 Excel 表格
- beautifulsoup4：解析 HTML 网页并去除脚本、样式标签

设计注意：
- 解析结果统一为纯文本，后续交给 `rag/splitter.py` 切片；
- 解析失败应抛出明确异常并记录日志，不静默返回空文本。
"""

from pathlib import Path


def load_document(path: Path) -> str:
    """将文档解析为纯文本。

    参数：
    - path：文档文件路径，按扩展名选择解析器（.pdf / .docx / .xlsx / .html）。

    返回：
    - 文档的纯文本内容。

    异常：
    - 不支持的扩展名或解析失败时抛出 ValueError / 第三方库解析异常。
    """
    _ = path
    raise NotImplementedError("M2: 实现 PDF/DOCX/XLSX/HTML 文档解析")
