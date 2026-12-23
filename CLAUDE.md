# CLAUDE.md

本文件为 Claude Code 在本仓库工作时的项目指南。每次会话开始请先阅读本文件。

## 1. 项目定位

`wuyou-answer-agent` 是一个**本地部署的 AI 智能客服 Agent**。长期规划为微小企业的**微信服务号在线客服**与**网站在线咨询**提供统一应答能力。

> **当前实施阶段仅做「网站在线咨询」（`channel="web"`）**。微信服务号咨询属于后续阶段，
> 代码中只保留口子：`src/wuyou_answer_agent/wechat/` 占位包、`schemas.Query.channel` 中的
> `"wechat"` 取值、`api/app.py` 的挂载点注释；**不注册 `/wechat` 路由、不保留 `WX_*` 配置、
> 不实现微信协议逻辑**，除非用户明确提出进入微信接入阶段。

- 模型层：本地 Ollama / OpenAI 兼容网关上的 DeepSeek 系列模型
- 编排层：LangChain + LangGraph（RAG 知识库 + 多轮会话 + 工具调用）
- 服务层：FastAPI 网关，当前暴露网站聊天 API、健康检查与管理入口
- 数据层：Qdrant（向量库）、Redis（会话与缓存）、PostgreSQL + SQLAlchemy + Alembic（持久化）

当前已完成 M0 骨架与 Redis 连接封装；网站回答接口、RAG 链、Agent 编排等为 M2 待实现，
源码中以 `NotImplementedError` / `501` / `TODO` 标记。改动前先确认实际文件，不要假设某个模块已实现。

## 2. 技术栈与版本注意（重要）

- Python `>=3.12`（`.python-version` 为 `3.12`），包管理用 **uv**，构建后端 `uv_build`，采用 `src/` 布局：`src/wuyou_answer_agent/`
- 依赖已在 `pyproject.toml` 中声明，**优先使用已安装的库**，不要随意引入新依赖；确需新增时用 `uv add <pkg>` 并同步 `uv.lock`
- **LangChain 1.x / LangGraph 1.x**（`langchain>=1.7.1`、`langgraph>=1.3.5`）：不要按 0.x 老写法生成 `langchain.chains`、`LLMChain`、`AgentExecutor` 等已移除/过时的 API；使用 `langchain-core` 的 LCEL、`ChatPromptTemplate` 与 `langgraph` 状态图
- 文档解析依赖已备齐：`pypdf`、`python-docx`、`openpyxl`、`beautifulsoup4`、`langchain-text-splitters`

## 3. 常用命令

```bash
uv sync                                  # 同步依赖（含 dev 组）
uv sync --all-extras                     # 同步全部依赖
uv add <package>                         # 添加运行时依赖
uv add --dev <package>                   # 添加开发依赖
uv run pytest                            # 运行测试
uv run ruff check . && uv run ruff format --check .   # 代码检查与格式
uv run mypy src                          # 类型检查
uv run uvicorn wuyou_answer_agent.main:app --reload   # 启动服务（建立入口后）
```

## 4. 目录与代码约定

```
src/wuyou_answer_agent/   # 包源码；按职责拆分 config / api / rag / agent / db / observability 等模块
src/wuyou_answer_agent/wechat/  # 微信渠道占位包（后续阶段实现，当前不含业务代码）
tests/                     # pytest 仅识别 test_*.py 或 *_test.py
.env.example              # 可提交的环境变量模板，新增变量必须同步更新此文件
.env                      # 真实密钥，严禁提交、严禁在日志或代码中打印
```

- 使用 `pydantic-settings` 做配置管理，所有配置从环境变量 / `.env` 读取，**禁止硬编码密钥、AppID、AppSecret、数据库口令**
- 公开函数与类写类型注解；异步 I/O 用 `async/await`，阻塞调用（如本地模型推理）丢线程池避免阻塞事件循环
- 日志用 `structlog`，结构化输出；异常捕获不要裸 `except:`，必要时保留 `# noqa` 说明理由
- 注释和文档字符串使用中文，风格参考 `tests/ollama-test.py`
- 需求与架构以 `docs/PRD.md`、`docs/ARCHITECTURE.md` 为准；改动接口契约或架构决策时同步更新这两份文档

## 5. 环境与已知坑（务必遵守）

1. **NO_PROXY 坑**：当前 Windows 宿主环境变量 `NO_PROXY` 含 `[::1]`，会导致 `httpx.Client` 初始化时报 `InvalidURL`。
   - 规避方式：创建 `httpx.Client(trust_env=False, ...)`，或在进程启动时清理该条目（参考 `tests/ollama-test.py` 顶部注释）。
