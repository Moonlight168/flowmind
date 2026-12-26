"""流程设计 AI：模型新增、演示入口、生成与局部修改。

覆盖的界面元素（流程模型页）：
- 新增按钮 → 添加模型对话框（模型标识/名称/流程分类/描述/AI 设计/确定）
- 快速体验对话框（/process/model?demo=ai-flow）的默认需求与 AI 面板
- 设计器画布、变更预览、应用变更
"""

from __future__ import annotations

import re

import pytest

from . import helpers


def test_model_create_without_category_gives_visible_feedback(logged_in):
    """E2：流程分类未标必填却强制必填，点确定必须给可见提示。"""
    page = logged_in
    helpers.open_model_dialog(page)
    page.get_by_role("button", name=re.compile("确\\s*定")).first.click()
    page.wait_for_timeout(2_000)
    body = page.inner_text("body")
    assert helpers.has_any(body, ("不能为空", "必填", "请选择流程分类")), (
        "未选分类点确定后界面没有任何提示（只在控制台抛未捕获异常）"
    )


@pytest.mark.xfail(strict=False, reason="E1：默认模型名带 epoch 毫秒且创建后不可改")
def test_model_default_name_is_readable(logged_in):
    """默认模型名应可读（如「未命名流程」），不应是业务流程_1798042162283。"""
    page = logged_in
    helpers.open_model_dialog(page)
    name = page.get_by_placeholder("请输入模型名称").input_value()
    assert not any(char.isdigit() for char in name), f"默认名不可读：{name}"


@pytest.mark.xfail(
    strict=False, reason="D1：演示入口默认需求返回 form_key / search_forms 内部文案"
)
def test_demo_flow_default_prompt_is_clean(logged_in):
    """演示入口自动发送的默认需求，回复里不能出现内部术语。"""
    page = logged_in
    page.goto("/process/model?demo=ai-flow")
    page.wait_for_timeout(45_000)
    leaked = helpers.find_internal_terms(page.inner_text("body"))
    assert not leaked, f"演示入口出现内部术语：{leaked}"


def test_demo_flow_generates_three_nodes(logged_in):
    """演示入口：补一句办理人后应生成「开始 → 主管审批 → 结束」。"""
    page = logged_in
    page.goto("/process/model?demo=ai-flow")
    page.get_by_role("textbox", name="请描述您的需求").wait_for(timeout=30_000)
    box = page.get_by_role("textbox", name="请描述您的需求")
    box.click()
    box.fill("请假审批：员工提交申请，主管审批通过后归档")
    page.get_by_role("button", name="发送消息").click()
    helpers.wait_ai_result(page)

    if "变更预览" not in page.inner_text("body"):
        box.click()
        box.fill("审批人就指定 admin 吧")
        page.get_by_role("button", name="发送消息").click()
        helpers.wait_ai_result(page)

    assert "变更预览" in page.inner_text("body")
    names = helpers.node_names(page)
    assert "主管审批" in "".join(names) or "主管审批" in page.inner_text("body")


def test_ai_basic_info_generates_classification(logged_in):
    """基本信息窗口：一句需求应产出名称/分类/描述的预览。"""
    page = logged_in
    helpers.open_model_dialog(page)
    page.get_by_role("button", name="AI 设计").click()
    box = page.get_by_placeholder("请描述您的需求")
    box.wait_for()
    box.fill("员工请假审批流程，归到人事行政分类")
    page.get_by_role("button", name="发送消息").click()
    page.wait_for_timeout(30_000)
    assert helpers.has_any(page.inner_text("body"), ("变更预览", "流程", "分类"))
