"""
FlowMind 智能流程设计服务 - 意图判别

阶段1：区分 design / clarification / rollback。
判别失败默认 design（宁可多预取，不漏真实设计意图）。
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.infra.logger import logger
from app.infra.observability import langchain_config
from app.llm import get_model_runtime
from app.prompts.loader import render_prompt

_RETRY_COMMANDS = {
    "重试",
    "再试一次",
    "再试试",
    "重来",
    "重新来",
    "重新来一次",
    "重新执行",
    "重新设置",
    "重新试一次",
    "retry",
}
_RETRY_PUNCTUATION_RE = re.compile(r"[\s，,。.!！?？~～]+")


def is_retry_command(user_input: str) -> bool:
    """判断用户是否只是要求重试上一轮设计请求。"""
    normalized = _RETRY_PUNCTUATION_RE.sub("", user_input or "").lower()
    return normalized in _RETRY_COMMANDS or normalized.startswith("重试")


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["design", "clarification", "rollback"]
    target: str | None = None  # rollback 时：“start”(一开始) / “prev”(上一步)
    message: str | None = None  # clarification 时的追问内容
    choices: list[str] = Field(default_factory=list)


#: 设计窗口类型 → 中文标签（供意图判别上下文使用）
DESIGN_TYPE_LABELS = {
    "flow_design": "流程设计",
    "form_design": "表单设计",
    "category_design": "流程分类设计",
}


def _format_conversation_context(conversation_history: list[dict] | None) -> str:
    if not conversation_history:
        return ""
    lines = ["最近对话："]
    for item in conversation_history[-6:]:
        role = "用户" if item.get("role") == "user" else "助手"
        content = " ".join(str(item.get("content") or "").split())
        if len(content) > 200:
            content = content[:200] + "…"
        if content:
            lines.append(f"{role}：{content}")
    return "\n".join(lines)


def discriminate_intent(
    user_input: str,
    baseline_summary: str = "",
    design_type: str = "",
    llm=None,
    conversation_history: list[dict] | None = None,
) -> Intent:
    """判别用户意图；判别失败默认 design

    Args:
        user_input: 用户输入
        baseline_summary: 当前已有设计的摘要（如"3 个节点"）
        design_type: 当前设计窗口类型（flow_design/form_design/category_design），
            用于约束 choices 不跨设计类型
        llm: 可注入的 LLM（测试用），None 时从统一模型运行时取
        conversation_history: 最近对话，用于理解“重试”“刚才那个”等指代
    """
    conversation_context = _format_conversation_context(conversation_history)
    context_lines = []
    if design_type:
        label = DESIGN_TYPE_LABELS.get(design_type, design_type)
        context_lines.append(f"当前设计窗口：{label}")
    if baseline_summary:
        context_lines.append(f"当前已有设计：{baseline_summary}")
    prompt = render_prompt(
        "agents/intent.md",
        {
            "conversation_context": conversation_context,
            "design_context": "\n".join(context_lines),
            "user_input": user_input,
        },
    )

    try:

        def operation(model):
            return model.with_structured_output(Intent).invoke(
                [{"role": "system", "content": prompt}],
                config=langchain_config(),
            )

        result = (
            operation(llm)
            if llm is not None
            else get_model_runtime().execute("intent", operation, structured=True)
        )
        if result is None:
            return Intent(kind="design")
        return result
    except (
        ValidationError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        OSError,
    ) as e:
        logger.warning(f"[intent] 判别失败，默认 design: {e}")
        return Intent(kind="design")
