# 阶段一任务拆解：网站在线咨询

| 项目 | 内容 |
|---|---|
| 产品名 | wuyou-answer-agent |
| 文档版本 | v1.0（基于 2026-12-23 16:50 仓库现状重新生成） |
| 阶段范围 | **仅「网站在线咨询」（`channel="web"`）** |
| 状态 | 可执行开发清单 |
| 关联文档 | [PRD](PRD.md)、[架构设计](ARCHITECTURE.md)、[CLAUDE.md](../CLAUDE.md)、[全量任务拆解](TASKS.md) |

> 本文件是**阶段一唯一派活依据**。`docs/TASKS.md` 中 M1「微信链路」及所有微信相关任务在阶段一**冻结**，仅作后续阶段参考；阶段二启用微信时另建 `TASKS-STAGE-2.md`。
> 覆盖标记：`FR-xx` = PRD 功能需求，`R1–R9` = 微信平台硬规则（阶段一不适用），`A1–A8` = 架构决策，`AC-xx` = 本文件第 6 节验收项。

---

## 1. 阶段范围界定

### 1.1 阶段一做什么

交付一条端到端可演示的网站咨询链路：**网页聊天窗 → `POST /chat` → AI 编排层 → RAG 知识库 → 本地/局域网模型 → 答案渲染**，并具备多轮上下文、未命中兜底、转人工判定与最小可观测能力。

对应 PRD 场景 **S2（网站在线咨询）** 与 **S3（知识库维护）**；场景 S1（微信服务号咨询）不在本阶段。

### 1.2 微信服务号「留口子」的准确含义

**已保留的口子（不得删除）**：

| 口子 | 位置 | 作用 |
|---|---|---|
| 渠道适配层占位包 | `src/wuyou_answer_agent/wechat/__init__.py` | 21 行说明文档，写清后续模块位置、会话 key 约定与 R1–R9 清单，`__all__ = []` |
| 渠道标识字面量 | `schemas.py` 的 `Query.channel: Literal["wechat", "web"]` | 后续接入无需改数据结构 |
| 路由挂载点注释 | `api/app.py` `create_app()` 末尾「预留口子」注释 | 后续一行 `include_router` 即可启用 |
| 路由清单说明 | `api/__init__.py`、`agent/__init__.py` docstring | 明确渠道无关红线 |
| 404 守卫测试 | `tests/test_app.py::test_app_registers_web_chat_and_reserves_wechat` | 断言 `/wechat` GET/POST 均为 404，防止误注册 |
| 规则清单 | `CLAUDE.md` 第 6 节、PRD 第 6 节 R1–R9 | 阶段二实现时的合规基线 |

**阶段一禁止事项（红线）**：

- 不注册 `GET/POST /wechat` 路由，不放宽或删除 `tests/test_app.py` 的 404 断言；
- 不恢复 `WX_*`、`WX_AI_MSG_FLAG`、`REPLY_MAX_BYTES` 配置，不新增 `wechat/` 下任何 `.py` 实现文件；
- 不实现验签、XML 解析、`MsgId` 去重、`access_token` 缓存、客服消息补发、2048 字节切分、额度感知；
- 不在 `agent/` 或 `rag/` 层写 `if channel == "wechat"` 之类渠道分支——**渠道差异只允许出现在渠道适配层**；
- 阶段一验收不得引入任何微信侧验收项。

**阶段二启用口子的动作清单**（仅登记，不排期）：在 `wechat/` 补 `verify.py` / `router.py` / `handler.py` / `client.py` → 恢复 `WX_*` 配置并同步 `.env.example` 与架构第 8 节 → `api/app.py` 挂载路由 → 删除 404 断言、改为验签与回调测试 → 按 PRD R1–R9 逐条验收。AI 编排层与知识库**零改动**。

---

## 2. 现状基线（已核实，2026-12-23 16:50）

**已完成，无需重做**：

