"""API 层：FastAPI 路由装配与对外接口。

路由一览（对应架构文档 6.1 节）：
- `POST /chat`        → `api/chat.py`（网站回答接口，当前阶段）
- `GET /healthz`      → `api/health.py`（存活探针）
- `POST/GET /admin/*` → `api/admin.py`（管理入口，P1）
- `GET /metrics`      → 待 M3 在应用装配时加入（Prometheus 指标）
- `GET/POST /wechat`  → 后续阶段接入微信服务号时再挂载（当前不注册）
"""
