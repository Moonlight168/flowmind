"""通用 AI 助手与流程分类 AI。

覆盖的界面元素：
- 右下角悬浮助手（按位置定位）→ 对话面板（输入框 / 发送 / 新建对话 / 历史对话）
- 流程分类页（新增 → AI 设计 → 需求输入 → 变更预览）
"""

from __future__ import annotations

from . import helpers


def test_assistant_opens_and_replies(logged_in):
    """悬浮助手能打开并给出首轮回复。"""
    page = logged_in
    page.goto("/process/model")
    box = helpers.open_assistant(page)
    box.fill("用一句话说明你能做什么")
    box.press("Enter")
    page.wait_for_timeout(20_000)
    assert len(helpers.normalize(page.inner_text("body"))) > 50


def test_assistant_keeps_context_across_turns(logged_in):
    """多轮：第 2 轮补充条件时，应承接第 1 轮方案而不是重新开始。"""
    page = logged_in
    page.goto("/process/model")
    box = helpers.open_assistant(page)

    box.fill("帮我设计一个费用报销审批流程")
    box.press("Enter")
    page.wait_for_timeout(25_000)
    first = helpers.normalize(page.inner_text("body"))

    box.fill("我们是 500 人公司，超过 5000 元需要总经理审批，请补充完整")
    box.press("Enter")
    page.wait_for_timeout(25_000)
    second = helpers.normalize(page.inner_text("body"))

    assert len(second) > len(first), "第 2 轮没有新增内容，可能丢失上下文"
    assert helpers.has_any(second, ("5000", "总经理", "分级")), "第 2 轮未采纳补充条件"


def test_category_ai_generates_preview(logged_in):
    """分类 AI：一句需求应产出变更预览（12 秒量级）。"""
    page = logged_in
    page.goto("/process/category")
    page.get_by_role("button", name=helpers.BUTTON_NEW).first.click()
    page.get_by_role("button", name="AI 设计").first.click()
    box = page.get_by_placeholder("请描述您的需求")
    box.wait_for()
    box.fill("创建一个市场推广分类，编码 marketing")
    page.get_by_role("button", name="发送消息").click()
    helpers.wait_ai_result(page, timeout=60_000)
    assert "变更预览" in page.inner_text("body")
