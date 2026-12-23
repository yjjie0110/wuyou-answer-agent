# 开发任务拆解文档

| 项目 | 内容 |
|---|---|
| 产品名 | wuyou-answer-agent |
| 文档版本 | v0.1（基于 2026-12-23 仓库现状） |
| 状态 | 可执行开发清单 |
| 关联文档 | [PRD](PRD.md)、[架构设计](ARCHITECTURE.md)、[CLAUDE.md](../CLAUDE.md) |

> 任务编号 `M1-01` 中的 `M1` 与源码里的 `TODO(M1)` 标记一一对应，可直接搜索定位。
> 覆盖关系：`FR-xx` 为 PRD 功能需求，`R1–R9` 为 PRD 平台硬规则，`A1–A8` 为架构决策。
>
> **阶段说明（2026-12-23 更新）**：当前阶段**仅实施「网站在线咨询」相关任务**（M2 全组、M3 全组及通用门禁）。
> M1 微信链路（M1-01～M1-10）整体**暂缓为后续阶段**：已生成的微信实现、测试、`/wechat` 路由与 `WX_*` 配置已移除，
> 仅保留 `wechat/` 占位包、`Query.channel="wechat"` 预留值与 `api/app.py` 挂载点注释；
> 其中 M1-02 的通用 Redis 封装 `db/redis.py` 已保留，供网站多轮会话与健康检查复用。

---

## 1. 现状基线（拆解依据）

**M0 骨架与连通性已完成**，已落地的部分无需重做：

- `config.py`：`pydantic-settings` 配置模型，含 `OLLAMA_TIMEOUT`、`RAG_TOP_K` 等（当前阶段已移除 `WX_*` 与 `REPLY_MAX_BYTES`）；`ollama_uses_openai_compat` 已实现 `/v1` 与 API Key 判定。
- `schemas.py`：渠道无关的 `Query` / `Answer`（对应架构 6.3 节），`channel` 保留 `web` / 预留 `wechat`。
- `api/app.py`：FastAPI 工厂装配，当前挂载 health / chat / admin 三个路由（微信路由仅留注释挂载点）。
- `wechat/`：占位包，仅说明后续扩展点，无实现、无 `/wechat` 路由。
- `db/redis.py`：通用 Redis 异步封装（`setnx` / `get` / `setex`，故障降级），供网站会话等复用。
- 模块目录与函数签名齐全：`agent` / `api` / `db` / `observability` / `rag`。
- `db/models.py`：SQLAlchemy 模型已定义（需核对是否与架构第 7 节一致）。
- `.env.example` 已移除微信相关配置，保留应用、模型、向量库、Redis、PostgreSQL 与业务参数模板。

**待实现基线**：源码中共 18 处 `NotImplementedError`、3 处 `501`、20+ 处 `TODO`，集中在 M1（4 个函数）、M2（12 个函数）、M3（3 个函数 + 2 个接口）。

## 2. 编号与状态定义

| 标记 | 含义 |
|---|---|
| ⬜ 待办 | 尚未开始，前置依赖已就绪即可领取 |
| 🟡 进行中 | 已开工未完成 |
| ✅ 完成 | 代码 + 单测 + `ruff`/`mypy` 均通过 |
| 规模 S/M/L | 相对工作量（S ≈ 单文件小改；M ≈ 单模块；L ≈ 跨模块或需联调） |

**通用完成门禁**（每个任务都必须满足）：`uv run ruff check .` → `uv run mypy src` → `uv run pytest -q` 全通过；新增核心逻辑补单测；新增配置同步 `.env.example` 与架构第 8 节；不得提交 `.env` 或打印密钥。

## 3. 依赖关系图

