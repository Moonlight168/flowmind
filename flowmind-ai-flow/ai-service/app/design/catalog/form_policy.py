"""VForm3 表单属性能力策略：哪些属性由 AI 填、哪些必须用户手动设置。

策略口径（与产品约定一致）：
- 常见属性全部支持 AI 填写，仅「自定义 CSS 样式」customClass 不支持；
- 高级属性、事件属性不支持且不应该由 AI 生成，用户在设计器手动设置；
- 组件私有属性按语义区分：布局/业务行为（colspan、rowspan、direction、showFileList）
  支持 AI 填写；样式或脚本类（height、customRule、customRuleHint）手动设置；
  派生值（md/sm/xs、active）由转换器自动补全，不由 AI 填；
- 表单设置：基本属性 + 全局函数支持；自定义 CSS 样式、全局 CSS/字体颜色与表单事件不支持。
"""

from typing import Any

from app.design.catalog.vform3_widgets import (
    COMPONENT_EXTRA_KEYS,
    FORM_CONFIG_DEFAULTS,
    PANELS,
    WIDGETS,
)

GENERATE = "generate"
MANUAL = "manual"
DERIVED = "derived"
UNKNOWN = "unknown"

#: AI 旧习惯用 buttonType 表示按钮类型，映射到 VForm3 的 type
AI_ALIASES: dict[str, str] = {"buttonType": "type"}

_EXTRA_POLICIES: dict[str, str] = {
    "colspan": GENERATE,
    "rowspan": GENERATE,
    "direction": GENERATE,
    "showFileList": GENERATE,
    "md": DERIVED,
    "sm": DERIVED,
    "xs": DERIVED,
    "active": DERIVED,
    "height": MANUAL,
    "customRule": MANUAL,
    "customRuleHint": MANUAL,
}

_COMPONENT_MANUAL_HINTS: dict[str, str] = {
    "customClass": "常见属性 › 自定义 CSS 样式",
    "height": "高级属性（滑块高度，样式）",
    "customRule": "自定义校验脚本（需手动编写）",
    "customRuleHint": "自定义校验提示（需手动填写）",
}

#: 表单设置中允许 AI 填写的字段（基本属性 + 全局函数）
FORM_CONFIG_FILLS: tuple[str, ...] = (
    "modelName",
    "refName",
    "rulesName",
    "labelWidth",
    "labelPosition",
    "size",
    "labelAlign",
    "functions",
)

#: 表单设置中必须由用户在设计器手动设置的字段
FORM_CONFIG_MANUAL: dict[str, str] = {
    "cssCode": "表单设置 › 全局 CSS",
    "customClass": "表单设置 › 自定义 CSS 样式",
    "onFormCreated": "表单事件设置",
    "onFormMounted": "表单事件设置",
    "onFormDataChange": "表单事件设置",
}

#: 表单设置中由系统维护的字段
FORM_CONFIG_DERIVED: tuple[str, ...] = ("layoutType", "jsonVersion")


def normalize_key(widget_type: str, key: str) -> str:
    """把 AI 别名归一为 VForm3 的真实 options 键。"""
    alias = AI_ALIASES.get(key)
    spec = WIDGETS.get(widget_type)
    if alias and spec and alias in spec["options"]:
        return alias
    return key


def policy_of(widget_type: str, key: str) -> str:
    """返回某个组件属性键的策略：generate / manual / derived / unknown。"""
    spec = WIDGETS.get(widget_type)
    if spec is None:
        return UNKNOWN
    normalized = normalize_key(widget_type, key)
    if normalized not in spec["options"]:
        return UNKNOWN
    if normalized in PANELS["common"]:
        return MANUAL if normalized in _COMPONENT_MANUAL_HINTS else GENERATE
    if normalized in PANELS["advanced"] or normalized in PANELS["event"]:
        return MANUAL
    return _EXTRA_POLICIES.get(normalized, MANUAL)


def manual_location(widget_type: str, key: str) -> str:
    """告诉用户该属性在设计器里的手动设置位置。"""
    normalized = normalize_key(widget_type, key)
    if normalized in _COMPONENT_MANUAL_HINTS:
        return _COMPONENT_MANUAL_HINTS[normalized]
    if normalized in PANELS["advanced"]:
        return f"高级属性 › {normalized}"
    if normalized in PANELS["event"]:
        return f"事件属性 › {normalized}"
    return "组件设置 › 手动配置"


def generate_keys(widget_type: str) -> tuple[str, ...]:
    """某组件允许 AI 填写的 options 键（保持 schema 顺序）。"""
    spec = WIDGETS.get(widget_type)
    if spec is None:
        return ()
    return tuple(
        key for key in spec["options"] if policy_of(widget_type, key) == GENERATE
    )


def form_config_policy(key: str) -> str:
    """表单设置字段的策略。"""
    if key in FORM_CONFIG_DEFAULTS:
        if key in FORM_CONFIG_FILLS:
            return GENERATE
        if key in FORM_CONFIG_MANUAL:
            return MANUAL
        if key in FORM_CONFIG_DERIVED:
            return DERIVED
    return UNKNOWN


def form_config_manual_location(key: str) -> str:
    return FORM_CONFIG_MANUAL.get(key, "表单设置 › 手动配置")


def _validate_prompt_keys() -> None:
    """导入期自检：私有属性策略字典必须完整覆盖组件私有键。"""
    missing = set(COMPONENT_EXTRA_KEYS) - set(_EXTRA_POLICIES)
    if missing:
        raise RuntimeError(f"组件私有属性缺少策略: {sorted(missing)}")


_validate_prompt_keys()


def summary() -> dict[str, Any]:
    """给文档/测试使用的策略统计。"""
    stats = {GENERATE: 0, MANUAL: 0, DERIVED: 0}
    for widget_type, spec in WIDGETS.items():
        for key in spec["options"]:
            stats[policy_of(widget_type, key)] = (
                stats.get(policy_of(widget_type, key), 0) + 1
            )
    return {
        "widget_types": len(WIDGETS),
        "option_keys": len(
            {key for spec in WIDGETS.values() for key in spec["options"]}
        ),
        "policies": stats,
        "form_config_generate": len(FORM_CONFIG_FILLS),
        "form_config_manual": len(FORM_CONFIG_MANUAL),
    }