- `config.py`（160 行）：`pydantic-settings` 单一配置源，含 `ollama_timeout`、`rag_top_k`、`admin_token`、`ollama_uses_openai_compat` 判定；**微信配置已全部移除**。
- `schemas.py`：`Query` / `Answer` 渠道无关数据结构，保留 `"wechat"` 字面量。
- `api/app.py`：只挂载 `health` / `chat` / `admin` 三个路由，末尾留微信挂载点注释。
- `main.py` + `__init__.py:main()`：ASGI 入口与 CLI 启动命令已打通。
- `db/redis.py`（141 行）：`get_redis_client` / `reset_redis_client` / `setnx` / `get` / `setex`，带 2 秒超时与 fail-open 降级、结构化告警日志。
- `db/models.py`（98 行）：`KnowledgeDoc` / `ConversationLog` / `UnansweredQuestion` 三张表模型；`db/session.py` 引擎懒加载；`db/migrations/README.md` 已占位。
- `wechat/__init__.py`：纯占位说明，无业务代码。
- 测试：`tests/test_app.py`、`test_config.py`、`test_db_redis.py`、`tests/ollama-test.py`（手动脚本）；`uv run pytest -q` → **9 passed**。
- `CLAUDE.md`（110 行）：已写入阶段约束、环境坑与注释/文档规范。

**待实现基线**：源码共 **14 处 `NotImplementedError`、2 处 `501`、10+ 处 `TODO`**，全部属于网站链路，集中在 `rag/`、`agent/`、`api/chat.py`、`observability/`、`api/admin.py`、`api/health.py`。

**两个骨架里没有、需要新增的文件**（最容易漏）：`agent/llm.py`（S1-02）、`web/` 静态聊天页（S1-13）、入库入口脚本（S1-07）。

---

## 3. 编号、优先级与完成门禁

| 标记 | 含义 |
|---|---|
| ⬜ / 🟡 / ✅ | 待办 / 进行中 / 完成（代码 + 单测 + 三项门禁全通过） |
| P0 | 阶段一必须交付，构成端到端可演示链路 |
| P1 | 增强项，可延至阶段一收尾后或阶段二，不阻塞 AC-01–AC-08 |
| S / M / L | 相对工作量：单文件小改 / 单模块 / 跨模块或需联调 |

**通用完成门禁**（每个任务必须满足）：

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run pytest -q
```

- 新增核心逻辑必须补单测；新增配置同步 `.env.example` 与 `docs/ARCHITECTURE.md` 第 8 节；
- 新增/修改的公开函数、类必须有中文 docstring（用途、参数约束、返回值、异常、副作用），复杂逻辑注释「为什么」——遵循 `CLAUDE.md` 末尾《注释与文档规范》；
- 不提交 `.env`，不打印密钥，不引入新依赖（确需 `uv add` 并同步 `uv.lock`）；
- **每次改动后 `tests/test_app.py` 的 `/wechat` 404 断言必须仍通过**。

**编号映射**（便于搜索源码 TODO 与对照旧文档）：

| 本文件 | 源码 TODO 标记 | 旧 TASKS.md |
|---|---|---|
| S1-01 | `TODO(M3)` logging | M3-01 |
| S1-02 | 无（新增文件） | M2-06 |
| S1-03 | 无（配置缺口） | — |
| S1-04 / S1-05 / S1-06 | `TODO(M2)` loader / splitter / store | M2-01 / 02 / 03 |
| S1-08 / S1-09 / S1-10 / S1-11 | `TODO(M2)` prompt / session / chain / graph | M2-04 / 05 / 07 / 08 |
| S1-12 | `TODO(M2)` chat | M2-09 |
| S1-15 / S1-16 / S1-17 / S1-18 | `TODO(M3)` health / metrics / admin | M3-03 / 02 / 04 / 05 |
| 冻结 | 全部 `TODO(M1)` | M1-01…M1-10、M4-01/02 |

---

## 4. 依赖关系图

```mermaid
flowchart LR
    subgraph G1[G1 基础设施]
        A1[S1-01 结构化日志]
        A2[S1-02 模型客户端 llm.py]
        A3[S1-03 Embedding 方案与配置]
    end
    subgraph G2[G2 知识库]
        B1[S1-04 文档解析]
        B2[S1-05 语义切片]
        B3[S1-06 Qdrant 入库与检索]
        B4[S1-07 入库入口]
    end
    subgraph G3[G3 AI 编排]
        C1[S1-08 Prompt 与话术]
        C2[S1-09 会话历史]
        C3[S1-10 RAG 链]
        C4[S1-11 LangGraph 与转人工]
    end
    subgraph G4[G4 网站交付]
        D1[S1-12 POST /chat]
        D2[S1-13 网页聊天窗]
        D3[S1-14 端到端测试]
    end
    subgraph G5[G5 观测管理 P1]
        E1[S1-15 健康探测]
        E2[S1-16 指标与 /metrics]
        E3[S1-17 管理接口]
        E4[S1-18 未命中回流]
    end
    F1[S1-19 验收与文档同步]
    A1 --> A2
    A1 --> C2
    A3 --> B3
    B1 --> B2 --> B3 --> B4
    A2 --> C3
    B3 --> C3
    C1 --> C3
    C2 --> C3
    C3 --> C4 --> D1
    D1 --> D2
    D1 --> D3
    B4 --> D3
    E1 --> F1
    E2 --> F1
    E3 --> E4
    D3 --> F1
