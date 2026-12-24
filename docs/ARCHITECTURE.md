# 系统架构设计文档

| 项目 | 内容 |
|---|---|
| 产品名 | wuyou-answer-agent（无忧智能客服 Agent） |
| 文档版本 | v0.1（设计态，待评审） |
| 日期 | 2026-12-23 |
| 状态 | 架构基线，供 Claude Code 辅助开发使用 |
| 关联文档 | [产品需求文档](PRD.md)、[CLAUDE.md](../CLAUDE.md) |

> 本文档描述**怎么做**。当前仓库仅有 `uv init` 骨架，文中模块与接口均为设计目标；实现时以 `pyproject.toml` 已声明依赖为准，不擅自引入新栈。
>
> **阶段说明（2026-12-23 更新）**：当前实施阶段**仅做网站在线咨询**（`POST /chat`、RAG、会话历史等）。
> 微信服务号相关设计（`wechat/` 实现、`/wechat` 回调、`WX_*` 配置、平台硬规则）为**后续阶段**；
> 当前仅保留 `wechat/` 占位包、`schemas.Query.channel` 的 `"wechat"` 预留值与 `api/app.py` 挂载点注释。

---

## 1. 设计目标与约束

**目标**：一套本地部署的 AI 大脑，同时服务微信服务号与网站两个渠道；知识库只维护一份；数据不出自建环境。

**关键约束**（决定架构形状的几条）：

1. 微信回调要求 **公网 HTTPS + 80/443 端口**、**5 秒内响应**，而本地模型推理常超 5 秒 → 必须"立即应答 + 异步补发"。
2. 微信客服消息有 **48 小时 / 5 条**、**单条 2048 字节**限制 → 回答需收敛、可切分、需额度感知。
3. 微信会**重试推送** → 必须幂等去重。
4. 调用微信 API 的**出口 IP 需白名单** → 网络拓扑必须考虑稳定出口。
5. 依赖已锁定：Python 3.12 + uv + LangChain 1.x / LangGraph 1.x + FastAPI + Qdrant / Redis / PostgreSQL。

## 2. 总体架构

```mermaid
flowchart TB
    subgraph Channels[渠道层]
        WX[微信服务号对话框]
        WEB[网站聊天窗口]
    end
    subgraph Edge[公网入口层]
        EDGE[域名 + HTTPS 证书<br/>Nginx 反代 / cloudflared 隧道<br/>仅 80 或 443]
    end
    subgraph Gateway[应用服务层 · FastAPI]
        WXAPI[GET/POST /wechat<br/>验签 · 去重 · 秒回]
        CHAT[POST /chat<br/>网站回答接口]
        KF[客服消息发送器<br/>token 缓存 · 切分 · AI 标识]
        ADMIN[最小管理入口<br/>知识库 · 日志 · 指标]
    end
    subgraph Agent[AI 编排层]
        LG[LangGraph 状态图<br/>意图分流 · 转人工判定]
        LC[LangChain 1.x LCEL<br/>Prompt · 历史裁剪]
        RAG[RAG 检索链<br/>切片 · 向量化 · 召回]
    end
    subgraph Model[模型层]
        OLLAMA[Ollama / OpenAI 兼容网关<br/>DeepSeek 系列模型]
    end
    subgraph Data[数据层]
        QD[(Qdrant<br/>向量库)]
        RD[(Redis<br/>会话 · 去重 · token)]
        PG[(PostgreSQL<br/>会话日志 · 文档元数据)]
    end
    WXAPI_OUT[微信 API<br/>token · custom/send]

    WX --> EDGE --> WXAPI
    WEB --> EDGE --> CHAT
    WXAPI -. 立即 success .-> WX
    WXAPI --> LG
    CHAT --> LG
    LG --> LC --> RAG
    RAG --> QD
    LC --> OLLAMA
    LG --> RD
    WXAPI --> KF --> WXAPI_OUT --> WX
    LG --> PG
    ADMIN --> RAG
    ADMIN --> PG
```

分层职责：

| 层 | 职责 | 关键不变式 |
|---|---|---|
| 渠道层 | 微信服务号、网站咨询入口 | 只负责发起与展示，不含业务逻辑 |
| 公网入口层 | HTTPS 终止、反向代理到应用端口 | 只暴露必要路径；`/wechat` 与 `/chat` 分开 |
| 应用服务层 | 微信协议适配、网站接口、消息治理 | **微信协议细节不进入 AI 层** |
| AI 编排层 | 意图分流、Prompt、RAG、多轮上下文 | 与渠道无关，两个渠道复用同一条链 |
| 模型层 | 本地/网关上的 DeepSeek 推理 | OpenAI 兼容接口优先 |
| 数据层 | 向量、缓存、持久化 | 会话与去重统一放 Redis，支持多实例 |

