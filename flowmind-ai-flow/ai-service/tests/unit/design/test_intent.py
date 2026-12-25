"""
FlowMind 智能流程设计服务 - 意图判别单元测试
"""

import pytest
from pydantic import ValidationError

from app.design.intent import Intent, discriminate_intent, is_retry_command


class _FakeLLM:
    def __init__(self, result=None, exc=None):
        self._result = result
        self._exc = exc
        self.messages = None

    def with_structured_output(self, schema):
        return self

    def invoke(self, messages, config=None):
        self.messages = messages
        if self._exc:
            raise self._exc
        return self._result


def test_design():
    llm = _FakeLLM(result=Intent(kind="design"))
    assert discriminate_intent("设计请假流程", llm=llm).kind == "design"


def test_clarification():
    llm = _FakeLLM(result=Intent(kind="clarification"))
    assert discriminate_intent("你好", llm=llm).kind == "clarification"


def test_rollback():
    llm = _FakeLLM(result=Intent(kind="rollback", target="start"))
    assert discriminate_intent("回到一开始", llm=llm).target == "start"


def test_reset_is_not_a_separate_intent():
    with pytest.raises(ValidationError):
        Intent(kind="reset")


def test_failure_defaults_to_design():
    """判别失败 → 默认 design"""
    llm = _FakeLLM(exc=RuntimeError("模型挂了"))
    assert discriminate_intent("设计流程", llm=llm).kind == "design"


def test_none_defaults_to_design():
    """判别返回 None → 默认 design"""
    llm = _FakeLLM(result=None)
    assert discriminate_intent("设计流程", llm=llm).kind == "design"


def test_retry_command_detection():
    assert is_retry_command("重试") is True
    assert is_retry_command(" 重试！ ") is True
    assert is_retry_command("再试一次") is True
    assert is_retry_command("重新设计流程") is False


def test_conversation_history_is_in_intent_prompt():
    """意图判别必须看到上一轮需求，避免把“重试”判成无法理解。"""
    llm = _FakeLLM(result=Intent(kind="design"))
    discriminate_intent(
        "重试",
        design_type="flow_design",
        conversation_history=[
            {"role": "user", "content": "测试和后端怎么没有配置审批人，补充上对应的"},
            {"role": "assistant", "content": "流程「研发需求变更评审流程」：修改 2 个节点"},
        ],
        llm=llm,
    )
    prompt = llm.messages[0]["content"]
    assert "测试和后端怎么没有配置审批人" in prompt
    assert "流程「研发需求变更评审流程」" in prompt
    assert "重试" in prompt