```

> **关键路径**：`S1-03 → S1-06 → S1-10 → S1-11 → S1-12 → S1-14 → S1-19`；并行前置 `S1-01 → S1-02 → S1-10` 与 `S1-04 → S1-05 → S1-06`。
> S1-03 是**当前最大的未决缺口**：没有 embedding 配置，`rag/store.py` 无法确定向量化方式，会卡住 G2 全部任务。

---

## 5. 任务清单

### G1 基础设施（P0）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-01 | 结构化日志初始化并在启动时调用 | FR-31, A7 | `observability/logging.py`、`main.py` 或 `api/app.py` | — | S | `configure_logging(level)` 配置时间戳、级别、JSON 渲染，按 `LOG_LEVEL` 过滤；应用启动时调用一次且不重复配置；统一携带 `channel` / `session_id` / `elapsed_ms` / `source`；单测覆盖级别过滤与「日志中不含密钥/联系方式明文」；去掉 `NotImplementedError` |
| S1-02 | 模型客户端封装（**新增文件**） | A3, A8, CLAUDE.md §5 | 新增 `agent/llm.py` | S1-01 | M | `ollama_uses_openai_compat` 为真 → `ChatOpenAI(base_url, api_key, model)`，否则 `ChatOllama`；超时取 `OLLAMA_TIMEOUT`(120s)；`httpx` 客户端 `trust_env=False` 规避 `NO_PROXY` 含 `[::1]` 导致的 `InvalidURL`；temperature 0.2–0.4；提供一次真实推理的连通性验证（可复用 `tests/ollama-test.py` 的环境清理手法）；补 mock 单测 |
| S1-03 | **Embedding 方案定案与配置补齐**（配置缺口） | A4, A7, FR-20 | `config.py`、`.env.example`、`docs/ARCHITECTURE.md` 第 8 节 | — | M | 明确向量化走「本地 Ollama embedding（如 `nomic-embed-text`）」还是「网关 embedding 接口」；新增 `EMBEDDING_MODEL`（必要时 `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY`）并与 `Settings` 校验；维度与 Qdrant collection 的 vector size 一致；同步 `.env.example` 与架构第 8 节；`tests/test_config.py` 补默认值/覆盖读取用例；**定案结论写进架构 ADR** |

### G2 知识库入库（P0）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-04 | 多格式文档解析 | FR-23 | `rag/loader.py` | — | M | PDF(`pypdf`)/DOCX(`python-docx`)/XLSX(`openpyxl`)/HTML(`beautifulsoup4` 去脚本样式) → 纯文本；不支持的扩展名与解析失败抛明确异常并记日志，不静默返回空文本；每类格式至少一个最小样例单测 |
| S1-05 | 语义切片 | FR-23, A4 | `rag/splitter.py` | S1-04 | S | 用 `langchain-text-splitters`，默认 `chunk_size=500` / `overlap=50`，目标 300–500 字一片、一片讲清一件事；过滤空白片段；保留 `chunk_index` 顺序；单测断言片段数、非空与重叠行为 |
| S1-06 | Qdrant 向量化入库与检索 | FR-20 | `rag/store.py` (`upsert_chunks` / `search`) | S1-03, S1-05 | L | collection 默认 `wuyou_faq`，向量维度与 S1-03 一致；payload 含 `doc_id`/`chunk_index`/`source`/`title`/`updated_at`/文本；`search(query, top_k=None)` 取 `RAG_TOP_K`；连接与 Key 只从 `Settings` 读；Qdrant 不可达时返回空召回并记日志，不抛异常到接口层；用 fake/mock 客户端补单测（不依赖真实 Qdrant） |
| S1-07 | 知识库入库入口（**新增脚本**） | FR-23, S3 场景 | 新增 `scripts/ingest.py`（或等价 CLI） | S1-06 | M | 一条命令完成「指定文件/目录 → `load_document` → `split_document` → `upsert_chunks`」，打印 `doc_id` 与写入片段数；支持重复执行覆盖更新；不引入新依赖；补 CLI 层单测（mock 下层）；**这是阶段一让知识库真正可用的唯一 P0 入口**，S1-17 是它的 HTTP 版本 |

### G3 AI 编排（P0）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-08 | 角色 Prompt 与边界话术 | FR-21, FR-22 | `agent/prompt.py` | — | S | `ChatPromptTemplate`（LangChain 1.x）：system 角色/风格/权限边界/知识上下文占位 + 历史 placeholder + human 问题；风格简洁口语化单段、禁 Markdown 与表格；不编造价格/质保/时效、不承诺金额与时效；未命中统一话术「这个我记下了，人工会跟进」；`SYSTEM_PROMPT` 与 `HANDOFF_*` 常量集中定义；单测断言模板变量齐全 |
| S1-09 | Redis 多轮会话历史 | FR-05, A5 | `agent/session.py` | S1-01 | M | 键 `session:web:{user_id}`（保留 `{channel}:{user_id}` 通用形式）；复用 `db/redis.py` 的 `get`/`setex`，历史以 JSON 字符串存取；30 分钟滑动 TTL；`tiktoken` 按 token 预算裁剪（V1 可先取最近 10 轮）；**不得新增渠道判断分支**；单测覆盖首次为空、追加、裁剪、TTL 与 Redis 降级 |
| S1-10 | RAG 检索问答链 | FR-20, FR-15, A3 | `rag/chain.py` (`answer_query`) | S1-02, S1-06, S1-08, S1-09 | L | LCEL 组装「历史 + 召回片段 + Prompt → 模型」；返回 `Answer(text, source, hit_docs, elapsed_ms)`；命中知识 → `rag`，空召回 → 固定兜底话术且 `source=fallback`；模型超时/依赖不可达返回**带下一步动作**的兜底话术而非抛错；阻塞推理用 `asyncio.to_thread`，不阻塞事件循环；单测覆盖 rag / fallback / 异常三条分支 |
| S1-11 | LangGraph 状态图与转人工 | FR-14, FR-25 | `agent/graph.py` (`build_graph` / `answer`) | S1-10 | L | 用 LangGraph 1.x `StateGraph`（**禁用 `AgentExecutor`/`LLMChain`**）；状态含 `query`/`history`/`intent`/`answer`/`source`；命中「投诉/退款/人工」、连续两轮未命中、重复提问 → `source=handoff` 且停止抢答；`answer(query)` 为**渠道无关统一入口**，内部不得出现 `channel` 分支；单测覆盖三类转人工触发与正常问答 |

### G4 网站渠道交付（P0）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-12 | `POST /chat` 接线 | FR-04, G3, 架构 6.1 | `api/chat.py` | S1-11 | S | 构造 `Query(channel="web", user_id=session_id, text=question, session_id=session_id)` → `agent.graph.answer` → 读/写会话历史 → 返回 `ChatResponse`；去掉 501；入参空串/超长做校验并返回 4xx；异常统一兜底响应而非 500；契约严格为 `{"question","session_id"}` / `{"answer","session_id"}`；单测覆盖正常、空参、依赖异常 |
| S1-13 | 网页聊天窗前端（**新增**） | PRD 场景 S2, FR-04 | 新增 `web/index.html`（`api/app.py` 用 `StaticFiles` 同源挂载） | S1-12 | M | 纯 HTML/CSS/JS，不引入前端框架；生成并保持匿名 `session_id`（如 `crypto.randomUUID()` 存 sessionStorage）；消息气泡、发送中状态、错误提示；`fetch("POST /chat")` 渲染 `answer`；**同源挂载优先**，若独立端口则显式配 `CORSMiddleware` 并限定来源；人工在本地浏览器验证提问→回答→追问全链路 |
| S1-14 | 阶段一端到端集成测试 | AC-01–AC-08 | `tests/test_chat.py`、`tests/test_rag.py` | S1-12, S1-07 | M | 10 个真实高频问题 ≥7 个命中知识库；未命中不编造；转人工触发且 AI 停止抢答；同一 `session_id` 多轮上下文连续、不同 `session_id` 互不串台；`TestClient` 全链路不依赖真实模型/Qdrant（用 mock 或 fixture 知识库）；断言 `/wechat` 仍为 404 |

### G5 可观测与管理（P1，不阻塞主链路）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-15 | 健康检查依赖探测 | FR-33 | `api/health.py` | S1-02, S1-09 | S | 探测模型网关与 Redis 可达性，异常返回 503；探测带短超时不影响 `/healthz` 响应速度；保留 `{status:"ok"}` 兼容 `tests/test_app.py` |
| S1-16 | Prometheus 指标与 `/metrics` | FR-32 | `observability/metrics.py`、新增 `api/metrics.py`、`api/app.py` | S1-01 | M | 在既有 `REGISTRY` 上定义会话量 / 首响耗时 / 模型耗时 / 未命中率 / 转人工次数；`/metrics` 仅内网或受限访问，不直接对公网开放；单测断言计数与直方图更新 |
| S1-17 | 知识库上传管理接口 | FR-30 | `api/admin.py: POST /admin/knowledge` | S1-07 | M | 校验 `ADMIN_TOKEN`；**复用 S1-07 的入库函数**，不重复实现；返回 `{"doc_id","chunks"}`；记录 `KnowledgeDoc` 元数据与版本；去掉 501；未带 Token 返回 401/403 |
| S1-18 | 未命中问题回流与迁移初始化 | FR-24, FR-30 | `api/admin.py: GET /admin/misses`、`db/migrations/`、`db/models.py` | S1-17 | M | `conversation_log` 落库（脱敏）、`unanswered_question` 按次数聚合排序；去掉 501；建 `alembic.ini` 与初始迁移，`uv run alembic upgrade head` 可建表；核对模型与架构 7.3 节一致 |

### G6 阶段收尾（P0）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| S1-19 | 阶段一验收、文档与 README 同步 | 第 6 节全部 | `README.md`、`CLAUDE.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/TASKS.md` | S1-14 | M | 逐条勾选 AC-01–AC-10；README 补快速启动（依赖服务、`uv sync`、入库命令、启动、访问地址、验证步骤）；`CLAUDE.md` 更新「当前已完成」；**核对** PRD/ARCH 已加的阶段说明与实现一致（**保留微信章节作为后续基线，不删除**）；`docs/TASKS.md` 的阶段说明补一句「阶段一派活以 TASKS-STAGE-1.md 为准」；`ruff`/`mypy`/`pytest` 全绿 |

---

## 6. 阶段一验收标准

| ID | 验收项 | 交付任务 |
|---|---|---|
| AC-01 | 网页聊天窗可实际提问并渲染答案，无需注册/跳转 | S1-13, S1-12 |
| AC-02 | `POST /chat` 契约一致：`{"question","session_id"}` → `{"answer","session_id"}` | S1-12 |
| AC-03 | 10 个真实高频问题中 ≥7 个引用知识库内容正确回答 | S1-04~S1-07, S1-10, S1-14 |
| AC-04 | 知识库未覆盖的问题返回兜底话术，不出现编造的价格/承诺 | S1-08, S1-10, S1-14 |
| AC-05 | 「转人工」/连续两轮未答上/「投诉·退款」时 AI 停止抢答并交人工 | S1-11, S1-14 |
| AC-06 | 同一 `session_id` 追问上下文连续，不同 `session_id` 互不串台 | S1-09, S1-14 |
| AC-07 | 模型超时或依赖不可达时返回带下一步动作的兜底话术，接口不 500 | S1-02, S1-06, S1-10, S1-12 |
| AC-08 | `uv run ruff check .`、`uv run mypy src`、`uv run pytest -q` 全通过；日志无密钥与客户敏感信息明文 | S1-01, 通用门禁 |
| AC-09 | **微信口子完好**：`/wechat` GET/POST 均 404；无 `WX_*` 配置；`wechat/` 仅占位；`agent`/`rag` 层无渠道分支 | 全局红线 + `tests/test_app.py` |
| AC-10 | README 可照做完成「起服务 → 入库 → 提问」；文档阶段说明与代码一致 | S1-19 |

> PRD 第 8 节中与微信相关的验收项（验签启用、5 秒回调、`MsgId` 去重、2048 字节切分、客服消息额度重置）**整体顺延至阶段二**，不计入阶段一通过条件；「网站与微信口径一致」在阶段二以「同一 `answer()` 入口」验证。

---

## 7. 关键实现约定与风险

| 主题 | 约定 / 对策 |
|---|---|
| **Embedding 缺口（最高优先级）** | 当前 `config.py` 只有生成模型 `OLLAMA_MODEL`，没有 embedding 配置；`rag/store.py` docstring 也只写「可用本地嵌入或网关接口」。S1-03 必须先定案，否则 G2 无法开工，且维度不匹配会导致 Qdrant 写入失败 |
| **NO_PROXY 坑** | Windows `NO_PROXY` 含 `[::1]`，`httpx` 初始化报 `InvalidURL`；凡新建 `httpx` 客户端一律 `trust_env=False`，参考 `tests/ollama-test.py` 顶部清理手法 |
| **推理超时** | DeepSeek reasoning 首次加载慢，超时保持 120s（`OLLAMA_TIMEOUT`）；网站侧无 5 秒回调限制，可同步等待，但要用 `asyncio.to_thread` 避免阻塞事件循环，并给前端「正在思考」状态 |
| **渠道无关红线** | `Answer` / `Query` 不带渠道专属字段；`agent/graph.answer(query)` 是唯一统一入口；后续接微信只加适配层，知识库与 Prompt 零改动（A6、架构设计红线） |
| **会话隔离** | key 统一 `session:{channel}:{user_id}`；阶段一实际只会产生 `session:web:*`；`tiktoken` 裁剪避免上下文膨胀 |
| **密钥与脱敏** | 所有配置走 `Settings`，`SecretStr` 不打印；`NO_PROXY`、密钥、联系方式不得进结构化日志；`.env` 已在 `.gitignore` |
| **版本坑** | LangChain / LangGraph 均为 1.x，禁用 `LLMChain` / `AgentExecutor` / `langchain.chains` 等 0.x API |
| **前端跨域** | 优先 `StaticFiles` 同源挂载；独立端口才加 `CORSMiddleware` 并限定来源，避免 `*`（`ADMIN_TOKEN` 管理接口同进程） |
| **测试策略** | 集成测试不依赖真实模型 / Qdrant / Redis，用 mock 或 fixture 知识库，保证 CI 可重复；`pytest-asyncio` 需显式配置（见 TD-01） |
| **知识库时效** | 价格、活动变动 24 小时内用 S1-07 重新入库；每周看一次 S1-18 的未命中 TOP 补文档 |

---

## 8. 技术债与零散项

| ID | 事项 | 说明 |
|---|---|---|
| TD-01 | pytest-asyncio 警告 | `uv run pytest` 提示 `asyncio_default_fixture_loop_scope` 未设置；在 `pyproject.toml` 加 `[tool.pytest.ini_options] asyncio_default_fixture_loop_scope = "function"`；S1-09/S1-10 引入异步单测前建议先处理 |
| TD-02 | 测试脚本旧路径 | `tests/ollama-test.py` docstring 仍写 `python test/ollama-test.py`，应改为 `tests/` |
| TD-03 | 缓存目录忽略 | `.gitignore` 未显式列 `.pytest_cache/`、`.mypy_cache/`、`.ruff_cache/`，建议补齐 |
| TD-04 | README 为空 | S1-19 一并补快速启动 |
| TD-05 | 架构配置清单待同步 | PRD / ARCH / TASKS.md **均已补阶段说明**（2026-12-23）；但 ARCH 第 8 节配置清单尚未含 S1-03 将新增的 `EMBEDDING_*` 变量，S1-03 必须一并更新 |
| TD-06 | `docs/TASKS.md` 指向待补 | 顶部已标注 M1 微信任务暂缓、微信实现与配置已移除；S1-19 补一句指向本文件即可，无需重写 |

---

## 9. 给 Claude Code 的派活方式

建议**一个任务一次会话**，跨模块任务（L 规模）单独派。模板（替换 `S1-02`）：

```
请先阅读 CLAUDE.md、docs/TASKS-STAGE-1.md、docs/ARCHITECTURE.md 与 docs/PRD.md，
然后完成 docs/TASKS-STAGE-1.md 中的任务 S1-02（模型客户端封装）。

