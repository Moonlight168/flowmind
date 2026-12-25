"""Convert validated design state into the public response contract."""

import re
from copy import deepcopy

from app.core.exceptions import ErrorCode
from app.design.change_report import WIDGET_ATTRS, build_change_report
from app.design.error_messages import build_validation_error_message
from app.design.form.vform3_transformer import transform_to_vform3
from app.design.validators.flow.bpmn_xml import build_category, materialize_bpmn
from app.graph.nodes.base import node_handler
from app.graph.state import AppState
from app.infra.logger import logger


@node_handler("format")
def finalize_node(state: AppState) -> AppState:
    """Return only validated previews; failed candidates never leave the service."""
    intent = state.get("intent", "clarification")
    design_output = state.get("design_output") or {}

    if intent == "clarification":
        final_output = _needs_input(design_output)
    elif intent == "error":
        final_output = _error(design_output)
    elif intent == "success":
        review = design_output.get("review", {})
        if not review.get("passed", True):
            final_output = _error(
                design_output,
                error_type=ErrorCode.VALIDATION_FAILED.value,
                message=build_validation_error_message(review.get("errors") or []),
            )
        else:
            form_data = _format_validated_artifact(state, design_output)
            operations = design_output.get("operations", [])
            design_type = state.get("design_type", "")
            mode = state.get("mode", "design")
            summary = ""
            details: list[dict[str, str]] = []
            # 分类与流程基本信息只改几个文本字段，前端沿用原有的字段 diff 呈现；
            # 表单与流程模型用后端的变更摘要 + 明细分组
            if (design_type, mode) in _SUMMARY_ENTITIES:
                report_operations = operations
                report_form_data = form_data
                report_forms = state.get("available_forms") or []
                if design_type == "flow_design" and design_output.get("new_forms"):
                    report_operations, report_form_data, report_forms = (
                        _with_pending_form_bindings(
                            operations,
                            form_data,
                            report_forms,
                            design_output["new_forms"],
                        )
                    )
                summary, details = build_change_report(
                    design_type,
                    report_operations,
                    state.get("current_form_data") or {},
                    report_form_data,
                    report_forms,
                )
            if summary in ("未修改字段", "未修改节点"):
                entity = "表单" if design_type == "form_design" else "流程"
                final_output = {
                    "status": "needs_input",
                    "intent": "success",
                    "message": f"当前{entity}配置没有变化，请说明要改成什么。",
                    "operations": [],
                    "operation_count": 0,
                    "validation": review,
                }
                state["design_output"] = final_output
                return state
            final_output = {
                "status": "ready",
                "intent": "success",
                "form_data": form_data,
                "message": _success_message(
                    design_type, mode, form_data, summary, details
                )
                + _manual_hint_text(review),
                "operations": operations,
                "operation_count": design_output.get("operation_count", 0),
                "validation": review,
            }
            if summary:
                final_output["change_details"] = details
            # 需要前端在「应用变更」时一并创建的依赖实体（表单占位 / 分类）。
            # 只有流程设计才有这种依赖：分类窗口的 category_name 是被设计的实体本身，
            # 照搬过去会让每次分类编辑（含更新）都显示「将创建流程分类」，
            # 前端还会在应用时抢先建库，用户保存时再建一次就重复了。
            pending = (
                {
                    key: design_output[key]
                    for key in ("category_name",)
                    if design_output.get(key)
                }
                if design_type == "flow_design"
                else {}
            )
            if design_type == "flow_design" and design_output.get("new_forms"):
                pending["forms"] = design_output["new_forms"]
            if pending:
                final_output["pending_entities"] = pending
    else:
        final_output = _error(design_output, message="未知状态")

    logger.info(
        "[format] response status=%s, operations=%s, validation_passed=%s",
        final_output["status"],
        final_output.get("operation_count", 0),
        final_output.get("validation", {}).get("passed"),
    )
    state["design_output"] = final_output
    return state


