"""
FlowMind 智能流程设计服务 - 表单字段级校验器

在 JSON 层校验表单 widgetList（form_design 专属），转换 VForm3 之前早失败。
业务规则 FORM_FF001~010 之外，FORM_FF011/012 依据表单能力表校验
AI 填写的组件属性与表单设置：未知属性报错，不支持的属性给出手动设置提示。
"""

import re
from collections.abc import Iterator
from typing import Any

from app.design.catalog.form_schema import validate_ai_options, validate_form_config
from app.design.catalog.vform3_widgets import (
    CONTAINER_TYPES,
    FIELD_TYPES,
    WIDGET_TYPES,
)
from app.design.form.widget_tree import iter_widgets
from app.design.operations import split_widget_changes
from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
OPTION_ITEM_TYPES = {"radio", "checkbox", "select", "cascader"}
ALLOWED_WIDGET_TYPES = set(WIDGET_TYPES)


class FormFieldValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        errors: list[ValidationError] = []
        warnings: list[ValidationError] = []
        widgets = output.get("widgetList", []) or []
        if not widgets:
            errors.append(ValidationError("FORM_FF001", "widgetList 数组为空"))
            return ValidationResult.from_errors(errors)
        seen_names: set[str] = set()
        for widget in iter_widgets(widgets):
            self._check_widget(widget, seen_names, errors, warnings)
        hints = self._check_ai_properties(output, errors)
        result = ValidationResult.from_errors(errors + warnings)
        result.manual_hints = hints
        return result

    def _check_widget(
        self,
        widget: dict,
        seen_names: set[str],
        errors: list[ValidationError],
        warnings: list[ValidationError],
    ) -> None:
        options = widget.get("options", {}) or {}
        name = options.get("name", "")
        widget_type = (widget.get("type") or "").lower()
        if widget_type and widget_type not in ALLOWED_WIDGET_TYPES:
            errors.append(
                ValidationError(
                    "FORM_FF009",
                    f"不支持的 VForm3 组件: '{widget_type}'",
                    element_id=name,
                )
            )
        requires_flag = widget_type != "grid-col"
        if not widget_type or (requires_flag and "formItemFlag" not in widget):
            errors.append(
                ValidationError(
                    "FORM_FF002",
                    f"表单组件缺少 type/formItemFlag: {name or '<无name>'}",
                    element_id=name,
                )
            )
        if widget_type in FIELD_TYPES:
            self._check_field_name(name, seen_names, errors)
        self._check_option_rules(widget_type, name, options, errors, warnings)
        self._check_label_and_flags(widget_type, name, options, errors)
        self._check_container(widget_type, widget, errors)

    def _check_field_name(
        self,
        name: str,
        seen_names: set[str],
        errors: list[ValidationError],
    ) -> None:
        if not name:
            errors.append(ValidationError("FORM_FF002", "表单字段缺少 options.name"))
            return
        if name in seen_names:
            errors.append(
                ValidationError(
                    "FORM_FF003", f"字段绑定名重复: '{name}'", element_id=name
                )
            )
        elif not NAME_PATTERN.match(name):
            errors.append(
                ValidationError(
                    "FORM_FF003",
                    f"字段绑定名不符合 [a-z][a-z0-9_]* 规范: '{name}'",
                    element_id=name,
                )
            )
        seen_names.add(name)

    def _check_option_rules(
        self,
        widget_type: str,
        name: str,
        options: dict,
        errors: list[ValidationError],
        warnings: list[ValidationError],
    ) -> None:
        if widget_type in OPTION_ITEM_TYPES and not options.get("optionItems"):
            errors.append(
                ValidationError(
                    "FORM_FF004",
                    f"{widget_type} 组件 '{name}' 的 optionItems 不能为空",
                    element_id=name,
                )
            )
        if widget_type == "cascader" and options.get("optionItems"):
            if _max_depth(options["optionItems"]) > 3:
                warnings.append(
                    ValidationError(
                        "FORM_FF006",
                        f"cascader '{name}' 嵌套层级超过 3 层",
                        severity=ValidationSeverity.WARNING,
                        element_id=name,
                    )
                )

    def _check_label_and_flags(
        self,
        widget_type: str,
        name: str,
        options: dict,
        errors: list[ValidationError],
    ) -> None:
        if (
            widget_type in FIELD_TYPES
            and options.get("required")
            and options.get("disabled")
        ):
            errors.append(
                ValidationError(
                    "FORM_FF005",
                    f"字段 '{name}' 的 required 与 disabled 不能同时为 true",
                    element_id=name,
                )
            )
        label = options.get("label", "")
        if widget_type in FIELD_TYPES and (not label or len(label) > 30):
            errors.append(
                ValidationError(
                    "FORM_FF007",
                    f"字段 '{name}' 的 label 长度应为 1-30",
                    element_id=name,
                )
            )

    def _check_container(
        self,
        widget_type: str,
        widget: dict,
        errors: list[ValidationError],
    ) -> None:
        if (
            widget_type in (CONTAINER_TYPES - {"grid-col"})
            and widget.get("formItemFlag") is not False
        ):
            errors.append(
                ValidationError(
                    "FORM_FF008",
                    f"容器组件 '{widget_type}' 的 formItemFlag 必须为 false",
                )
            )
        if widget_type in CONTAINER_TYPES and not _has_valid_children(widget):
            errors.append(
                ValidationError(
                    "FORM_FF010", f"容器组件 '{widget_type}' 的嵌套结构不合法"
                )
            )

    def _check_ai_properties(
        self, output: dict, errors: list[ValidationError]
    ) -> list[dict[str, str]]:
        hints: list[dict[str, str]] = []
        for widget_type, field_name, raw_options in _ai_option_sources(output):
            problems, widget_hints = validate_ai_options(
                widget_type, raw_options, field_name
            )
            errors.extend(
                ValidationError("FORM_FF011", problem, element_id=field_name)
                for problem in problems
            )
            hints.extend(widget_hints)
        for raw_config in _ai_form_config_sources(output):
            problems, config_hints = validate_form_config(raw_config)
            errors.extend(
                ValidationError("FORM_FF012", problem) for problem in problems
            )
            hints.extend(config_hints)
        return hints