## 3. 模块划分

采用 `src/` 布局，包名 `wuyou_answer_agent`，与 [CLAUDE.md](../CLAUDE.md) 的约定一致。

| 模块 | 建议文件 | 职责 | 主要依赖 |
|---|---|---|---|
| `config` | `config.py` | `pydantic-settings` 配置模型，统一读取 `.env` | pydantic-settings |
| `api` | `main.py`、`api/chat.py`、`api/admin.py` | FastAPI app 装配、网站回答接口、管理入口、健康检查 | fastapi、uvicorn |
| `wechat` | `wechat/verify.py`、`wechat/handler.py`、`wechat/client.py` | SHA1 验签、XML 解析与秒回、`MsgId` 去重、`access_token` 缓存、客服消息补发、文本切分 | httpx、tenacity、redis |
| `rag` | `rag/loader.py`、`rag/splitter.py`、`rag/store.py`、`rag/chain.py` | 文档解析、切片、向量化入库、检索链 | pypdf、python-docx、openpyxl、beautifulsoup4、langchain-text-splitters、qdrant-client |
| `agent` | `agent/graph.py`、`agent/prompt.py`、`agent/session.py` | LangGraph 状态图、角色 Prompt、意图分流、转人工判定、会话上下文 | langgraph、langchain-core、tiktoken |
| `db` | `db/models.py`、`db/migrations/` | SQLAlchemy 模型、Alembic 迁移、会话日志与文档元数据 | sqlalchemy、alembic、psycopg |
| `observability` | `observability/logging.py`、`observability/metrics.py` | 结构化日志、Prometheus 指标、可选 LangSmith 追踪 | structlog、prometheus-client、langsmith |

**依赖方向**：`api` / `wechat` → `agent` → `rag` → `config` / `db`；下层不得反向 import 上层。微信协议类型（XML、OpenID）不传入 AI 编排层，由 `wechat` 适配成统一的 `Query(channel, user_id, text, session_id)`。

## 4. 核心流程时序

### 4.1 微信消息链路（最关键）

```mermaid
sequenceDiagram
    autonumber
    participant U as 微信客户
    participant W as 微信服务器
    participant G as FastAPI /wechat
    participant R as Redis
    participant A as AI 编排层
    participant M as 模型网关
    participant K as 微信 API

    U->>W: 发送文本消息
    W->>G: POST XML (MsgId/FromUserName/Content)
    G->>G: 校验签名
    G->>R: SETNX dedup:MsgId (带 TTL)
    alt 已处理过(重试推送)
        R-->>G: 已存在
        G-->>W: "success"（立即，不重复回答）
    else 首次
        R-->>G: 成功
        G-->>W: "success"（立即，< 5 秒）
        G->>A: 异步任务 Query(wechat, openid, text)
        A->>R: 读取会话历史 channel:user_id
        A->>A: RAG 检索 + Prompt + 历史裁剪
        A->>M: chat/completions
        M-->>A: 生成答案
        A->>A: 长度切分(≤2048字节) + 兜底/转人工判定
        A->>R: 写回会话历史
        A->>K: custom/send (is_ai_msg=1)
        K-->>U: 客服消息展示答案
    end
```

设计要点：

- **第 8 步的 `success` 必须早于任何模型调用**，否则用户看到"该公众号暂时无法提供服务"。
- 异步任务用 `BackgroundTasks` / `asyncio.create_task`；阻塞推理通过 `asyncio.to_thread` 丢线程池，不阻塞事件循环。
- 生产环境异步任务应可持久化（Redis 队列），避免进程重启丢消息；V1 可先用内存任务 + 日志兜底。

### 4.2 网站问答链路

```mermaid
sequenceDiagram
    autonumber
    participant U as 网站访客
    participant F as 网页聊天窗
    participant G as FastAPI /chat
    participant A as AI 编排层
    participant R as Redis
    U->>F: 输入问题
    F->>G: POST {question, session_id}
    G->>A: Query(web, session_id, text)
    A->>R: 读取 web:session_id 历史
    A->>A: 同一条 RAG 链 + 同一 Prompt
    A-->>G: 答案
    G-->>F: {answer, session_id}
    A->>R: 写回历史
```

