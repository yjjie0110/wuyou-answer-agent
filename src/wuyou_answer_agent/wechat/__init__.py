"""微信服务号渠道适配层（占位，后续阶段实现）。

当前阶段只支持「网站在线咨询」，本包仅作为微信服务号接入的预留扩展点，
不包含任何可运行实现，也不注册 `/wechat` 路由。

预留约定：
- 渠道标识：`wuyou_answer_agent.schemas.Query.channel` 已保留 `"wechat"` 取值，
  会话 key 统一为 `f"{channel}:{user_id}"`，避免后续接入时与网站会话串台；
- 模块位置：后续在此包内实现 XML 解析、验签、`access_token` 缓存、
  `MsgId` 去重与客服消息补发，并在 `api/app.py` 的微信挂载点注册路由；
- AI 编排层与知识库保持渠道无关，微信接入只新增本适配层代码。

实现时需遵守的微信平台硬规则（详见 docs/PRD.md 第 6 节 R1–R9）：
- 回调必须 5 秒内响应 `success`，完整答案通过客服消息接口异步补发；
- 按 `MsgId` 幂等去重，避免微信重试导致重复回答；
- `access_token` 缓存 7200 秒并提前刷新；
- 48 小时 / 5 条客服消息额度、单条 2048 字节上限、`is_ai_msg=1` 合规标识；
- 验签：token + timestamp + nonce 字典序拼接后 SHA1。
"""

__all__: list[str] = []
