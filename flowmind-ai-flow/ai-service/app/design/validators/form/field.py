"""
FlowMind 智能流程设计服务 - 表单字段级校验器

在 JSON 层校验表单 widgetList（form_design 专属），转换 VForm3 之前早失败。
业务规则 FORM_FF001~010 之外，FORM_FF011/012 依据表单能力表校验
AI 填写的组件属性与表单设置：未知属性报错，不支持的属性给出手动设置提示。
"""

import re
from collections.abc import Iterator
from typing import Any

from app.design.catalog.form_policy import (
    form_config_manual_location,
    manual_location,
)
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

# 用户明确要求“再加一个字段”却没给字段定义时，不能拿无关修改凑数。
_ADD_FIELD_HINT_RE = re.compile(
    r"(?:再|还)?(?:加|增加|新增|添加)\s*(?:一?个)?\s*字段\s*[。.!！?？]*$"
)
# 从“删除/修改 XXX 字段”里提取目标字段名，用于识别不存在的字段。
_FIELD_ACTION_RE = re.compile(
    r"(?:删除|删掉|移除|去掉|修改|更改|改掉)\s*(?:不存在的?)?\s*"
    r"[「“\"']?([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9_]*?)"
    r"[」”\"']?\s*(?:字段|一栏|项|栏)"
)
_UNSUPPORTED_CSS_RE = re.compile(r"自定义\s*css|customclass|css\s*样式", re.IGNORECASE)
_UNSUPPORTED_EVENT_RE = re.compile(
    r"事件属性|onchange|onformcreated|onformmounted|onformdatachange|javascript",
    re.IGNORECASE,
)
#: 标签里带这些词说明是上传类字段，不能用普通文本输入框顶替
_UPLOAD_LABEL_RE = re.compile(r"附件|上传|扫描件|证明材料|证明文件|照片|图片|证件照")
_IMAGE_UPLOAD_LABEL_RE = re.compile(r"照片|图片|证件照")
_UPLOAD_WIDGET_TYPES = {"file-upload", "picture-upload"}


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
        _check_user_field_requests(output, context, errors)
        hints.extend(_requested_manual_hints(output, context))
        result = ValidationResult.from_errors(errors + warnings)
        result.manual_hints = _dedupe_hints(hints)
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
        self._check_upload_semantics(widget_type, name, options, errors)
        self._check_container(widget_type, widget, errors)

    def _check_upload_semantics(
        self,
        widget_type: str,
        name: str,
        options: dict,
        errors: list[ValidationError],
    ) -> None:
        """附件/照片类字段必须用上传组件，不能生成为文本框。"""
        label = str(options.get("label") or "")
        if not _UPLOAD_LABEL_RE.search(label):
            return
        if widget_type in _UPLOAD_WIDGET_TYPES:
            return
        expected = (
            "picture-upload" if _IMAGE_UPLOAD_LABEL_RE.search(label) else "file-upload"
        )
        errors.append(
            ValidationError(
                "FORM_FF015",
                f"字段 '{label}' 需要上传文件，组件类型应使用 {expected}，不能用 {widget_type or '文本'}",
                element_id=name,
            )
        )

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


def ambiguous_add_field_message(user_input: str) -> str | None:
    """用户只说“再加一个字段”时，先追问字段名称和类型。"""
    if _ADD_FIELD_HINT_RE.search((user_input or "").strip()):
        return "想新增什么字段？请告诉我字段名称和类型，例如输入框、下拉框。"
    return None


def missing_field_request_message(
    user_input: str, current_form_data: dict
) -> str | None:
    """用户要删除/修改的字段不在当前表单里时，返回带当前字段列表的追问。"""
    text = (user_input or "").strip()
    if not text:
        return None
    labels = _labels_from_widgets(current_form_data.get("widgetList") or [])
    for match in _FIELD_ACTION_RE.finditer(text):
        target = match.group(1).strip()
        if not target or _label_matches(target, labels):
            continue
        current = "、".join(labels) if labels else "无"
        return (
            f"表单里没有找到「{target}」字段。当前字段有：{current}，"
            "请确认要操作哪个字段。"
        )
    return None


def _check_user_field_requests(
    output: dict,
    context: ValidatorContext,
    errors: list[ValidationError],
) -> None:
    """拦住两类静默误改：模糊新增字段、对不存在字段的删除/修改。"""
    if context.design_type != "form_design" or context.mode != "design":
        return
    user_input = (context.user_input or "").strip()
    if not user_input:
        return
    operations = output.get("operations") or []
    op_names = {
        str(operation.get("op") or "")
        for operation in operations
        if isinstance(operation, dict)
    }
    ambiguous = ambiguous_add_field_message(user_input)
    if ambiguous and not ({"add_widget", "replace_form"} & op_names):
        errors.append(ValidationError("FORM_FF013", ambiguous))
    missing = missing_field_request_message(user_input, context.current_form_data)
    if missing:
        errors.append(ValidationError("FORM_FF014", missing))


def _requested_manual_hints(
    output: dict, context: ValidatorContext
) -> list[dict[str, str]]:
    """用户明确要自定义 CSS / 事件脚本时，即使模型没输出这些键也给手动提示。"""
    if context.design_type != "form_design" or context.mode != "design":
        return []
    text = context.user_input or ""
    target_label, target_type = _find_mentioned_widget(context, text)
    hints: list[dict[str, str]] = []
    if _UNSUPPORTED_CSS_RE.search(text):
        form_level = "表单设置" in text or "全局" in text
        hints.append(
            {
                "field": "表单设置" if form_level else target_label or "组件",
                "prop": "customClass",
                "where": (
                    form_config_manual_location("customClass")
                    if form_level
                    else manual_location(target_type or "input", "customClass")
                ),
            }
        )
    if _UNSUPPORTED_EVENT_RE.search(text):
        prop = "onChange" if "onchange" in text.lower() else "事件属性"
        hints.append(
            {
                "field": target_label or "组件",
                "prop": prop,
                "where": manual_location(target_type or "input", "onChange"),
            }
        )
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


def _dedupe_hints(hints: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str, str]] = set()
    result: list[dict[str, str]] = []
    for hint in hints:
        key = (hint.get("field", ""), hint.get("prop", ""), hint.get("where", ""))
        if key in seen:
            continue
        seen.add(key)
        result.append(hint)
    return result


def _labels_from_widgets(widgets: list[dict]) -> list[str]:
    labels: list[str] = []
    for widget in iter_widgets(widgets):
        options = widget.get("options") or {}
        label = str(options.get("label") or "").strip()
        name = str(options.get("name") or "").strip()
        if label or name:
            labels.extend(part for part in (label, name) if part)
    return list(dict.fromkeys(labels))


def _label_matches(target: str, labels: list[str]) -> bool:
    normalized = target.strip().lower()
    return any(
        normalized == label.lower()
        or normalized in label.lower()
        or label.lower() in normalized
        for label in labels
        if label
    )


def _find_mentioned_widget(context: ValidatorContext, text: str) -> tuple[str, str]:
    widgets = context.current_form_data.get("widgetList") or []
    for widget in iter_widgets(widgets):
        options = widget.get("options") or {}
        label = str(options.get("label") or "").strip()
        name = str(options.get("name") or "").strip()
        if (label and label in text) or (name and name in text):
            return label or name, str(widget.get("type") or "")
    return "", ""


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
