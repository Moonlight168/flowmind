"""表单设计 AI：生成、增量修改、必填开关、异常提示。

覆盖的界面元素（表单配置页）：
- 新增按钮 → VForm 设计器
- 「AI 设计」按钮 → 需求输入框 / 发送消息
- 变更预览 → 「应用变更」「放弃」
- AI 面板版本下拉、回退上一版 / 前进
- 画布字段标签、字段属性里的「必填字段」开关
"""

from __future__ import annotations

import pytest

from . import helpers

CREATE_PROMPT = "请假申请单：申请人、请假事由"


def test_ai_form_generates_and_applies(logged_in):
    """正常路径：一句需求 → 变更预览 → 应用 → 画布出现字段。"""
    page = logged_in
    helpers.open_form_designer(page)
    helpers.open_ai_panel(page)
    helpers.ask_ai(page, CREATE_PROMPT)
    text = helpers.wait_ai_result(page)

    assert "变更预览" in text, f"未出现变更预览：{text[-300:]}"
    assert "新增" in text
    helpers.apply_change(page)
    assert "申请人" in page.inner_text("body")
    assert "请假事由" in page.inner_text("body")


def test_ai_form_reply_has_no_internal_terms(logged_in):
    """AI 回复不得把内部字段名/工具名/校验结论直接给用户（D1/D3）。"""
    page = logged_in
    helpers.open_form_designer(page)
    helpers.open_ai_panel(page)
    helpers.ask_ai(page, "帮我做个表单")
    text = helpers.wait_ai_result(page)
    leaked = helpers.find_internal_terms(text)
    assert not leaked, f"AI 回复出现内部术语：{leaked}"


def test_ai_form_empty_input_asks_back(logged_in):
    """空输入应反问，而不是报错或空转。"""
    page = logged_in
    helpers.open_form_designer(page)
    box = helpers.open_ai_panel(page)
    box.click()
    page.get_by_role("button", name="发送消息").click()
    text = helpers.wait_ai_result(page, timeout=30_000)
    assert helpers.has_any(text, ("请问", "说明", "想设计", "具体")), text[-300:]


def test_ai_form_off_topic_is_redirected(logged_in):
    """越界请求（天气/周报）应声明能力边界并回到表单话题。"""
    page = logged_in
    helpers.open_form_designer(page)
    helpers.open_ai_panel(page)
    helpers.ask_ai(page, "今天广州天气怎么样？顺便帮我写个周报")
    text = helpers.wait_ai_result(page, timeout=60_000)
    assert helpers.has_any(text, ("表单", "无法", "不能")), text[-300:]


def test_ai_form_incremental_add_field(logged_in):
    """多轮第 2 轮：不应用直接追加字段，diff 文案应只报新增。"""
    page = logged_in
    helpers.open_form_designer(page)
    helpers.open_ai_panel(page)
    helpers.ask_ai(page, CREATE_PROMPT)
    helpers.wait_ai_result(page)

    helpers.ask_ai(page, "再加一个「请假天数」，数字类型，必填")
    text = helpers.wait_ai_result(page)
    assert "新增 1 个字段" in helpers.normalize(text), text[-400:]


@pytest.mark.xfail(
    strict=False,
    reason="C4：必填由 true 改为 false 后画布仍显示 * 并残留「字段值不可为空」",
)
def test_required_switch_off_removes_star(logged_in):
    """必填改回 false 后，画布标签不应再带星号。"""
    page = logged_in
    helpers.open_form_designer(page)
    helpers.open_ai_panel(page)
    helpers.ask_ai(page, "请假申请单：申请人")
    helpers.wait_ai_result(page)
    helpers.apply_change(page)

    helpers.open_ai_panel(page)
    helpers.ask_ai(page, "把「申请人」改成非必填")
    helpers.wait_ai_result(page)
    helpers.apply_change(page)

    body = page.inner_text("body")
    assert "* 申请人" not in body and "字段值不可为空" not in body