def _with_pending_form_bindings(
    operations: list[dict],
    form_data: dict,
    available_forms: list[dict],
    drafts: list[dict],
) -> tuple[list[dict], dict, list[dict]]:
    """把待创建表单投影到仅用于展示的 diff，不污染真实设计操作。"""
    report_operations = deepcopy(operations)
    report_form_data = deepcopy(form_data)
    report_forms = deepcopy(available_forms)
    result_nodes = {
        str(node.get("id")): node for node in report_form_data.get("nodes") or []
    }

    for index, draft in enumerate(drafts):
        form_name = str(draft.get("form_name") or "待创建表单")
        preview_key = f"__pending_form_{index}"
        report_forms.append({"formKey": preview_key, "formName": form_name})
        for raw_node_id in draft.get("node_ids") or []:
            node_id = str(raw_node_id)
            if node_id in result_nodes:
                result_nodes[node_id]["form_key"] = preview_key

            matched = False
            for operation in report_operations:
                op = operation.get("op")
                if (
                    op == "add_node"
                    and str((operation.get("node") or {}).get("id")) == node_id
                ):
                    operation.setdefault("node", {})["form_key"] = preview_key
                    matched = True
                    break
                if op == "update_node" and str(operation.get("node_id")) == node_id:
                    operation.setdefault("changes", {})["form_key"] = preview_key
                    matched = True
                    break
            if not matched and not any(
                operation.get("op") == "replace_graph"
                for operation in report_operations
            ):
                report_operations.append(
                    {
                        "op": "update_node",
                        "node_id": node_id,
                        "changes": {"form_key": preview_key},
                    }
                )

    return report_operations, report_form_data, report_forms


def _needs_input(design_output: dict) -> dict:
    return {
        "status": "needs_input",
        "intent": "clarification",
        "form_data": None,
        "message": design_output.get("message") or "请明确您的需求",
        "kind": design_output.get("kind"),
        "target": design_output.get("target"),
        "choices": design_output.get("choices", []),
    }


def _error(
    design_output: dict,
    *,
    error_type: str | None = None,
    message: str | None = None,
) -> dict:
    return {
        "status": "error",
        "intent": "error",
        "form_data": None,
        "message": message or design_output.get("message") or "系统错误，请重试",
        "error_type": error_type
        or design_output.get("error_type", ErrorCode.UNKNOWN.value),
        "retryable": design_output.get("retryable", True),
        "validation": design_output.get("review", {}),
        "operation_count": design_output.get("operation_count", 0),
    }


def _format_validated_artifact(state: AppState, result: dict) -> dict:
    design_type = state.get("design_type", "")
    mode = state.get("mode", "design")
    current = dict(state.get("current_form_data") or {})

    if design_type == "category_design":
        return {
            "category_name": result.get("category_name", ""),
            "code": result.get("code", ""),
            "remark": result.get("remark", ""),
        }
    if design_type == "form_design":
        return result.get("vform3") or transform_to_vform3(result, current)
    if design_type != "flow_design":
        raise ValueError(f"不支持的设计类型: {design_type}")
    if mode == "basic":
        return {
            **current,
            "flow_name": result.get("flow_name", ""),
            "code": result.get("code", ""),
            "description": result.get("description", ""),
            # 基线兜底：模型未给 flow_key 时保留模型标识（前端字段为驼峰 modelKey）
            "flow_key": result.get("flow_key")
            or current.get("flow_key")
            or current.get("modelKey"),
        }

    nodes, edges = result.get("nodes", []), result.get("edges", [])
    current.pop("new_forms", None)
    category = build_category(result, current)
    bpmn_xml = result.get("bpmn_xml")
    if not bpmn_xml:
        bpmn_xml = materialize_bpmn(result, current, category)
    return {**current, "nodes": nodes, "edges": edges, "bpmn_xml": bpmn_xml}


def _display_name(value: object) -> str:
    """名称缺失时给占位文案：dict.get 的默认值对空串不生效，会渲染成【】。"""
    text = str(value or "").strip()
    return text or "未命名"


#: 需要"变更摘要"的设计场景 → (实体名, 名称字段候选)
#: 分类与流程基本信息只改几个文本字段，沿用原有的简单文案
_SUMMARY_ENTITIES: dict[tuple[str, str], tuple[str, tuple[str, ...]]] = {
    ("form_design", "design"): ("表单", ("form_name", "formName")),
    ("flow_design", "design"): ("流程", ("flow_name", "modelName")),
}


