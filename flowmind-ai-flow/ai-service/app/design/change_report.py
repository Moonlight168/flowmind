"""把设计操作翻译成面向用户的变更摘要与明细。

只服务表单与流程模型两个场景：分类与流程基本信息只改几个文本字段，
前端沿用原有的字段 diff 呈现，不走这里。

明细按动作分组 —— 每个动作一行，行内列出受影响的字段/节点，
避免「一个字段一行」把面板撑长。
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from app.design.catalog.vform3_widgets import FIELD_TYPES
from app.design.operations import find_widget, split_widget_changes

#: 分组：(动作, 摘要模板, 归入本组的操作)
_GROUPS: dict[str, list[tuple[str, str, tuple[str, ...]]]] = {
    "form": [
        ("add", "新增 {n} {unit}", ("add_widget",)),
        ("update", "修改 {n} {unit}", ("update_widget",)),
        ("remove", "删除 {n} {unit}", ("remove_widget",)),
        ("move", "调整 {n} {unit}位置", ("move_widget",)),
    ],
    "flow": [
        ("add", "新增 {n} 个节点", ("add_node",)),
        ("update", "修改 {n} 个节点", ("update_node",)),
        ("remove", "删除 {n} 个节点", ("remove_node",)),
        ("add", "新增 {n} 条连线", ("add_edge",)),
        ("update", "修改 {n} 条连线", ("update_edge",)),
        ("remove", "删除 {n} 条连线", ("remove_edge",)),
    ],
}

#: 表单组件属性 → 中文名（同时供 finalize 拆分摘要使用）
WIDGET_ATTRS = {
    "name": "字段标识",
    "label": "标题",
    "labelAlign": "标签对齐",
    "defaultValue": "默认值",
    "placeholder": "占位符",
    "columnWidth": "栅格宽度",
    "size": "组件尺寸",
    "labelWidth": "标签宽度",
    "labelHidden": "隐藏标题",
    "disabled": "禁用",
    "hidden": "隐藏",
    "required": "必填",
    "requiredHint": "必填提示",
    "validation": "校验规则",
    "validationHint": "校验提示",
    "uploadURL": "上传地址",
    "uploadTip": "上传提示",
    "withCredentials": "携带凭证",
    "multipleSelect": "允许多选",
    "showFileList": "显示文件列表",
    "limit": "数量限制",
    "fileMaxSize": "文件大小限制",
    "fileTypes": "文件类型",
    "gutter": "栅格间距",
    "colHeight": "列高度",
    "rows": "行数",
    "readonly": "只读",
    "displayStyle": "显示样式",
    "buttonStyle": "按钮样式",
    "border": "边框",
    "optionItems": "选项",
    "contentHeight": "内容高度",
    "startPlaceholder": "开始占位符",
    "endPlaceholder": "结束占位符",
    "autoFullWidth": "自动撑满宽度",
    "clearable": "可清空",
    "editable": "可编辑",
    "format": "显示格式",
    "filterable": "可筛选",
    "allowCreate": "允许创建选项",
    "remote": "远程数据",
    "automaticDropdown": "自动展开",
    "multiple": "多选",
    "multipleLimit": "最多选择数",
    "type": "类型",
    "valueFormat": "值格式",
    "showStops": "显示刻度",
    "textContent": "展示内容",
    "htmlContent": "HTML 内容",
    "checkStrictly": "父子独立选择",
    "showAllLevels": "显示全部层级",
    "span": "列宽",
    "offset": "偏移",
    "push": "左推",
    "pull": "右拉",
    "responsive": "响应式",
    "cellWidth": "单元格宽度",
    "cellHeight": "单元格高度",
    "colspan": "跨列",
    "rowspan": "跨行",
    "showPassword": "显示密码",
    "direction": "方向",
    "contentPosition": "标题位置",
}
_WIDGET_ATTRS = WIDGET_ATTRS

_WIDGET_TYPE_LABELS = {
    "static-text": "说明文字",
    "divider": "分隔线",
    "button": "按钮",
    "grid": "栅格布局",
    "grid-col": "栅格列",
    "table": "表格布局",
    "table-cell": "表格单元格",
    "tab": "标签页",
    "tab-pane": "标签页",
    "card": "卡片布局",
}

_FORM_CONFIG_ATTRS = {
    "modelName": "表单名称",
    "refName": "关联名",
    "rulesName": "验证规则名",
    "labelWidth": "标签宽度",
    "labelPosition": "标签位置",
    "size": "组件尺寸",
    "labelAlign": "标签对齐",
    "functions": "全局函数",
}

_FORM_CONFIG_VALUE_LABELS = {
    "labelPosition": {"left": "左侧", "right": "右侧", "top": "顶部"},
    "size": {"small": "小", "default": "默认", "large": "大"},
    "labelAlign": {"left": "左对齐", "right": "右对齐"},
}

#: 流程节点属性 → 中文名
_NODE_ATTRS = {
    "name": "名称",
    "candidate_groups": "候选角色",
    "assignee": "审批人",
    "form_key": "表单",
    "type": "类型",
    "condition": "分支条件",
    "priority": "优先级",
    "due_date": "到期策略",
    "multi_instance": "多实例",
    "task_listeners": "任务监听器",
    "execution_listeners": "执行监听器",
    "extension_properties": "扩展属性",
}

_ASSIGNMENT_ATTRS = {
    "assignee",
    "candidate_users",
    "candidate_groups",
    "data_type",
    "text",
}

_ASSIGNMENT_TYPES = {
    "INITIATOR": "发起人",
    "USERS": "指定用户",
    "ROLES": "角色",
    "DEPTS": "部门",
    "EXPRESSION": "表达式",
}

_ASSIGNMENT_TYPE_ALIASES = {
    "ROLE": "ROLES",
    "USER": "USERS",
    "DEPT": "DEPTS",
}


def build_change_report(
    design_type: str,
    operations: list[dict[str, Any]],
    baseline: dict[str, Any],
    result: dict[str, Any],
    available_forms: list[dict[str, Any]] | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """返回 (摘要, 明细行)。

    明细每项是 `{action, label, detail}`：`action` 供前端着色，`label` 是动作标题
    （如“新增 6 个字段”），`detail` 是要列出的字段/节点。拆成两段是为了让前端
    分行渲染 —— 动作和明细挤在同一行时，长列表折行后很难扫读。
    """
    kind = "form" if design_type == "form_design" else "flow"
    ops = [op for op in operations if isinstance(op, dict)]
    counts = Counter(str(op.get("op") or "") for op in ops)

    replace_op = "replace_form" if kind == "form" else "replace_graph"
    if counts.get(replace_op):
        return _replace_report(kind, baseline, result)

    old_widgets = _baseline_widgets(baseline) if kind == "form" else []
    old_nodes = list(baseline.get("nodes") or [])

    summary_parts: list[str] = []
    details: list[dict[str, str]] = []
    if kind == "form":
        old_name = str(
            baseline.get("form_name") or baseline.get("formName") or ""
        ).strip()
        new_name = str(result.get("form_name") or result.get("formName") or "").strip()
        if new_name and old_name and new_name != old_name:
            summary_parts.append(f"修改表单名称为「{new_name}」")
            details.append(
                {
                    "action": "update",
                    "label": "修改表单名称",
                    "detail": f"{old_name or '未命名表单'} → {new_name}",
                }
            )
        config_parts = _form_config_change_parts(
            [op for op in ops if op.get("op") == "update_form_config"],
            baseline,
            result,
        )
        if config_parts:
            label = f"修改 {len(config_parts)} 项表单设置"
            summary_parts.append(label)
            details.append(
                {
                    "action": "update",
                    "label": label,
                    "detail": f"表单设置 · {'、'.join(config_parts)}",
                }
            )
    for action, template, op_names in _GROUPS[kind]:
        group = [op for op in ops if str(op.get("op") or "") in op_names]
        if not group:
            continue
        # 修改项的正文里已用顿号分隔属性，项与项之间改用分号
        separator = "；" if action == "update" else "、"
        if kind == "form" and action == "update":
            final_widgets = result.get("widgetList")
            items = [
                _update_widget_item(op, old_widgets, final_widgets) for op in group
            ]
        else:
            items = [
                _item_text(op, kind, old_widgets, old_nodes, available_forms or [])
                for op in group
            ]
        items = [item for item in items if item]
        if not items:
            continue
        unit = (
            _form_group_unit(action, group, old_widgets, result)
            if kind == "form"
            else "个字段"
        )
        label = template.format(n=len(items), unit=unit)
        summary_parts.append(label)
        details.append(
            {"action": action, "label": label, "detail": separator.join(items)}
        )
    fallback = (
        ("未修改字段" if kind == "form" else "未修改节点")
        if ops
        else "更新设计"
    )
    return "、".join(summary_parts) or fallback, details


def _replace_report(
    kind: str, baseline: dict[str, Any], result: dict[str, Any]
) -> tuple[str, list[dict[str, str]]]:
    """整体替换：摘要给出规模变化，明细列出新内容的名称。"""
    if kind == "form":
        old_count = len(_baseline_widgets(baseline))
        widgets = result.get("widgetList") or []
        names = [_widget_summary(widget) for widget in widgets]
        unit = _form_widgets_unit(widgets)
        op_label = "整体替换表单"
    else:
        old_count = len(baseline.get("nodes") or [])
        names = [_node_config_summary(node) for node in result.get("nodes") or []]
        unit, op_label = "个节点", "整体替换流程图"

    new_count = len(names)
    summary = (
        f"{op_label}（{old_count} → {new_count} {unit}）"
        if old_count
        else f"生成 {new_count} {unit}"
    )
    fields = "、".join(name for name in names if name)
    if not fields:
        return summary, []
    return summary, [{"action": "replace", "label": summary, "detail": fields}]


def _item_text(
    operation: dict[str, Any],
    kind: str,
    old_widgets: list[dict[str, Any]],
    old_nodes: list[dict[str, Any]],
    available_forms: list[dict[str, Any]],
) -> str:
    op = str(operation.get("op") or "")
    if kind == "form":
        if op == "add_widget":
            return _widget_label(operation.get("widget") or {})
        if op in {"remove_widget", "move_widget"}:
            return _widget_display(old_widgets, operation.get("widget_name"))
        return ""
    if op == "add_node":
        node = operation.get("node") or {}
        return _node_config_summary(node)
    if op == "remove_node":
        return _node_label(old_nodes, operation.get("node_id"))
    if op == "update_node":
        return _update_node_item(operation, old_nodes, available_forms)
    if op in {"add_edge", "update_edge", "remove_edge"}:
        return _edge_label(operation.get("edge") or operation)
    return ""


def _update_widget_item(
    operation: dict[str, Any],
    old_widgets: list[dict[str, Any]],
    final_widgets: list[dict[str, Any]] | None = None,
) -> str:
    widget_name = str(operation.get("widget_name") or "?")
    old_widget = find_widget(old_widgets, widget_name) or {}
    old_options = old_widget.get("options") or {}
    attributes, options = split_widget_changes(operation.get("changes") or {})
    if final_widgets is not None:
        final_name = str(options.get("name", widget_name))
        final_widget = find_widget(final_widgets, final_name)
        if not final_widget:
            return ""
        attributes = {key: final_widget.get(key) for key in attributes}
        final_options = final_widget.get("options") or {}
        options = {key: final_options.get(key) for key in options}
    parts = _widget_change_parts(old_options, options) + _widget_change_parts(
        old_widget, attributes
    )
    label = _widget_display(old_widgets, widget_name)
    return f"{label} · {'、'.join(parts)}" if parts else ""


def _widget_change_parts(before: dict, after: dict) -> list[str]:
    parts: list[str] = []
    for key, value in after.items():
        old_value = before.get(key)
        if old_value == value:
            continue
        label = _WIDGET_ATTRS.get(key, key)
        if key == "optionItems":
            parts.append(f"{label} {_option_items_change_text(old_value, value)}")
            continue
        parts.append(f"{label} {_format(old_value)} → {_format(value)}")
    return parts


def _update_node_item(
    operation: dict[str, Any],
    old_nodes: list[dict[str, Any]],
    available_forms: list[dict[str, Any]],
) -> str:
    node_id = operation.get("node_id")
    old_node = _find_node(old_nodes, node_id) or {}
    changes = operation.get("changes") or {}
    parts = _assignment_change_parts(old_node, changes)
    for attr, value in changes.items():
        if attr in _ASSIGNMENT_ATTRS:
            continue
        old_value = old_node.get(attr)
        if attr == "form_key":
            old_value = _form_display(old_value, available_forms)
            value = _form_display(value, available_forms)
        if old_value != value:
            parts.append(
                f"{_NODE_ATTRS.get(attr, attr)} {_format(old_value)} → {_format(value)}"
            )
    if not parts:
        return ""
    label = str(old_node.get("name") or node_id or "?")
    return f"{label} · {'、'.join(parts)}"


def _assignment_change_parts(
    old_node: dict[str, Any], changes: dict[str, Any]
) -> list[str]:
    if not (_ASSIGNMENT_ATTRS & changes.keys()):
        return []

    old_type = _normalize_assignment_type(old_node.get("data_type"))
    new_type = _normalize_assignment_type(changes.get("data_type", old_type))
    parts: list[str] = []
    if old_type != new_type:
        parts.append(
            f"审批方式 {_assignment_type_label(old_type)} → "
            f"{_assignment_type_label(new_type)}"
        )

    display_name = changes.get("text")
    if new_type == "ROLES":
        old_value = _existing_group(old_node, old_type, "ROLES", "candidate_groups")
        new_value = display_name or changes.get(
            "candidate_groups", old_node.get("candidate_groups")
        )
        if old_value != new_value:
            parts.append(f"候选角色 {_format(old_value)} → {_format(new_value)}")
    elif new_type == "DEPTS":
        old_value = _existing_group(old_node, old_type, "DEPTS", "candidate_groups")
        new_value = display_name or changes.get(
            "candidate_groups", old_node.get("candidate_groups")
        )
        if old_value != new_value:
            parts.append(f"候选部门 {_format(old_value)} → {_format(new_value)}")
    elif new_type in {"USERS", "EXPRESSION"}:
        old_value = _existing_assignee(old_node, old_type, new_type)
        new_value = (
            display_name
            or changes.get("assignee")
            or changes.get("candidate_users", old_node.get("candidate_users"))
        )
        if old_value != new_value:
            parts.append(f"审批人 {_format(old_value)} → {_format(new_value)}")
    return parts


def _existing_group(
    old_node: dict[str, Any], old_type: str, expected_type: str, field: str
) -> Any:
    if old_type and old_type != expected_type:
        return None
    return old_node.get("text") or old_node.get(field)


def _existing_assignee(old_node: dict[str, Any], old_type: str, new_type: str) -> Any:
    """旧节点没有 text 时退回 assignee / candidate_users，避免摘要显示“未设置”。"""
    if old_type and old_type != new_type:
        return None
    return (
        old_node.get("text")
        or old_node.get("assignee")
        or old_node.get("candidate_users")
    )


def _normalize_assignment_type(value: object) -> str:
    normalized = str(value or "").strip().upper()
    return _ASSIGNMENT_TYPE_ALIASES.get(normalized, normalized)


def _assignment_type_label(value: str) -> str:
    return _ASSIGNMENT_TYPES.get(value, value or "未设置")


def _form_display(form_key: object, available_forms: list[dict[str, Any]]) -> str:
    if not form_key:
        return "未绑定"
    normalized = str(form_key).strip().removeprefix("key_")
    for form in available_forms:
        identifiers = (
            form.get("formId"),
            form.get("id"),
            form.get("formKey"),
            form.get("form_key"),
        )
        if any(
            str(value).strip().removeprefix("key_") == normalized
            for value in identifiers
            if value is not None
        ):
            return str(form.get("formName") or form.get("name") or form_key)
    return str(form_key)


def _baseline_widgets(baseline: dict[str, Any]) -> list[dict[str, Any]]:
    """基线里的组件列表。表单宿主传的是 content(JSON 字符串)，需解析。"""
    widgets = baseline.get("widgetList")
    if isinstance(widgets, list):
        return widgets
    content = baseline.get("content")
    if isinstance(content, str) and content.strip():
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            return []
    if isinstance(content, dict):
        parsed = content.get("widgetList")
        return parsed if isinstance(parsed, list) else []
    return []


def _baseline_form_config(baseline: dict[str, Any]) -> dict[str, Any]:
    config = baseline.get("formConfig")
    if isinstance(config, dict):
        return config
    content = baseline.get("content")
    if isinstance(content, str) and content.strip():
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            return {}
    if isinstance(content, dict) and isinstance(content.get("formConfig"), dict):
        return content["formConfig"]
    return {}


def _form_config_change_parts(
    operations: list[dict[str, Any]],
    baseline: dict[str, Any],
    result: dict[str, Any],
) -> list[str]:
    if not operations:
        return []
    old_config = _baseline_form_config(baseline)
    new_config = result.get("formConfig")
    new_config = new_config if isinstance(new_config, dict) else {}
    parts: list[str] = []
    seen: set[str] = set()
    for operation in operations:
        for key, value in (operation.get("changes") or {}).items():
            if key in seen or key not in _FORM_CONFIG_ATTRS:
                continue
            seen.add(key)
            final_value = new_config.get(key, value)
            old_value = old_config.get(key)
            if old_value == final_value:
                continue
            label = _FORM_CONFIG_ATTRS[key]
            parts.append(
                f"{label} {_format_form_config_value(key, old_value)} → "
                f"{_format_form_config_value(key, final_value)}"
            )
    return parts


def _format_form_config_value(key: str, value: Any) -> str:
    if value is None or value == "":
        return "未设置"
    mapped = _FORM_CONFIG_VALUE_LABELS.get(key, {})
    return str(mapped.get(str(value), _format(value)))


def _find_node(nodes: list[dict[str, Any]], node_id: object) -> dict[str, Any] | None:
    return next((node for node in nodes if node.get("id") == node_id), None)


def _is_non_field_widget(widget: dict[str, Any]) -> bool:
    widget_type = str(widget.get("type") or "").lower()
    return bool(widget_type) and widget_type not in FIELD_TYPES


def _form_widgets_unit(widgets: list[dict[str, Any]]) -> str:
    """混入展示/布局组件时按“组件”统计；缺类型的旧基线仍按字段处理。"""
    if any(_is_non_field_widget(widget) for widget in widgets):
        return "个组件"
    return "个字段"


def _form_group_unit(
    action: str,
    group: list[dict[str, Any]],
    old_widgets: list[dict[str, Any]],
    result: dict[str, Any],
) -> str:
    if action == "add":
        widgets = [op.get("widget") or {} for op in group]
    else:
        final_widgets = result.get("widgetList") or []
        widgets = []
        for op in group:
            widget_name = str(op.get("widget_name") or "")
            widget = find_widget(final_widgets, widget_name) or find_widget(
                old_widgets, widget_name
            )
            if widget:
                widgets.append(widget)
    return _form_widgets_unit(widgets)


def _widget_type_label(widget: dict[str, Any]) -> str:
    return _WIDGET_TYPE_LABELS.get(str(widget.get("type") or "").lower(), "新字段")


def _widget_label(widget: dict[str, Any]) -> str:
    widget_type = str(widget.get("type") or "").lower()
    options = widget.get("options") or {}
    label = str(options.get("label") or "").strip()
    if widget_type == "static-text":
        content = str(options.get("textContent") or "").strip()
        return f"说明文字「{_truncate_text(content, 18)}」" if content else "说明文字"
    if widget_type == "divider":
        return f"分隔线「{label}」" if label else "分隔线"
    if widget_type == "button":
        if not label:
            return "按钮"
        return label if label.endswith("按钮") else f"{label}按钮"
    if widget_type == "tab":
        titles = []
        for pane in widget.get("tabs") or []:
            if not isinstance(pane, dict):
                continue
            pane_options = pane.get("options") or {}
            title = str(
                pane_options.get("label")
                or pane.get("label")
                or pane.get("title")
                or ""
            ).strip()
            if title:
                titles.append(title)
        return f"标签页「{'、'.join(titles)}」" if titles else "标签页"
    if widget_type in {"grid", "table"}:
        return _widget_type_label(widget)
    return label or str(options.get("name") or _widget_type_label(widget))


def _widget_summary(widget: dict[str, Any]) -> str:
    label = _widget_label(widget)
    options = widget.get("options") or {}
    details: list[str] = []
    if options.get("required"):
        details.append("必填")
    if options.get("defaultValue") not in (None, ""):
        details.append("有默认值")
    if options.get("optionItems"):
        details.append(f"{len(options['optionItems'])}个选项")
    return f"{label}（{'、'.join(details)}）" if details else label


def _widget_display(old_widgets: list[dict[str, Any]], widget_name: object) -> str:
    """优先显示组件标题（用户看得懂的），取不到才退回内部字段名。"""
    widget = find_widget(old_widgets, str(widget_name or ""))
    if widget:
        return _widget_label(widget)
    return str(widget_name or "?")


def _node_label(nodes: list[dict[str, Any]], node_id: object) -> str:
    node = _find_node(nodes, node_id)
    return str((node or {}).get("name") or node_id or "?")


def _node_config_summary(node: dict[str, Any]) -> str:
    """以短摘要展示节点配置，避免把完整 JSON 堆进预览。"""
    label = str(node.get("name") or node.get("id") or "新节点")
    parts: list[str] = []
    if str(node.get("form_key") or "").startswith("__pending_form_"):
        parts.append("保存时绑定表单")
    elif node.get("form_key"):
        parts.append("已绑定表单")
    if node.get("assignee"):
        parts.append("审批人")
    if node.get("candidate_groups") or node.get("candidate_users"):
        parts.append("候选审批人")
    if node.get("multi_instance"):
        parts.append("多实例")
    if node.get("task_listeners"):
        parts.append(f"任务监听器{len(node['task_listeners'])}个")
    if node.get("execution_listeners"):
        parts.append(f"执行监听器{len(node['execution_listeners'])}个")
    if node.get("priority") is not None or node.get("due_date"):
        parts.append("时限配置")
    if node.get("extension_properties"):
        parts.append("扩展属性")
    return f"{label}（{'、'.join(parts)}）" if parts else label


def _edge_label(edge: dict[str, Any]) -> str:
    name = edge.get("name")
    if name:
        return str(name)
    source = edge.get("source") or edge.get("sourceRef") or "?"
    target = edge.get("target") or edge.get("targetRef") or "?"
    return f"{source} → {target}"


_VALUE_MAX_LENGTH = 80
_LIST_DISPLAY_LIMIT = 6


def _truncate_text(text: str, limit: int = _VALUE_MAX_LENGTH) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _compact_join(labels: list[str], limit: int = _LIST_DISPLAY_LIMIT) -> str:
    if not labels:
        return "无"
    if len(labels) <= limit:
        return "、".join(labels)
    return "、".join(labels[:limit]) + f" 等{len(labels)}项"


def _option_label(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("label") or item.get("name") or item.get("value") or "选项")
    return str(item)


def _option_key(item: Any, index: int) -> str:
    if isinstance(item, dict):
        value = item.get("value")
        if value not in (None, ""):
            return str(value)
        label = item.get("label") or item.get("name")
        if label not in (None, ""):
            return str(label)
    return f"index:{index}:{item}"


def _option_items_change_text(before: Any, after: Any) -> str:
    """选项列表只展示实际增删改的标签，避免把整组对象铺进预览。"""
    old_items = before if isinstance(before, list) else []
    new_items = after if isinstance(after, list) else []
    old_map = {
        _option_key(item, index): _option_label(item)
        for index, item in enumerate(old_items)
    }
    new_map = {
        _option_key(item, index): _option_label(item)
        for index, item in enumerate(new_items)
    }
    added = [label for key, label in new_map.items() if key not in old_map]
    removed = [label for key, label in old_map.items() if key not in new_map]
    renamed = [
        f"{old_map[key]}→{label}"
        for key, label in new_map.items()
        if key in old_map and old_map[key] != label
    ]
    parts: list[str] = []
    if added:
        parts.append(f"新增 {_compact_join(added)}")
    if removed:
        parts.append(f"删除 {_compact_join(removed)}")
    if renamed:
        parts.append(f"修改 {_compact_join(renamed)}")
    if not parts and old_map.keys() == new_map.keys():
        return "调整顺序"
    return "，".join(parts) if parts else "已更新"


def _format(value: Any) -> str:
    if value is None or value == "":
        return "未设置"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, list):
        labels = [_format_list_item(item) for item in value]
        return _compact_join(labels)
    if isinstance(value, dict):
        return _truncate_text(json.dumps(value, ensure_ascii=False, default=str))
    return _truncate_text(str(value))


def _format_list_item(item: Any) -> str:
    if isinstance(item, dict):
        if item.get("label") not in (None, ""):
            return str(item["label"])
        return _truncate_text(json.dumps(item, ensure_ascii=False, default=str), 30)
    return _truncate_text(str(item), 30)


__all__ = ["build_change_report"]