网站侧不受 5 秒 / 48 小时 / 5 条约束，可同步等待模型；V2 再改 SSE 流式。

### 4.3 知识库入库链路

```mermaid
sequenceDiagram
    autonumber
    participant O as 运营管理员
    participant A as 管理入口
    participant P as 解析/切片
    participant V as 向量化
    participant Q as Qdrant
    participant D as PostgreSQL
    O->>A: 上传 PDF/DOCX/XLSX/HTML
    A->>P: 解析为纯文本
    P->>P: 按 300-500 字切片(一片一件事)
    P->>V: 批量向量化
    V->>Q: upsert(collection, payload)
    A->>D: 记录文档元数据与版本
    Q-->>A: 入库完成
    A-->>O: 可用真实高频问题验证
```

## 5. 关键设计决策（ADR 摘要）

| 编号 | 决策 | 理由 | 权衡 / 代价 |
|---|---|---|---|
| A1 | **自建 FastAPI 网关，不使用 Dify** | 数据主权、可定制、复用企业已定的 Ollama + LangChain 技术栈 | 微信协议层（验签、XML、客服消息、去重）需自行实现与维护 |
| A2 | **秒回 `success` + 客服消息异步补发** | 微信 5 秒硬约束与模型耗时不可调和 | 需 `access_token` 缓存、额度感知、任务可靠性保障 |
| A3 | **LangChain 1.x LCEL + LangGraph 状态图** | 依赖已锁 1.x；状态图便于做意图分流与转人工 | 不能用 0.x 的 `LLMChain` / `AgentExecutor` 写法，团队需按新 API 开发 |
| A4 | **Qdrant / Redis / PostgreSQL 各司其职** | 向量检索、短期状态、持久化审计三类需求不同 | 三个依赖需运维；V1 可先只启 Redis + Qdrant，PG 延后 |
| A5 | **会话 key = `channel:user_id`** | 保证网站与微信会话隔离，多实例共享上下文 | 网站匿名 `session_id` 需要前端生成与保持 |
| A6 | **统一 `Query` 抽象隔离渠道差异** | 两个渠道复用同一条 AI 链，知识库只维护一份 | 需在 `wechat` 层做 XML/OpenID 到统一模型的转换 |
| A7 | **`pydantic-settings` 单一配置源** | 密钥不硬编码，`.env.example` 可作为契约文档 | 新增配置必须同步模板与本文档第 8 节 |
| A8 | **推理超时默认 120 秒、失败走兜底话术** | DeepSeek reasoning 类模型首次加载慢 | 用户体验依赖兜底话术质量 |
| A9 | **Embedding 统一走 OpenAI 兼容 `/embeddings` 接口（S1-03 定案）**：默认复用 `OLLAMA_BASE_URL` / `OLLAMA_API_KEY`，模型默认 `nomic-embed-text`（768 维）；独立 embedding 服务可用 `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` 覆盖，维度由 `EMBEDDING_DIM` 显式声明 | 与生成模型入口一致，网关与本地 Ollama 均提供 OpenAI 兼容接口，无需再引入一套 embedding SDK；维度显式配置便于与 Qdrant collection 对齐 | 更换 embedding 模型必须同步修改 `EMBEDDING_DIM` 并重建 Qdrant collection，否则写入/检索维度不匹配 |

## 6. 接口契约

### 6.1 对外接口

| 方法 | 路径 | 入参 | 响应 | 说明 |
|---|---|---|---|---|
| GET | `/wechat` | `signature`, `timestamp`, `nonce`, `echostr` | 原样返回 `echostr` / 403 | 微信服务器配置校验 |
| POST | `/wechat` | 微信 XML 消息体 | 文本 `success` | **必须 5 秒内返回**；实际答案异步补发 |
| POST | `/chat` | `{"question": str, "session_id": str}` | `{"answer": str, "session_id": str}` | 网站聊天窗口 |
| GET | `/healthz` | — | `{"status": "ok", ...}` | 存活探针，检查模型/Redis 可达性 |
| GET | `/metrics` | — | Prometheus 文本格式 | 指标暴露（仅内网/受限访问） |
| POST | `/admin/knowledge` | 文档上传 | `{"doc_id", "chunks"}` | 知识库入库（P1，需鉴权） |
| GET | `/admin/misses` | 查询参数 | 未命中问题列表 | 知识库回流（P1，需鉴权） |

### 6.2 对微信平台的调用