```mermaid
flowchart LR
    subgraph M1[M1 微信链路]
        T11[M1-01 XML解析] --> T16[M1-06 异步流程]
        T12[M1-02 Redis封装] --> T13[M1-03 token缓存]
        T12 --> T15[M1-05 去重]
        T14[M1-04 文本切分] --> T17[M1-07 客服消息发送]
        T13 --> T17
        T15 --> T18[M1-08 POST路由接线]
        T16 --> T18
        T17 --> T18
        T18 --> T19[M1-09 集成测试]
    end
    subgraph M2[M2 RAG与网站]
        T21[M2-01 文档解析] --> T22[M2-02 切片] --> T23[M2-03 向量库]
        T24[M2-04 Prompt] --> T27[M2-07 RAG链]
        T25[M2-05 会话历史] --> T27
        T26[M2-06 模型客户端] --> T27
        T23 --> T27
        T27 --> T28[M2-08 LangGraph] --> T29[M2-09 网站接口]
        T29 --> T210[M2-10 集成测试]
    end
    subgraph M3[M3 管理观测]
        T31[M3-01 日志] --> T32[M3-02 指标]
        T31 --> T33[M3-03 健康探测]
        T23 --> T34[M3-04 知识库上传]
        T34 --> T35[M3-05 未命中回流]
    end
    T19 --> T27
    T210 --> T31
    T35 --> T41[M4 生产化]
```

> 关键路径：**M1-02 → M1-05/03 → M1-07 → M1-08 → M1-09 → M2-06 → M2-07 → M2-08 → M2-09 → M2-10**。M1 的 Redis 与微信客户端是全局前置。

---

## 4. M1 微信链路跑通（后续阶段，当前暂缓；对应 PRD 验收 1–4 项）

> 当前阶段不做微信渠道，以下任务仅作后续接入参考；除 M1-02 `db/redis.py` 外，微信实现与测试已清理为占位。

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| M1-01 | 微信 XML 消息解析，转换为统一 `Query` | FR-02, A6 | `wechat/handler.py: parse_message` | — | S | 解析 `FromUserName`/`Content`/`MsgId`/`MsgType`；非 `text` 类型忽略；`session_id=FromUserName`；不把 XML/OpenID 传入 agent 层 |
| M1-02 | Redis 连接封装（统一客户端与 key 前缀） | FR-10, FR-11, A4 | 新增 `db/redis.py` | — | S | `REDIS_URL` 走配置；提供 `setnx` / `get` / `setex`；连接失败时日志明确、不拖垮回调 |
| M1-03 | `access_token` 缓存与强制刷新 | FR-11 | `wechat/client.py: get_access_token` | M1-02 | S | 键 `wx:access_token`，TTL 7000s；`force_refresh=True` 忽略缓存；`httpx.AsyncClient(trust_env=False)` 规避 NO_PROXY 坑 |
| M1-04 | 按 UTF-8 字节切分回答 | FR-12, R4 | `wechat/client.py: split_text` | — | S | 单条 ≤ `REPLY_MAX_BYTES`(2048)；中文按 3 字节计；优先句号/问号边界；**切分后不超过 5 条**，超出则收敛 |
| M1-05 | `MsgId` 幂等去重 | FR-10, R1 | `wechat/handler.py` | M1-02 | S | `SETNX dedup:{MsgId}` TTL 5 分钟；重复推送直接返回 `success`，不重复回答 |
| M1-06 | 客服消息补发 | FR-03, R8 | `wechat/client.py: send_custom_text` | M1-03, M1-04 | M | 带 `aimsgcontext.is_ai_msg=1`；处理 `40001` 强制刷新重试、`45002` 切分重试、`-1` 退避重试、`40013` 不重试 |
| M1-07 | 异步处理流程编排 | FR-15, A2, A8 | `wechat/handler.py: process_message` | M1-01, M1-05, M1-06 | M | 去重 → 构造 `Query` → 调 agent 层 → `split_text` → 补发；异常捕获并记结构化日志；模型超时/依赖不可达时发**带下一步动作**的兜底话术 |
| M1-08 | `POST /wechat` 接线 | FR-02, R1, R9 | `wechat/router.py` | M1-07 | S | 校验 URL 中的签名 → 读 XML → 去重 → **立即返回 `success`** → `BackgroundTasks` 或 `asyncio.create_task` 调度 `process_message`；阻塞推理用 `asyncio.to_thread` |
| M1-09 | M1 集成测试 | 验收 1–4 | `tests/test_wechat_flow.py` | M1-08 | M | 模拟微信重试同 `MsgId` 只答一次；超长内容不触发 `45002`；`40001` 触发刷新；回调 < 1 秒返回 |
| M1-10 | 额度感知（P1，可延至 M3） | FR-13, R2 | `wechat/handler.py` | M1-02 | M | 键 `wx:quota:{openid}` 记录 48h 窗口与已发条数；用户再发消息重置；额度耗尽停止下发 |

