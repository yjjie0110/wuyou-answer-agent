"""测试 Ollama / OpenAI 兼容网关上的模型是否可用。

整体思路（三步走）：
    1. 连接服务并拉取“可用模型列表”，确认服务在线、鉴权通过；
    2. 校验目标模型是否在可用列表中；
    3. 发送一次真实推理请求，确认模型能真正返回结果。

用法：
    python test/ollama-test.py

配置来源（优先级：环境变量 > 项目根目录 .env > 默认值）：
    OLLAMA_BASE_URL  服务地址，默认 http://localhost:11434
    OLLAMA_MODEL     模型名称，默认 deepseek-r1
    OLLAMA_API_KEY   API Key（OpenAI 兼容网关需要，未填则回退读取 OPENAI_API_KEY）
    OLLAMA_TIMEOUT   推理超时秒数，默认 120

接口自动适配：
    * 地址以 /v1 结尾、或提供了 API Key  -> 走 OpenAI 兼容接口(/models, /chat/completions)
    * 否则                               -> 走 Ollama 原生接口(/api/tags, /api/generate)

说明：
    脚本通过返回码区分结果——0 表示跑通，1 表示未跑通（便于 CI/自动化调用）。
"""

# import os
# import sys
# from pathlib import Path
#
# import httpx
#
# # ---------------------------------------------------------------------------
# # 加载配置
# # ---------------------------------------------------------------------------
# # 从项目根目录的 .env 读取配置（python-dotenv 由 pydantic-settings 间接引入）。
# # 若环境中未安装 dotenv 则跳过，直接使用系统环境变量。
# try:
#     from dotenv import load_dotenv
#
#     # __file__ -> test/ollama-test.py；parent -> test/；parent.parent -> 项目根目录
#     load_dotenv(Path(__file__).resolve().parent.parent / ".env")
# except ImportError:
#     pass
#
# # 服务地址：去掉末尾的 "/"，避免后续拼接路径时出现 "//"
# BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
# # 目标模型名称
# MODEL = os.getenv("OLLAMA_MODEL", "deepseek-r1")
# # API Key：优先 OLLAMA_API_KEY，其次 OPENAI_API_KEY，都没有则为空字符串
# API_KEY = os.getenv("OLLAMA_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
# # 推理超时时间（秒），reasoning 类模型首次加载可能较慢，故默认给到 120s
# TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "120"))
#
#
# # ---------------------------------------------------------------------------
# # 通用工具函数
# # ---------------------------------------------------------------------------
# def _client(timeout: float) -> httpx.Client:
#     """创建一个 httpx 客户端。
#
#     注意：本机环境变量 NO_PROXY 含有 "[::1]"，会导致 httpx 在创建 Client
#     时解析 URL 失败（报 InvalidURL）。这里用 trust_env=False 跳过对环境
#     代理 / NO_PROXY 的解析（当前环境无需代理），从而规避该问题。
#     """
#     return httpx.Client(trust_env=False, timeout=timeout)
#
#
# def _openai_mode() -> bool:
#     """判断应使用哪种接口模式。
#
#     判定为 OpenAI 兼容接口的条件（满足其一即可）：
#       * 服务地址以 "/v1" 结尾（典型的 OpenAI 兼容网关）；
#       * 提供了 API Key（原生本地 Ollama 一般无需 Key）。
#     否则视为 Ollama 原生接口。
#     """
#     return BASE_URL.endswith("/v1") or bool(API_KEY)
#
#
# def _headers() -> dict[str, str]:
#     """构造请求头：有 API Key 时带上标准的 Bearer 鉴权头，否则返回空字典。"""
#     return {"Authorization": f"Bearer {API_KEY}"} if API_KEY else {}
#
#
# def _model_available(models: list[str]) -> bool:
#     """判断目标模型是否在可用模型列表中。
#
#     兼容模型名带/不带标签的情况：
#       * OpenAI 兼容接口常用形如 "deepseek-v4.1-flash:1217"；
#       * Ollama 原生常用形如 "deepseek-r1:latest" 或不带 ":xxx"。
#     因此按“冒号前缀”做宽松匹配。
#     """
#     target = MODEL.split(":")[0]
#     return any(m == MODEL or m.split(":")[0] == target for m in models)
#
#
# # ---------------------------------------------------------------------------
# # 接口调用（同时支持两种模式）
# # ---------------------------------------------------------------------------
# def _list_models() -> list[str]:
#     """获取服务端可用模型列表。
#
#     - OpenAI 兼容：GET {BASE_URL}/models  -> data[].id
#     - Ollama 原生：GET {BASE_URL}/api/tags -> models[].name
#     网络/鉴权错误会以 httpx 异常抛出，由调用方捕获处理。
#     """
#     with _client(10) as c:  # 拉取列表用较短超时即可
#         if _openai_mode():
#             r = c.get(f"{BASE_URL}/models", headers=_headers())
#             r.raise_for_status()  # 非 2xx 时抛 HTTPStatusError
#             return [m.get("id", "") for m in r.json().get("data", [])]
#         r = c.get(f"{BASE_URL}/api/tags")
#         r.raise_for_status()
#         return [m.get("name", "") for m in r.json().get("models", [])]
#
#
# def _chat(prompt: str) -> str:
#     """向目标模型发送一次推理请求并返回文本结果。
#
#     - OpenAI 兼容：POST {BASE_URL}/chat/completions，读取 choices[0].message.content
#     - Ollama 原生：POST {BASE_URL}/api/generate，读取 response
#     """
#     with _client(TIMEOUT) as c:
#         if _openai_mode():
#             r = c.post(
#                 f"{BASE_URL}/chat/completions",
#                 headers=_headers(),
#                 json={
#                     "model": MODEL,
#                     "messages": [{"role": "user", "content": prompt}],
#                     "stream": False,  # 关闭流式，一次性拿完整结果，便于断言
#                 },
#             )
#             r.raise_for_status()
#             # 逐层安全取值，避免字段缺失时抛 KeyError
#             return (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
#         r = c.post(
#             f"{BASE_URL}/api/generate",
#             json={"model": MODEL, "prompt": prompt, "stream": False},
#         )
#         r.raise_for_status()
#         return r.json().get("response", "")
#
#
# # ---------------------------------------------------------------------------
# # 主流程
# # ---------------------------------------------------------------------------
# def main() -> int:
#     """执行完整测试流程，返回 0 表示跑通、1 表示失败。"""
#     # 打印本次测试的关键参数，方便排查问题
#     print(f"服务地址: {BASE_URL}")
#     print(f"目标模型: {MODEL}")
#     print(f"接口模式: {'OpenAI 兼容接口' if _openai_mode() else 'Ollama 原生接口'}")
#
#     # 步骤 1：连通性 + 模型列表
#     try:
#         models = _list_models()
#     except httpx.HTTPStatusError as e:
#         # 服务可达但返回错误状态码
#         status = e.response.status_code
#         if status == 401:
#             # 401 通常是缺少/错误 API Key
#             print("[错误] 认证失败(401)：服务需要 API Key，请在 .env 中设置 OLLAMA_API_KEY（或 OPENAI_API_KEY）")
#         else:
#             print(f"[错误] 获取模型列表失败 (HTTP {status}): {e.response.text[:300]}")
#         return 1
#     except httpx.ConnectError:
#         # 连接被拒绝/服务未启动
#         print(f"[错误] 无法连接服务，请确认已启动: {BASE_URL}")
#         return 1
#     except Exception as e:  # noqa: BLE001  兜底捕获其他异常，避免堆栈直接抛出
#         print(f"[错误] 访问服务失败: {type(e).__name__}: {e}")
#         return 1
#
#     print(f"[✓] 服务在线，可用模型({len(models)}): {', '.join(models) or '无'}")
#
#     # 步骤 2：校验目标模型是否存在
#     if not _model_available(models):
#         print(f"[错误] 模型 '{MODEL}' 不在可用列表中")
#         # 根据模式给出针对性的处理建议
#         hint = "请检查模型名是否正确" if _openai_mode() else f"ollama pull {MODEL}"
#         print(f"       处理建议: {hint}")
#         return 1
#     print(f"[✓] 模型 '{MODEL}' 可用")
#
#     # 步骤 3：真实推理测试
#     prompt = "请用一句话简单介绍你自己。"
#     print(f"[...] 推理测试: {prompt}")
#     try:
#         answer = _chat(prompt)
#     except httpx.HTTPStatusError as e:
#         print(f"[错误] 推理失败 (HTTP {e.response.status_code}): {e.response.text[:300]}")
#         return 1
#     except httpx.TimeoutException:
#         # reasoning 模型首次加载较慢时容易触发
#         print(f"[错误] 推理超时(>{TIMEOUT}s)，模型可能仍在加载，请重试或调大 OLLAMA_TIMEOUT")
#         return 1
#     except Exception as e:  # noqa: BLE001
#         print(f"[错误] 推理失败: {type(e).__name__}: {e}")
#         return 1
#
#     # 返回内容为空也视为失败（模型可能异常）
#     if not answer.strip():
#         print("[警告] 模型返回内容为空")
#         return 1
#
#     # 全部通过，打印模型输出
#     print("[✓] 模型跑通，输出如下：")
#     print("-" * 40)
#     print(answer.strip())
#     print("-" * 40)
#     return 0
#
#
# if __name__ == "__main__":
#     # 用 main() 的返回值作为进程退出码
#     sys.exit(main())


import os
# # 关键：必须先修复 NO_PROXY，否则 import/建 client 会崩（见下方“坑”）
# os.environ["NO_PROXY"] = ",".join(
#     x for x in os.environ.get("NO_PROXY", "").split(",") if x.strip() != "[::1]"
# )

from dotenv import load_dotenv
load_dotenv()  # 读取项目根 .env

from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model=os.getenv("OLLAMA_MODEL"),        # ollama-cloud/deepseek-v4.1-flash:1214
    base_url=os.getenv("OLLAMA_BASE_URL"),  # http://192.168.0.189:3425/v1
    api_key=os.getenv("OLLAMA_API_KEY"),
    temperature=0,
)
print(llm.invoke("请用一句话介绍你自己").content)