要求：
- 只改动该任务「主要文件」列出的文件，不改动其他任务的实现；
- 当前阶段仅做网站在线咨询，不要注册 /wechat 路由、不要新增 WX_* 配置、
  不要在 agent/ 或 rag/ 层引入渠道判断分支；
- 遵守本文件第 3 节的通用完成门禁与 CLAUDE.md 的注释与文档规范；
- 涉及微信平台硬规则时以 PRD 第 6 节 R1–R9 为准（本阶段仅作了解，不实现）；
- 完成后给出：改动文件清单、新增测试用例、以及 ruff / mypy / pytest 的实际执行结果。
```

**推荐推进顺序**：

1. `S1-01` 日志 → `S1-03` Embedding 定案（并行开工，解除 G2 阻塞）
2. `S1-02` 模型客户端 ‖ `S1-04 → S1-05 → S1-06 → S1-07` 知识库链路
3. `S1-08 → S1-09 → S1-10 → S1-11` 编排层（S1-10 是汇合点）
4. `S1-12 → S1-13 → S1-14` 网站交付与端到端验证
5. P1 组 `S1-15 ~ S1-18`，最后 `S1-19` 收尾

每完成一个任务，回来勾选本文件对应状态；每完成一组，同步 `CLAUDE.md` 的「当前已完成」描述。

## 10. 开工前需确认

1. **真实业务知识文档清单与格式**（FAQ、报价表、售后政策分别在哪些文件里）——阻塞 S1-07 与 AC-03；
2. **Embedding 用哪个模型 / 接口**（本地 Ollama `nomic-embed-text` 还是网关 embedding 接口），以及向量维度——阻塞 S1-03 与 G2 全部；
3. Qdrant / Redis / PostgreSQL 是本地 Docker 起还是已有实例——影响 S1-06、S1-09、S1-18；
4. 网页聊天窗是嵌入现有官网还是本阶段先用独立演示页——影响 S1-13 的同源/CORS 方案；
5. 转人工在网站侧的落点（页面提示「已记录，人工会跟进」即可，还是要有真实工单）——影响 S1-11 话术与 S1-18 数据结构；
6. 是否需要流式输出（PRD FR-06 为 P2，阶段一按同步一次性返回，若需要应尽早确认接口形态）。