**M1 门禁**：公众号后台「服务器配置」提交后显示"启用"；服务号发文本后 5 秒内不出现"该公众号暂时无法提供服务"，随后收到带 AI 标识的答复；`uv run pytest -q` 全绿。

> ⚠️ M1-07/M1-08 的先后顺序不可颠倒：先有编排函数，再让路由调度它，否则会出现"秒回 success 但永远收不到答案"的静默失败。

---

## 5. M2 RAG + 网站渠道（当前阶段重点；对应 PRD 验收 5–9 项）

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| M2-01 | 多格式文档解析 | FR-23 | `rag/loader.py` | — | M | PDF(`pypdf`)/DOCX(`python-docx`)/XLSX(`openpyxl`)/HTML(`beautifulsoup4`) → 纯文本 + 来源元数据 |
| M2-02 | 语义切片 | FR-23, A4 | `rag/splitter.py` | M2-01 | S | 300–500 字一片、一片讲清一件事；`langchain-text-splitters`；保留 `chunk_index` |
| M2-03 | 向量化入库与检索 | FR-20 | `rag/store.py: upsert/search` | M2-02 | L | Qdrant collection；payload 含 `doc_id`/`chunk_index`/`source`/`title`/`updated_at`；`search` 返回 top_k=`RAG_TOP_K` |
| M2-04 | 角色 Prompt 与话术常量 | FR-21, FR-22 | `agent/prompt.py` | — | S | 简洁口语化单段、禁 Markdown/表格；不编造价格/质保/时效；未命中统一话术"这个我记下了，人工会跟进"；转人工预期话术 |
| M2-05 | Redis 多轮会话历史 | FR-05, A5 | `agent/session.py` | M1-02 | M | 键 `session:{channel}:{user_id}`；30 分钟滑动 TTL；`tiktoken` 按 token 预算裁剪（V1 可先取最近 10 轮） |
| M2-06 | 模型客户端封装（**新增文件**） | A3, A8, 架构 9.3 | 新增 `agent/llm.py` | — | M | `ollama_uses_openai_compat` 为真用 `ChatOpenAI(base_url, api_key, model)`，否则 `ChatOllama`；超时 `OLLAMA_TIMEOUT`(120s)；`trust_env=False`；temperature 0.2–0.4 |
| M2-07 | RAG 检索问答链 | FR-20, FR-15, A3 | `rag/chain.py: answer_query` | M2-03~06 | L | LCEL 组装检索结果 + Prompt + 历史 → 模型；返回 `Answer(text, source, hit_docs, elapsed_ms)`；`source` 正确区分 `rag`/`fallback`；异常返回兜底话术而非抛错 |
| M2-08 | LangGraph 状态图与转人工 | FR-14, FR-25 | `agent/graph.py` | M2-07 | L | `StateGraph`（1.x，禁用 `AgentExecutor`/`LLMChain`）；状态含 `query/history/intent/answer`；命中"投诉/退款/人工"、连续两轮未命中、情绪激烈时 `source=handoff` 且停止抢答；`answer()` 为渠道无关统一入口 |
| M2-09 | 网站回答接口 | FR-04, G3 | `api/chat.py` | M2-08 | S | 构造 `Query(channel="web", ...)` → `agent.graph.answer` → 返回 `ChatResponse`；去掉 501；与微信用同一条链 |
| M2-10 | M2 集成测试 | 验收 5–9 | `tests/test_rag.py`、`tests/test_chat.py` | M2-09 | M | 10 个真实高频问题 ≥7 个引用知识库；未命中不编造；转人工触发；网站与微信同问同口径；客户再发一条后额度重置 |