2. **模型地址是 OpenAI 兼容网关**：`.env` 中 `OLLAMA_BASE_URL` 当前指向局域网 OpenAI 兼容网关而非本机 `11434`，且带 `OLLAMA_API_KEY`。
   - 适配规则：地址以 `/v1` 结尾或提供了 API Key → 走 OpenAI 兼容接口；否则走 Ollama 原生接口（`/api/tags`、`/api/generate`）。用 `langchain_openai.ChatOpenAI` 时传 `base_url` + `api_key` + `model`。
3. **推理超时**：DeepSeek reasoning 类模型首次加载较慢，推理超时默认给到 120s，不要用短超时误判服务不可用。
4. `tests/ollama-test.py` 是**手动连通性脚本**（文件名含连字符，pytest 不会自动收集），用于验证模型在线、模型名存在、真实推理三步；上方保留了大段注释掉的旧实现，改动时注意区分。

## 6. 微信服务号接入的业务约束（后续阶段；当前不实现，届时不可违背）

> 当前阶段只做网站渠道，以下规则仅作为后续接入微信服务号时的实现清单，
> 不要因此在当前阶段新增微信代码、路由或配置。

这些是微信平台硬规则，写微信网关代码时必须落实：

- **5 秒被动回复限制**：`POST /wechat` 必须**立即返回 `"success"`**，绝不能等模型生成；完整答案通过客服消息接口 `POST https://api.weixin.qq.com/cgi-bin/message/custom/send` 异步补发。超时会导致用户看到"该公众号暂时无法提供服务"。
- **MsgId 去重**：微信在 5 秒内无响应会重试推送，必须按 `MsgId` 去重，避免重复回答（本地调试可用集合，生产用 Redis）。
- **access_token 缓存**：有效期 7200s，需缓存并在过期前刷新，不要每次请求都拉取。
- **48 小时 / 5 条规则**：用户发一条消息后 48 小时内最多主动回 5 条；**用户再发消息则窗口与额度重新计算**。点击菜单/关注/扫码触发的是 3 条 / 1 分钟，分开计算。
- **单条长度上限**：文本 `content` 最长 **2048 字节（UTF-8）**，中文约 600–700 字；AI 回复建议控制在 **300–500 字以内**，超长需拆分但别超 5 条额度。
- **AI 合规标识**：客服消息支持 `aimsgcontext.is_ai_msg = 1`，会在消息下方显示"内容由第三方 AI 生成"，默认开启。
- **验签规则**：`GET /wechat` 将 `token`、`timestamp`、`nonce` 字典序排序后直接拼接（无分隔符）做 SHA1，与 `signature` 比对一致后原样返回 `echostr`。
- **公网入口与 IP 白名单**：微信回调地址必须是公网 HTTPS 且仅接受 80/443 端口；调用微信 API 的出口 IP 需加入公众号后台「IP 白名单」。
- **会话隔离**：session key 使用 `f"{channel}:{user_id}"`，网站与微信会话互不串台。

## 7. 开发规范

- 每次改动后跑 `uv run ruff check .` 与 `uv run pytest`；新增核心逻辑补单元测试
- 当前阶段聚焦网站在线咨询；不要主动恢复或新增微信实现、`/wechat` 路由与 `WX_*` 配置
- 涉及 `.env.example`、接口契约或架构决策的变更，同步更新本文件
- 不要提交 `.env`、`.venv`、`.idea/`、`.codeartsdoer/` 及任何真实密钥
- 回复用户时使用简体中文，描述改动时给出具体文件路径与验证结果





## 注释与文档规范

- 新增或修改的函数、类、导出 API 必须有文档注释，格式遵循语言惯例：
  TS/JS 用 JSDoc，Python 用 docstring，Go 用 godoc，Rust 用 rustdoc。
- 文档注释至少说明：用途与行为、参数含义和约束（类型、单位、范围、是否可为空）、
  返回值、可能抛出的异常/错误、重要副作用。不要只复述函数名。
- 复杂逻辑必须注释“为什么”：算法思路、边界条件、状态机、并发/重试、
  权限校验、兼容性 workaround、关键不变量。自明的代码不逐行注释。
- 注释用中文，标识符和通用术语保留英文；与文件现有注释风格保持一致。
- 修改代码时同步更新相关注释；删除过时或错误的注释，不写与代码矛盾的内容。
- 不确定的意图不要编造；未完成处用 `TODO(原因/责任人): ...` 标明。
- 禁止无信息注释，例如 `i++ // i 加 1`。
  要解释意图，例如“金额以分为单位，避免浮点误差”。
- 任务完成前自查：本次 diff 中所有新增/修改的公开 API 和复杂逻辑，
  都已有准确的文档注释或解释性注释。