| 用途 | 接口 | 要点 |
|---|---|---|
| 获取凭证 | `GET https://api.weixin.qq.com/cgi-bin/token` | `grant_type=client_credential`；缓存 7200 秒，提前刷新 |
| 发送答案 | `POST https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token=...` | `{"touser": OPENID, "msgtype": "text", "text": {"content": ...}, "aimsgcontext": {"is_ai_msg": 1}}` |

错误码需专门处理：`40001`（token 无效 → 强制刷新重试）、`45002`（content 超长 → 切分）、`40013`（AppID 非法）、`-1`（系统繁忙 → 退避重试）。

### 6.3 内部统一数据结构（建议）

```python
@dataclass(frozen=True)
class Query:
    channel: Literal["wechat", "web"]
    user_id: str
    text: str
    session_id: str


@dataclass(frozen=True)
class Answer:
    text: str
    source: Literal["rag", "fallback", "handoff"]
    hit_docs: list[str]
    elapsed_ms: int
```

`source` 用于指标统计（自助解决率、未命中率、转人工次数），也是 PRD 验收标准的数据来源。

## 7. 数据模型

### 7.1 Redis（短期状态，必须多实例共享）

| Key | 类型 | TTL | 用途 |
|---|---|---|---|
| `dedup:{MsgId}` | string | 5 分钟 | 微信重试去重（`SETNX`） |
| `session:{channel}:{user_id}` | list / json | 30 分钟滑动 | 多轮对话上下文 |
| `wx:access_token` | string | 7000 秒 | 微信凭证缓存 |
| `wx:quota:{openid}` | hash | 48 小时 | 已下发条数与最近互动时间（额度感知，P1） |

### 7.2 Qdrant

- Collection：按业务线或知识域命名（如 `wuyou_faq`），V1 单 collection 即可。
- Payload 至少含：`doc_id`、`chunk_index`、`source`、`title`、`updated_at`，便于溯源与增量更新。
- 切片 300–500 字，按语义边界切；明显该在一起的问答（如"发货时间 + 运费规则"）合并成一片。

### 7.3 PostgreSQL（SQLAlchemy + Alembic）

| 表 | 主要字段 | 用途 |
|---|---|---|
| `knowledge_doc` | `id`, `name`, `source_type`, `version`, `chunk_count`, `created_at` | 文档元数据与版本 |
| `conversation_log` | `id`, `channel`, `user_id`, `session_id`, `question`, `answer`, `source`, `elapsed_ms`, `created_at` | 会话审计与复盘 |
| `unanswered_question` | `id`, `channel`, `question`, `count`, `last_seen_at`, `status` | 未命中问题回流 |

> 会话日志涉及客户信息，落库前按需脱敏；日志与结构化输出中不得出现明文联系方式（微信平台对聊天中的联系方式、地址会自动加密处理）。

## 8. 配置清单

现有 `.env.example` 已定义的变量：

| 组 | 变量 |
|---|---|
| 应用 | `APP_NAME`, `APP_ENV`, `APP_HOST`, `APP_PORT`, `DEBUG`, `LOG_LEVEL` |
| OpenAI 兼容 | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` |
| Ollama / 网关 | `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_API_KEY` |
| Embedding（ADR A9） | `EMBEDDING_MODEL`, `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_DIM` |
| 追踪 | `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` |
| 向量库 / 缓存 / 库 | `QDRANT_URL`, `QDRANT_API_KEY`, `REDIS_URL`, `DATABASE_URL` |

Embedding 配置说明：
- 默认复用 `OLLAMA_BASE_URL` 与 `OLLAMA_API_KEY`，请求其 OpenAI 兼容 `/v1/embeddings` 接口；
- `EMBEDDING_BASE_URL` 指向独立服务时不自动复用 `OLLAMA_API_KEY`，需单独配置 `EMBEDDING_API_KEY`；
- `EMBEDDING_DIM` 必须与 Qdrant collection 的 vector size 一致（默认 `nomic-embed-text` 为 768）。

**已补充到 `Settings` 的变量**（新增必须同步 `.env.example`）：

| 变量 | 用途 |
|---|---|
| `OLLAMA_TIMEOUT` | 推理超时，默认 120 |
| `RAG_TOP_K` | 召回条数，默认 3 |
| `ADMIN_TOKEN` | 管理接口鉴权（P1） |

> 微信相关配置（`WX_APPID`、`WX_APPSECRET`、`WX_TOKEN`、`WX_ENCODING_AESKEY`、`WX_AI_MSG_FLAG`、`REPLY_MAX_BYTES`）
> 属于后续微信接入阶段，当前已从 `config.py` 与 `.env.example` 移除。

> 当前 `.env` 实际只设了 `OLLAMA_BASE_URL` / `OLLAMA_MODEL` / `OLLAMA_API_KEY`，指向局域网 OpenAI 兼容网关；**严禁把这些真实值写入代码、日志或提交到 Git**。

## 9. 部署与网络拓扑

### 9.1 本地验证态（当前阶段）

```mermaid
flowchart LR
    WX[微信服务器] -->|HTTPS 回调| TUN[cloudflared / cpolar 隧道]
    TUN --> NG[Nginx :443]
    NG --> APP[uvicorn :8000]
    APP --> LLM[局域网模型网关 /v1]
    APP --> DATA[Redis · Qdrant · PG 本地/Docker]
    APP -.调用微信 API（出口 IP 需白名单）.-> WXAPI[(微信 API)]
