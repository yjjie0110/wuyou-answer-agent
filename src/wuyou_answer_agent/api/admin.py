"""最小管理入口（FR-30，P1，需鉴权，不对公网暴露）。

规划接口（见架构文档 6.1 节）：
- `POST /admin/knowledge`：知识库文档上传 / 入库
- `GET  /admin/misses`   ：查询未命中问题列表（知识库回流）

安全约束：
- 必须校验 `ADMIN_TOKEN`（如 Header 或 Bearer 鉴权）；
- Nginx / 防火墙层限制仅内网或运维入口可访问，不直接对公网开放。
"""

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/knowledge")
async def upload_knowledge() -> dict[str, str]:
    """知识库文档上传 / 入库。

    M3 实现流程（对应架构 4.3 节）：
    文档（PDF/DOCX/XLSX/HTML）→ 解析纯文本 → 300–500 字切片 →
    批量向量化 → Qdrant upsert → PostgreSQL 记录文档元数据与版本。
    """
    # TODO(M3): 校验 ADMIN_TOKEN、解析文档、切片、向量化入库并记录元数据
    raise HTTPException(status_code=501, detail="知识库管理接口尚未实现")


@router.get("/misses")
async def list_misses() -> dict[str, str]:
    """查询未命中问题列表（知识库回流）。

    数据来源：`unanswered_question` 表，按出现次数排序，
    运营据此把高频未命中问题补充进知识库。
    """
    # TODO(M3): 从 unanswered_question 表读取并聚合排序
    raise HTTPException(status_code=501, detail="未命中问题接口尚未实现")
