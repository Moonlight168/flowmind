"""页面交互助手：把"点哪个按钮、等哪句文案"收敛到一处。

用例只表达业务动作（打开表单设计器 → 提需求 → 等结果 → 应用），
定位细节留在这里，页面改版时只需修这一个文件。
"""

from __future__ import annotations

import re

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page, expect

# 内部术语泄露检测：这些词出现在用户可见文案里就算缺陷（对应 D1/D2/D3）
INTERNAL_TERMS = (
    "form_key",
    "search_forms",
    "候选角色",
    "候选用户",
    "INITIATOR",
    "Unknown property",
    "生成结果未通过校验",
    "validate",
)

AI_REPLY_TIMEOUT = 120_000

# Element Plus 会给两字中文按钮自动插空格（「新增」渲染成「新 增」）
BUTTON_NEW = re.compile("新\\s*增")
BUTTON_OK = re.compile("确\\s*定")
BUTTON_SAVE = re.compile("保\\s*存")


def find_internal_terms(text: str) -> list[str]:
    """返回文本中命中的内部术语，空列表表示干净。"""
    return [term for term in INTERNAL_TERMS if term in text]


def open_form_designer(page: Page) -> None:
    """表单配置 → 新增 → 打开 VForm 设计器。"""
    page.goto("/process/form")
    page.get_by_role("button", name=BUTTON_NEW).first.click()
    expect(page.get_by_text("表单设计器")).to_be_visible(timeout=20_000)


def open_model_dialog(page: Page) -> None:
    """流程模型 → 新增 → 添加模型对话框。"""
    page.goto("/process/model")
    page.get_by_role("button", name=BUTTON_NEW).first.click()
    expect(page.get_by_role("dialog", name="添加模型")).to_be_visible()


def open_ai_panel(page: Page) -> Locator:
    """点击「AI 设计」，返回需求输入框。"""
    page.get_by_role("button", name="AI 设计").first.click()
    box = page.get_by_placeholder("请描述您的需求")
    expect(box).to_be_visible()
    return box


def ask_ai(page: Page, text: str) -> None:
    """在 AI 面板里提交一句需求。"""
    box = page.get_by_placeholder("请描述您的需求")
    box.click()
    box.fill(text)
    page.get_by_role("button", name="发送消息").click()


def wait_ai_result(page: Page, timeout: int = AI_REPLY_TIMEOUT) -> str:
    """等本轮 AI 收终态：出现变更预览（成功）或错误文案（失败），返回页面全文。

    不直接断言成功，是为了让用例能分别验证"成功路径"和"失败文案质量"。
    """
    try:
        page.get_by_text("变更预览").first.wait_for(timeout=timeout)
    except PlaywrightError:
        page.wait_for_timeout(1_000)
    return page.inner_text("body")


def apply_change(page: Page) -> None:
    """应用变更：画布更新，AI 面板按设计关闭。"""
    page.get_by_role("button", name="应用变更").click()
    page.wait_for_timeout(2_000)


def chat_messages(page: Page) -> str:
    """取 AI 对话区全文，用于断言"回了什么"。"""
    return page.inner_text("body")


def has_any(text: str, keywords: tuple[str, ...]) -> bool:
    """关键词任一命中。"""
    return any(keyword in text for keyword in keywords)


def open_assistant(page: Page) -> Locator:
    """点开右下角悬浮 AI 助手，返回输入框。

    按"固定定位 + 右下角 + 小尺寸"定位悬浮球：它在 DOM 里没有文字与 id，
    用坐标/类名都容易随样式改版失效。
    """
    page.evaluate(
        """
        () => {
          const nodes = Array.from(document.querySelectorAll('div,button,a'));
          const hits = nodes.filter((node) => {
            const style = getComputedStyle(node);
            const rect = node.getBoundingClientRect();
            return (
              style.position === 'fixed' &&
              rect.width > 20 && rect.width < 90 &&
              rect.height > 20 && rect.height < 90 &&
              rect.left > innerWidth - 160 &&
              rect.top > innerHeight - 160
            );
          });
          if (hits.length) hits[hits.length - 1].click();
        }
        """
    )
    box = page.get_by_placeholder("输入消息，按 Enter 发送")
    expect(box).to_be_visible(timeout=10_000)
    return box


def node_names(page: Page) -> list[str]:
    """读画布上的节点名（BPMN SVG 文本）。"""
    texts = page.locator("svg text").all_inner_texts()
    return [text.strip() for text in texts if text.strip()]


def count_user_tasks(page: Page) -> int:
    """数画布上的用户任务节点数量（矩形 task）。"""
    return page.locator("g[data-element-id^='Activity']").count()


def normalize(text: str) -> str:
    """压缩空白，便于断言文案。"""
    return re.sub(r"\s+", " ", text).strip()