**M2 门禁**：PRD 第 8 节验收项 5–9 全部通过；网站与微信共用一份知识库且回答口径一致。

> M2-10 需要真实业务 FAQ 文档，属于 PRD 第 11 节待确认问题 ①，开工前应先落实。

---

## 6. M3 管理与可观测

| ID | 任务 | 覆盖 | 主要文件 | 依赖 | 规模 | 验收要点 |
|---|---|---|---|---|---|---|
| M3-01 | 结构化日志 | FR-31 | `observability/logging.py` | — | S | `structlog` 配置时间戳/级别/JSON、按 `LOG_LEVEL` 过滤；统一带 `channel`/`session_id`/`elapsed_ms`/`source`；**不记录密钥与客户敏感信息明文** |
| M3-02 | Prometheus 指标与 `/metrics` | FR-32 | `observability/metrics.py`、`api/metrics.py` | M3-01 | M | 会话量、首响耗时、模型耗时、未命中率、转人工次数、客服消息发送失败数；`/metrics` 仅内网/受限访问 |
| M3-03 | 健康检查依赖探测 | FR-33 | `api/health.py` | M1-02, M2-06 | S | 探测模型网关与 Redis 可达性，异常返回 503 |
| M3-04 | 知识库上传管理接口 | FR-30, FR-24 | `api/admin.py: /admin/knowledge` | M3-01, M2-03 | M | 校验 `ADMIN_TOKEN`；串联解析→切片→向量化→记录 `knowledge_doc` 元数据与版本；去掉 501 |
| M3-05 | 未命中问题回流 | FR-24, FR-30 | `api/admin.py: /admin/misses`、`db/models.py` | M3-04 | M | `conversation_log` 落库（脱敏）；`unanswered_question` 聚合排序；Alembic 迁移脚本；核对 `db/models.py` 与架构 7.3 节一致 |
| M3-06 | LangSmith 追踪开关（P2） | FR-34 | `config.py`、`agent/llm.py` | M2-06 | S | `LANGCHAIN_TRACING_V2` 默认关闭，按需开启 |
| M3-07 | 网站流式输出（P2，可选） | FR-06 | `api/chat.py` | M2-09 | M | SSE 流式返回，不影响现有同步契约 |

**M3 门禁**：可查看未命中问题 TOP、首响时长指标；日志中无密钥与联系方式明文；`ruff`/`mypy`/`pytest` 全绿。

---

## 7. M4 生产化

| ID | 任务 | 覆盖 | 产出 | 依赖 | 验收要点 |
|---|---|---|---|---|---|
| M4-01 | Nginx 反代 + HTTPS 配置 | R6 | `deploy/nginx.conf` | M1-09 | 仅 80/443；`/wechat`、`/chat` 反代到 8000；Let's Encrypt 证书；测试期可用 cloudflared/cpolar 隧道 |
| M4-02 | 云服务器迁移与 IP 白名单 | R7 | 部署说明 | M4-01 | 固定出口 IP 加入公众号后台白名单；知识库导出导入验证数据不丢 |
| M4-03 | Docker Compose 编排 | 非功能需求 | `docker-compose.yml` | M4-02 | app / Redis / Qdrant / PostgreSQL 一键起；密钥走环境变量 |
| M4-04 | 灰度、监控与回滚 | 风险对策 | 运维手册 | M4-03 | 先夜间与重复问题由 AI 接、白天人工兜底；未命中率阈值告警；回滚到纯人工客服的开关 |
| M4-05 | 生产全量验收 | PRD 第 8 节 | 验收记录 | M4-04 | PRD 10 条验收清单逐条通过，7×24 稳定接待 |

