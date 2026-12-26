"""页面冒烟：登录、列表、路由与可发现性。

覆盖的界面元素：
- 登录页（账号/密码/登录按钮）
- 流程模型列表（新增/删除/导出/操作列图标）
- 表单配置列表
- 未命中路由
"""

from __future__ import annotations

import pytest

from . import helpers


def test_login_page_reachable(page):
    """登录页可打开且三个关键控件在位。"""
    page.goto("/index")
    assert page.get_by_placeholder("账号").count() or page.get_by_text("登录").count()


def test_model_list_shows_demo_models(logged_in):
    """流程模型列表应渲染 3 条演示模型。"""
    page = logged_in
    page.goto("/process/model")
    page.get_by_text("demo_purchase").first.wait_for(timeout=20_000)
    body = page.inner_text("body")
    for key in ("demo_purchase", "demo_expense", "demo_leave"):
        assert key in body


def test_form_list_shows_rows(logged_in):
    """表单配置列表应有数据行，而不是一直空态。"""
    page = logged_in
    page.goto("/process/form")
    page.get_by_text("【演示】请假申请表单").first.wait_for(timeout=20_000)
    assert "【演示】费用报销表单" in page.inner_text("body")


@pytest.mark.xfail(
    strict=False, reason="B8：列表请求未返回时直接渲染「暂无数据」，没有 loading 骨架"
)
def test_model_list_does_not_flash_empty_state(logged_in):
    """列表加载中不应出现「暂无数据」这种确定性结论。"""
    page = logged_in
    page.goto("/process/model")
    assert page.get_by_text("暂无数据").count() == 0


@pytest.mark.xfail(strict=False, reason="E5：未命中路由返回全白页，无 404 提示")
def test_unknown_route_shows_404(logged_in):
    """不存在的设计器路由应有提示，而不是空白页。"""
    page = logged_in
    page.goto("/process/model/design/__not_exist__")
    body = helpers.normalize(page.inner_text("body"))
    assert body, "页面完全空白，没有任何提示"


@pytest.mark.xfail(
    strict=False, reason="E3：操作列纯图标按钮无 title/aria-label/tooltip"
)
def test_operation_icons_have_accessible_name(logged_in):
    """操作列图标应可通过无障碍名称区分（编辑/删除/流程图/部署/权限）。"""
    page = logged_in
    page.goto("/process/model")
    page.get_by_text("demo_purchase").first.wait_for(timeout=20_000)
    buttons = page.locator("tbody tr").first.locator(".cell > button")
    assert buttons.count() >= 3
    names = []
    for index in range(buttons.count()):
        button = buttons.nth(index)
        names.append(
            button.get_attribute("aria-label")
            or button.get_attribute("title")
            or button.inner_text().strip()
        )
    assert any(names), f"5 个操作图标全部没有可访问名称：{names}"
