"""角色与边界 Prompt（FR-21，M2 实现）。

Prompt 硬性要求：
- 风格：简洁、口语化、单段；不使用 Markdown、表格、列表符号（纯文本展示）；
- 事实：只根据检索到的知识回答，不编造价格、质保、发货时效；
- 边界：不承诺时效与金额、不修改订单状态、不评价平台规则与竞品；
- 未命中：统一返回「这个我记下了，人工会跟进」类兜底话术，不自由发挥；
- 转人工：出现「投诉 / 退款 / 人工」、连续两轮未答上、情绪激烈、重复提问时交人工。

提示词使用 LangChain 1.x 的 `ChatPromptTemplate`（不要用 0.x 的旧链式 API）。
"""

from langchain_core.prompts import ChatPromptTemplate

# 系统提示词骨架；M2 实现时补充完整的角色设定、知识上下文占位与边界规则
SYSTEM_PROMPT = """你是一名企业在线客服助手，请遵守以下规则："""
# TODO(M2): 补全系统提示词与转人工 / 兜底话术常量


def build_prompt() -> ChatPromptTemplate:
    """构造渠道无关的对话提示词模板。

    模板应包含：
    - system：角色设定、回答风格与权限边界、检索到的知识片段；
    - placeholder：历史对话消息（由 session 模块裁剪后传入）；
    - human：用户当前问题。
    """
    raise NotImplementedError("M2: 实现 Prompt 模板")
