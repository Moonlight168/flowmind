"""VForm3 表单能力表的消费入口：补全 options、校验 AI 属性、生成提示词清单。

转换器、校验器、操作器与提示词构建器都只通过本模块访问组件属性能力表，
避免各自维护一份组件键清单。
"""

from copy import deepcopy
from typing import Any

from app.design.catalog.form_policy import (
    AI_ALIASES,
    DERIVED,
    FORM_CONFIG_FILLS,
    GENERATE,
    MANUAL,
    UNKNOWN,
    form_config_manual_location,
    form_config_policy,
    generate_keys,
    manual_location,
    normalize_key,
    policy_of,
)
from app.design.catalog.vform3_widgets import FORM_CONFIG_DEFAULTS, WIDGETS

ManualHint = dict[str, str]


def widget_spec(widget_type: str) -> dict[str, Any] | None:
    return WIDGETS.get(widget_type)


def _resolve_ai_value(
    widget_type: str, key: str, ai_options: dict[str, Any]
) -> tuple[bool, Any]:
    """按真实键与 AI 别名查找模型给出的值。"""
    if key in ai_options:
        return True, ai_options[key]
    for alias, target in AI_ALIASES.items():
        if target == key and widget_type == "button" and alias in ai_options:
            return True, ai_options[alias]
    return False, None


def build_options(widget_type: str, ai_options: dict[str, Any]) -> dict[str, Any]:
    """按能力表顺序补齐组件 options：AI 可填属性取值，其余用设计器默认值。"""
    spec = WIDGETS.get(widget_type)
    if spec is None:
        raise ValueError(f"不支持的 VForm3 组件: {widget_type}")
    raw = ai_options if isinstance(ai_options, dict) else {}
    options: dict[str, Any] = {}
    for key, default in spec["options"].items():
        present, value = _resolve_ai_value(widget_type, key, raw)
        if present and policy_of(widget_type, key) == GENERATE:
            options[key] = deepcopy(value)
        else:
            options[key] = deepcopy(default)
    return options


_IGNORED_CROSS_WIDGET_KEYS = frozenset({"validation", "validationHint"})


def validate_ai_options(
    widget_type: str,
    raw_options: Any,
    field_name: str = "",
) -> tuple[list[str], list[ManualHint]]:
    """校验模型为组件填写的属性：未知键报错，不支持键给出手动设置提示。"""
    if not isinstance(raw_options, dict):
        return ["组件 options 必须是对象"], []
    spec = WIDGETS.get(widget_type)
    if spec is None:
        return [], []
    display_name = field_name or str(
        raw_options.get("name") or raw_options.get("label") or "<无name>"
    )
    errors: list[str] = []
    hints: list[ManualHint] = []
    seen: set[str] = set()
    for raw_key in raw_options:
        key = normalize_key(widget_type, raw_key)
        if key not in spec["options"]:
            # 模型常把校验属性顺手带到不支持该校验的组件上，转换时会忽略；不因此阻断整次生成。
            if key in _IGNORED_CROSS_WIDGET_KEYS:
                continue
            errors.append(f"组件 '{widget_type}' 不支持属性 '{raw_key}'")
            continue
        if policy_of(widget_type, key) == MANUAL and key not in seen:
            seen.add(key)
            hints.append(
                {
                    "field": display_name,
                    "prop": key,
                    "where": manual_location(widget_type, key),
                }
            )
    return errors, hints


def validate_form_config(
    raw_config: Any,
) -> tuple[list[str], list[ManualHint]]:
    """校验模型修改的表单设置字段，只允许基本属性 + 全局函数。"""
    if not isinstance(raw_config, dict):
        return ["formConfig 必须是对象"], []
    errors: list[str] = []
    hints: list[ManualHint] = []
    for key in raw_config:
        policy = form_config_policy(key)
        if policy == UNKNOWN:
            errors.append(f"表单设置不支持字段 '{key}'")
        elif policy == MANUAL:
            hints.append(
                {
                    "field": "表单设置",
                    "prop": key,
                    "where": form_config_manual_location(key),
                }
            )
    return errors, hints


def filter_form_config(raw_config: Any) -> dict[str, Any]:
    """过滤模型给出的表单设置：只保留允许 AI 修改的字段。"""
    if not isinstance(raw_config, dict):
        return {}
    return {
        key: deepcopy(value)
        for key, value in raw_config.items()
        if key in FORM_CONFIG_FILLS and value is not None
    }


def form_config_defaults() -> dict[str, Any]:
    return deepcopy(FORM_CONFIG_DEFAULTS)


def is_supported_widget(widget_type: str) -> bool:
    return widget_type in WIDGETS


def is_generated_key(widget_type: str, key: str) -> bool:
    return policy_of(widget_type, key) == GENERATE


def is_derived_key(widget_type: str, key: str) -> bool:
    return policy_of(widget_type, key) == DERIVED


def ai_options_prompt() -> str:
    """生成注入表单设计提示词的属性白名单。"""
    lines = [
        "## AI 可填属性清单（自动生成）",
        "",
        "只允许在组件 options 中输出下列键；未列出的属性（高级属性、事件属性、"
        "自定义/全局 CSS 样式、自定义校验脚本等）不支持 AI 生成，不要输出。",
        "",
    ]
    for widget_type in WIDGETS:
        keys = "、".join(generate_keys(widget_type))
        lines.append(f"- {widget_type}：{keys}")
    lines.extend(
        [
            "",
            "## 表单设置可填字段（自动生成）",
            "",
            "用 `update_form_config` 操作修改，可用字段："
            + "、".join(FORM_CONFIG_FILLS)
            + "。",
            "不支持 AI 生成：cssCode、customClass、onFormCreated、onFormMounted、onFormDataChange。",
        ]
    )
    return "\n".join(lines)