---

## 8. 技术债与零散项

| ID | 事项 | 说明 |
|---|---|---|
| TD-01 | pytest-asyncio 警告 | 当前 `uv run pytest` 提示 `asyncio_default_fixture_loop_scope` 未设置；在 `pyproject.toml` 加 `[tool.pytest.ini_options] asyncio_default_fixture_loop_scope = "function"` |
| TD-02 | 测试脚本 docstring 旧路径 | `tests/ollama-test.py` 顶部仍写 `python test/ollama-test.py`，应改为 `tests/` |
| TD-03 | 缓存目录忽略规则 | `.gitignore` 未显式列 `.pytest_cache/`、`.mypy_cache/`、`.ruff_cache/`，建议补上避免误提交 |
| TD-04 | `config.py` 与架构第 8 节校对 | 配置已实现，需确认 `WX_AI_MSG_FLAG` 等变量在两份文档中均有记录（已记录） |
| TD-05 | README 与 CLAUDE.md 同步 | README 仍为空；M1 完成后补快速启动与验证步骤 |

## 9. 任务 → 验收标准映射

| PRD 验收项 | 由哪些任务交付 |
|---|---|
| 1 服务器配置验签通过 | M0 已实现 `GET /wechat` + M4-01 公网入口 |
| 2 5 秒内不出现服务不可用、收到带 AI 标识答复 | M1-05/06/07/08 |
| 3 同 `MsgId` 重试只答一次 | M1-05, M1-09 |
| 4 超 2048 字节正确切分、无 `45002` | M1-04, M1-06, M1-09 |
| 5 10 个高频问题 ≥7 个引用知识库 | M2-01~03, M2-07, M2-10 |
| 6 未命中返回兜底、不编造 | M2-04, M2-07, M2-10 |
| 7 转人工触发且 AI 停止抢答 | M2-08, M2-10 |
| 8 网站与微信口径一致 | M2-09, M2-10 |
| 9 客户再发消息额度重置 | M1-10, M2-10 |
| 10 ruff/mypy/pytest 通过、日志无敏感信息 | 通用门禁 + M3-01 |

## 10. 给 Claude Code 的派活方式

每个任务建议单独一次会话，避免跨模块改动失控。可直接复制下面的模板（替换 `M1-04`）：

```
请先阅读 CLAUDE.md、docs/ARCHITECTURE.md 与 docs/PRD.md，
然后完成 docs/TASKS.md 中的任务 M1-01~M1-04（按 UTF-8 字节切分回答）。

要求：
- 只改动该任务「主要文件」列出的文件，不改动其他任务的实现；
- 遵守本文件第 2 节的通用完成门禁；
- 涉及微信平台硬规则时以 PRD 第 6 节 R1–R9 为准；
- 完成后给出：改动文件清单、新增测试用例、以及 ruff/mypy/pytest 的实际执行结果。
```

批量推进时的建议顺序：**先 M1 全组打通微信链路**（这是全局最短的可验证闭环，能尽早发现公网入口与 IP 白名单问题），再 M2 接 RAG 与网站，然后 M3 补观测，最后 M4 上生产。每完成一个里程碑，回来更新本文件对应任务状态并同步 `CLAUDE.md` 中"当前状态"描述。

## 11. 开工前需确认

1. PRD 第 11 节 6 个待确认问题，尤其**真实业务 FAQ 文档清单**（阻塞 M2-10）。
2. 转人工最终落点：公众号「客服小助手」还是自建工作台（影响 M2-08 的 handoff 实现）。
3. Redis / Qdrant / PostgreSQL 是本地 Docker 起还是已有实例（影响 M1-02、M2-03 开工）。
4. 是否有可用域名与备案（影响 M4 是否可并行准备）。