def _manual_hint_text(review: dict) -> str:
    """把 AI 不支持生成的属性转成可操作的手动设置提示。"""
    hints = review.get("manual_hints") or []
    if not hints:
        return ""
    lines = [
        f"- {hint.get('field') or '组件'} 的 {hint.get('prop')}：请在「{hint.get('where')}」手动设置"
        for hint in hints
    ]
    return "\n\n以下属性不支持 AI 生成，请在设计器中手动设置：\n" + "\n".join(lines)


_WIDGET_CHANGE_ATTR_RE = re.compile(
    r"、(?=(?:"
    + "|".join(
        re.escape(label)
        for label in sorted(set(WIDGET_ATTRS.values()), key=len, reverse=True)
    )
    + r")\s)"
)


def _truncate_summary_text(text: str, limit: int = 100) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _summarize_option_part(part: str) -> str:
    inner = part.removeprefix("选项").strip()
    summaries: list[str] = []
    for segment in re.split(r"[，,]", inner):
        match = re.match(r"(新增|删除|修改)\s*(.+)", segment.strip())
        if not match:
            continue
        action, raw_labels = match.groups()
        labels = [label.strip() for label in raw_labels.split("、") if label.strip()]
        if not labels:
            continue
        if len(labels) == 1:
            summaries.append(f"{action}选项「{labels[0]}」")
        else:
            summaries.append(f"{action} {len(labels)} 个选项")
    if summaries:
        return "，".join(summaries)
    return _truncate_summary_text(part, 36)


def _summarize_change_text(changes: str) -> str:
    """把字段改动压成一句人能扫读的摘要，完整标签列表留给详情展开。"""
    parts: list[str] = []
    for part in _WIDGET_CHANGE_ATTR_RE.split(changes):
        part = part.strip()
        if not part:
            continue
        if part.startswith("选项 "):
            parts.append(_summarize_option_part(part))
        else:
            parts.append(_truncate_summary_text(part, 36))
    return "、".join(parts) if parts else _truncate_summary_text(changes, 60)


def _detail_summary_lines(details: list[dict[str, str]]) -> list[str]:
    lines: list[str] = []
    for item in details:
        action = str(item.get("action") or "")
        label = str(item.get("label") or "").strip()
        detail = str(item.get("detail") or "").strip()
        if action == "update":
            rows = [
                segment.strip() for segment in detail.split("；") if segment.strip()
            ]
            for row in rows:
                if " · " in row:
                    title, changes = row.split(" · ", 1)
                    lines.append(
                        f"{title.strip()}：{_summarize_change_text(changes.strip())}"
                    )
                elif label and len(rows) == 1:
                    lines.append(f"{label}：{row}")
                else:
                    lines.append(row)
        elif detail:
            lines.append(f"{label}：{detail}" if label else detail)
        elif label:
            lines.append(label)
    lines = [_truncate_summary_text(line) for line in lines]
    if len(lines) > 5:
        extra = len(lines) - 5
        lines = [*lines[:5], f"另有 {extra} 项改动"]
    return lines


def _success_message(
    design_type: str,
    mode: str,
    form_data: dict,
    summary: str,
    details: list[dict[str, str]] | None = None,
) -> str:
    if design_type == "category_design":
        return (
            f"已生成分类【{_display_name(form_data.get('category_name'))}】的变更预览"
        )
    if design_type == "flow_design" and mode == "basic":
        return "已生成流程变更预览"
    entity, name_keys = _SUMMARY_ENTITIES.get(
        (design_type, mode), ("表单", ("form_name", "formName"))
    )
    name = next(
        (str(form_data.get(key)).strip() for key in name_keys if form_data.get(key)),
        "",
    )
    prefix = f"{entity}「{name}」" if name else entity
    if not summary:
        return f"{prefix}已更新"
    if summary == "未修改字段":
        return f"{prefix}没有检测到需要应用的改动。"
    lines = _detail_summary_lines(details or [])
    if lines:
        return f"{prefix}已更新：\n" + "\n".join(f"- {line}" for line in lines)
    return f"{prefix}已更新：{summary}。"