```

- 微信只认 80/443，本地 8000 必须经 Nginx 反代：
  `location /wechat { proxy_pass http://127.0.0.1:8000/wechat; }`，`/chat` 同理。
- 测试脚本 `tests/ollama-test.py` 用于验证模型在线、模型名存在、真实推理三步。

### 9.2 生产态

- 迁至**固定公网云服务器**（备案域名 + Let's Encrypt 证书），把 Dify 式的知识库导出导入即可，不返工。
- 稳定出口 IP 加入公众号后台「IP 白名单」，避免动态 IP 导致 API 调用失败。
- 多实例部署时会话与去重必须走 Redis，不能放进程内存。
- 灰度策略：先让 AI 接夜间与重复问题，白天人工兜底；观察未命中率后再扩大自动应答范围。

### 9.3 已知环境坑

1. **NO_PROXY 含 `[::1]`** 导致 `httpx.Client` 初始化报 `InvalidURL` → 使用 `httpx.Client(trust_env=False)` 或在进程启动时清理该条目。
2. **模型地址是 OpenAI 兼容网关**（`.env` 中 `OLLAMA_BASE_URL` 非本机 11434，且带 API Key）→ 地址以 `/v1` 结尾或提供 API Key 时走 OpenAI 兼容接口，否则走 Ollama 原生接口。用 `langchain_openai.ChatOpenAI` 时传 `base_url` + `api_key` + `model`。
3. `tests/ollama-test.py` 文件名含连字符，pytest 不会自动收集，属手动连通性脚本。

## 10. 可观测性、安全与容量

**可观测性**：`structlog` 结构化日志统一带 `channel` / `session_id` / `elapsed_ms` / `source`；Prometheus 指标至少覆盖会话量、首响耗时、模型耗时、未命中率、转人工次数、客服消息发送失败数；`/healthz` 检查模型网关与 Redis 可达性；LangSmith 追踪按开关启用。

**安全与合规**：
- 密钥只走 `pydantic-settings` + `.env`；`.env` 已在 `.gitignore` 中；管理接口需鉴权且不对公网暴露。
- AI 生成内容带 `is_ai_msg=1` 标识；不冒充真人。
- Prompt 与状态图写死权限边界：不承诺时效与金额、不改订单状态、不评价平台规则与竞品；超出范围统一转人工。
- 日志不记录密钥、AppSecret、客户联系方式明文。

**容量与性能**：微信回调响应目标 < 1 秒；AI 有效答复中位 ≤ 30 秒；单用户 48 小时 5 条额度是硬上限；并发上升时用 Redis 队列削峰，避免阻塞回调线程；`tiktoken` 做历史按 token 预算裁剪（V1 可先粗取最近 10 轮）。

## 11. 演进路线

| 阶段 | 架构动作 |
|---|---|
| V1 可用 | FastAPI 网关 + 微信链路 + RAG + 网站接口；Redis + Qdrant；PG 可延后 |
| V1.5 稳定 | PG 会话日志与未命中回流、Prometheus 指标、管理入口、Redis 队列 |
| V2 增强 | LangGraph 意图分流与业务工具（只读查询订单/物流）、网站流式输出、多知识域分库 |
| V3 扩展 | 接入更多渠道（小程序、视频号、微信客服）时，仅新增渠道适配层，AI 编排层不变 |

> 演进的设计红线：**渠道差异只允许出现在渠道适配层**，AI 编排层与知识库始终保持渠道无关，这是"一套大脑服务多渠道"得以成立的前提。
