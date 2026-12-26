"""页面级（E2E）测试装配：浏览器、登录态、失败截图。

设计原则：
- 默认打线上演示站（可被 FLOWMIND_E2E_BASE_URL 覆盖），不 mock；
- 优先用 FLOWMIND_E2E_TOKEN 注入登录态（与前端 Cookie 同名 Admin-Token），
  没有 Token 时才回退到用户名密码登录；
- 未安装 playwright 时整目录自动跳过，不影响 pytest 其它层。
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright_api = pytest.importorskip(
    "playwright.sync_api", reason="未安装 playwright，跳过页面自动化（poetry install）"
)

BASE_URL = os.getenv("FLOWMIND_E2E_BASE_URL", "https://flowmind.dpdns.org")
E2E_TOKEN = os.getenv("FLOWMIND_E2E_TOKEN", "")
E2E_USER = os.getenv("FLOWMIND_E2E_USER", "admin")
E2E_PASSWORD = os.getenv("FLOWMIND_E2E_PASSWORD", "")
HEADLESS = os.getenv("FLOWMIND_E2E_HEADLESS", "1") == "1"
# 用系统已装的 Chrome/Edge 内核时设 FLOWMIND_E2E_CHANNEL=chrome|msedge，
# 可免去 playwright install 下载 300MB 内核；留空则用 playwright 自带 chromium。
CHANNEL = os.getenv("FLOWMIND_E2E_CHANNEL", "").strip()
ARTIFACT_DIR = Path(__file__).parent / "artifacts"


@pytest.fixture(scope="session")
def browser():
    """整个测试会话复用一个浏览器实例。"""
    with playwright_api.sync_playwright() as playwright:
        launch_kwargs = {"headless": HEADLESS}
        if CHANNEL:
            launch_kwargs["channel"] = CHANNEL
        browser = playwright.chromium.launch(**launch_kwargs)
        yield browser
        browser.close()


@pytest.fixture
def context(browser):
    """每个用例独立的浏览器上下文，避免会话串味。"""
    context = browser.new_context(
        base_url=BASE_URL,
        viewport={"width": 1495, "height": 1303},
        locale="zh-CN",
    )
    if E2E_TOKEN:
        host = urlparse(BASE_URL).hostname or "flowmind.dpdns.org"
        context.add_cookies(
            [
                {
                    "name": "Admin-Token",
                    "value": E2E_TOKEN,
                    "domain": host,
                    "path": "/",
                }
            ]
        )
    yield context
    context.close()


@pytest.fixture
def page(context):
    """页面对象；仅供用例使用，失败截图由 pytest_runtest_makereport 负责。"""
    page = context.new_page()
    page.set_default_timeout(15_000)
    yield page
    page.close()


def _wait_left_login(page, timeout_ms: int = 25_000) -> bool:
    """轮询等待离开 /login（wait_for_url 的 predicate 在部分版本不生效）。"""
    waited = 0
    while waited < timeout_ms:
        if "/login" not in page.url:
            return True
        page.wait_for_timeout(300)
        waited += 300
    return False


@pytest.fixture
def logged_in(page):
    """确保进入后台：有 Token 直接进首页，否则走登录表单。

    两个坑：
    - 演示站登录成功后落地页是 /oa/workplace，不是 /index；
    - 登录按钮文案是「登 录」（中间有空格），用 primary 按钮定位更稳。
    """
    page.goto("/index", wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_timeout(1000)
    on_login = "/login" in page.url
    if on_login:
        if not E2E_PASSWORD and not E2E_TOKEN:
            pytest.skip("缺少 FLOWMIND_E2E_TOKEN 或 FLOWMIND_E2E_PASSWORD，无法登录")
        user_box = page.get_by_placeholder("账号")
        pwd_box = page.get_by_placeholder("密码")
        user_box.fill(E2E_USER)
        pwd_box.fill(E2E_PASSWORD)
        submit = page.locator("button.el-button--primary").filter(
            has_text=re.compile("登")
        )
        if submit.count():
            submit.first.click()
        else:
            pwd_box.press("Enter")
        if not _wait_left_login(page):
            # 兜底：有些主题按钮不在 form 内，回车提交一次再等
            pwd_box.press("Enter")
            if not _wait_left_login(page, 12_000):
                pytest.fail(f"登录未成功，仍停留在 {page.url}")
    return page


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """用例失败时把截图存到 tests/e2e/artifacts/。"""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    page = item.funcargs.get("page") or item.funcargs.get("logged_in")
    if page is None:
        return
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = item.nodeid.replace("::", "_").replace("/", "_")
    try:
        page.screenshot(path=str(ARTIFACT_DIR / f"{safe_name}.png"), full_page=True)
    except (playwright_api.Error, OSError):
        return