def _ai_option_sources(output: dict) -> Iterator[tuple[str, str, Any]]:
    """只校验 AI 本轮填写的属性，不碰基线表单里已有的完整 VForm3 默认值。"""
    operations = output.get("operations")
    if not isinstance(operations, list):
        yield from _sources_from_widgets(output.get("widgetList") or [])
        return
    widgets = output.get("widgetList") or []
    for operation in operations:
        op = operation.get("op")
        if op == "replace_form":
            yield from _sources_from_widgets(operation.get("widgetList") or [])
        elif op == "add_widget":
            yield from _sources_from_widgets([operation.get("widget") or {}])
        elif op == "update_widget":
            name = str(operation.get("widget_name") or "")
            widget_type = _find_widget_type(widgets, name)
            if widget_type:
                _, option_changes = split_widget_changes(operation.get("changes") or {})
                yield widget_type, name, option_changes


def _sources_from_widgets(widgets: list[dict]) -> Iterator[tuple[str, str, Any]]:
    for widget in iter_widgets(widgets):
        widget_type = (widget.get("type") or "").lower()
        if not widget_type:
            continue
        options = widget.get("options")
        if isinstance(options, dict):
            yield widget_type, str(options.get("name") or ""), options


def _find_widget_type(widgets: list[dict], name: str) -> str:
    for widget in iter_widgets(widgets):
        options = widget.get("options") or {}
        if options.get("name") == name:
            return str(widget.get("type") or "").lower()
    return ""


def _ai_form_config_sources(output: dict) -> Iterator[Any]:
    operations = output.get("operations")
    if not isinstance(operations, list):
        config = output.get("formConfig")
        if config:
            yield config
        return
    for operation in operations:
        if operation.get("op") == "replace_form":
            yield operation.get("formConfig") or {}
        elif operation.get("op") == "update_form_config":
            yield operation.get("changes") or {}


def _max_depth(items: list[dict]) -> int:
    """计算 optionItems 的最大嵌套深度"""
    depth = 1
    for item in items:
        children = item.get("children") or []
        if children:
            depth = max(depth, 1 + _max_depth(children))
    return depth


def _has_valid_children(widget: dict) -> bool:
    widget_type = widget.get("type")
    if widget_type == "grid":
        return isinstance(widget.get("cols"), list) and all(
            child.get("type") == "grid-col" for child in widget["cols"]
        )
    child_key = {"card": "widgetList", "tab": "tabs", "table": "rows"}.get(widget_type)
    return child_key is None or isinstance(widget.get(child_key), list)
