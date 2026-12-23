"""Prometheus 指标（FR-32，M3 实现）：会话量、模型耗时、未命中率、转人工次数、发送失败数。

说明：
- 使用独立 `CollectorRegistry` 而非全局默认 registry，避免测试与多实例冲突；
- 指标将在 M3 通过 `GET /metrics` 以 Prometheus 文本格式暴露，
  该端点仅限内网 / 受保护访问，不直接暴露到公网。
"""

from prometheus_client import CollectorRegistry

# 独立指标注册表，后续定义的 Counter / Histogram 都注册到这里
REGISTRY = CollectorRegistry()
# TODO(M3): 定义 Counter / Histogram 指标，并在 /metrics 路由暴露
