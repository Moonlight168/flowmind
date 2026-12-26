"""
FlowMind 智能流程设计服务 - VForm3 格式转换器

将 AI 生成的简化格式自动补全为完整的 VForm3 JSON 格式。
- AI 生成：简化字段（type、formItemFlag、options 核心业务字段）
- 转换后：完整 VForm3 格式（包含 key、id、icon、元数据、全部 options 默认值）
组件与属性的默认值统一来自 catalog/vform3_widgets.py 与 catalog/form_schema.py。
"""

import random
import time
from copy import deepcopy
from typing import Any

from app.design.catalog.form_schema import (
    build_options,
    filter_form_config,
    form_config_defaults,
    is_supported_widget,
)
from app.design.catalog.vform3_widgets import WIDGETS

_CHILD_KEYS: dict[str, str] = {
    "grid": "cols",
    "card": "widgetList",
    "tab": "tabs",
    "table": "rows",
    "grid-col": "widgetList",
    "table-cell": "widgetList",
    "tab-pane": "widgetList",
}

_NO_KEY_WIDGETS: frozenset[str] = frozenset({"table-cell", "tab-pane"})


def generate_id(prefix: str = "") -> str:
    """生成唯一 ID"""
    timestamp = int(time.time() * 1000) % 100000
    rand = random.randint(10000, 99999)
    return f"{prefix}{timestamp}{rand}" if prefix else f"{timestamp}{rand}"


def generate_key() -> int:
    """生成随机数字 key"""
    return random.randint(10000, 99999)


def _base_widget(
    widget_type: str,
    options: dict[str, Any],
    widget_id: str | None = None,
) -> dict[str, Any]:
    """按能力表生成组件外壳（不含子节点）。"""
    spec = WIDGETS[widget_type]
    result: dict[str, Any] = {
        "type": widget_type,
        "icon": spec["icon"],
        "options": options,
        "id": widget_id or generate_id(widget_type),
    }
    if widget_type not in _NO_KEY_WIDGETS:
        result = {"key": generate_key(), **result}
    if "formItemFlag" in spec:
        result["formItemFlag"] = spec["formItemFlag"]
    if spec.get("category"):
        result["category"] = spec["category"]
    if spec.get("internal"):
        result["internal"] = True
    result.update(deepcopy(spec.get("extra", {})))
    return result


def _transform_widget(widget: dict[str, Any]) -> dict[str, Any]:
    """转换单个 widget 为完整 VForm3 格式。"""
    if widget.get("id") is not None and widget.get("key") is not None:
        return deepcopy(widget)
    widget_type = widget.get("type", "")
    if not is_supported_widget(widget_type):
        raise ValueError(f"不支持的 VForm3 组件: {widget_type}")
    ai_options = widget.get("options")
    options = build_options(
        widget_type, ai_options if isinstance(ai_options, dict) else {}
    )
    if widget_type == "grid-col":
        span = options.get("span", 12)
        options["md"] = span
        options["sm"] = span
        options["xs"] = span
    result = _base_widget(widget_type, options)
    if widget_type in _CHILD_KEYS:
        _attach_children(result, widget, widget_type)
    return result


def _attach_children(
    result: dict[str, Any], widget: dict[str, Any], widget_type: str
) -> None:
    """按容器类型挂接子节点。"""
    if widget_type == "tab":
        result["tabs"] = _transform_tabs(widget.get("tabs") or [{}])
        return
    if widget_type == "table":
        result["rows"] = _transform_table_rows(widget.get("rows") or [{}])
        return
    if widget_type == "grid":
        result["cols"] = [
            _transform_grid_col(col) for col in (widget.get("cols") or [])
        ]
        return
    child_key = _CHILD_KEYS[widget_type]
    children = widget.get(child_key) or []
    result[child_key] = [_transform_widget(child) for child in children]


def _transform_grid_col(col: dict[str, Any]) -> dict[str, Any]:
    """兼容 AI 简化形态：grid.cols 子项未显式写 type 时按 grid-col 转换。"""
    if col.get("type") == "grid-col":
        return _transform_widget(col)
    options = dict(col.get("options") or {})
    if "span" in col and "span" not in options:
        options["span"] = col["span"]
    normalized = {
        **col,
        "type": "grid-col",
        "formItemFlag": False,
        "options": options,
    }
    if "widgetList" not in normalized and isinstance(col.get("children"), list):
        normalized["widgetList"] = col["children"]
    return _transform_widget(normalized)


def _transform_tabs(tabs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """转换 tab 的 tab-pane 列表。"""
    result = []
    for index, tab in enumerate(tabs):
        options = dict(tab.get("options") or {})
        if not options.get("name"):
            options["name"] = tab.get("name") or f"tab{index + 1}"
        if not options.get("label"):
            options["label"] = (
                tab.get("label") or tab.get("title") or f"tab {index + 1}"
            )
        options["active"] = index == 0
        pane = _base_widget("tab-pane", options, tab.get("id"))
        pane["widgetList"] = [
            _transform_widget(item) for item in tab.get("widgetList", [])
        ]
        result.append(pane)
    return result


def _transform_table_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """转换 table 的 rows。"""
    return [
        {
            "cols": [_transform_table_cell(cell) for cell in row.get("cols", [{}])],
            "id": row.get("id") or generate_id("table-row-"),
            "merged": bool(row.get("merged", False)),
        }
        for row in rows
    ]


def _transform_table_cell(cell: dict[str, Any]) -> dict[str, Any]:
    """转换 table 的 table-cell。"""
    options = build_options("table-cell", cell.get("options") or {})
    if not options.get("name"):
        options["name"] = generate_id("table-cell-")
    result = _base_widget("table-cell", options, cell.get("id"))
    result["merged"] = bool(cell.get("merged", False))
    result["widgetList"] = [
        _transform_widget(item) for item in cell.get("widgetList", [])
    ]
    return result


def _build_form_config(
    ai_config: Any, current_config: dict[str, Any] | None
) -> dict[str, Any]:
    """保留现有表单设置，只叠加 AI 允许修改的字段。"""
    merged = {**form_config_defaults(), **(current_config or {})}
    merged.update(filter_form_config(ai_config))
    return merged


def transform_to_vform3(
    ai_result: dict[str, Any], current_form_data: dict[str, Any] | None = None
) -> dict[str, Any]:
    """将 AI 生成的简化格式转换为完整的 VForm3 JSON。"""
    current = current_form_data or {}
    transformed_widgets = [
        _transform_widget(widget) for widget in ai_result.get("widgetList", []) or []
    ]
    name = (
        ai_result.get("form_name")
        or current.get("form_name")
        or current.get("formName")
        or ""
    )
    return {
        **{key: value for key, value in current.items() if key != "content"},
        "form_name": name,
        "formName": name,
        "widgetList": transformed_widgets,
        "formConfig": _build_form_config(
            ai_result.get("formConfig"), current.get("formConfig")
        ),
    }
