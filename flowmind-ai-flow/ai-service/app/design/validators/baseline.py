"""
FlowMind 智能流程设计服务 - 基线保留校验器

增量修改场景：拦截 LLM 静默删除/修改基线内容（用户未要求却删/改了）。
覆盖 flow（nodes+edges）与 form（widgetList）；只用于 flow_model / form 管线。
"""

import re

from app.design.form.widget_tree import iter_widgets
from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidatorContext,
)

# 用户指令中表示"删除"意图的关键词
DELETE_KEYWORDS = ("删", "去掉", "移除")

# 否定句式（"不要删除/请勿去掉"等）不算删除意图，否则会绕开基线保留保护
_NEGATED_DELETE_RE = re.compile(
    r"(?:不要|不用|无须|无需|请勿|先别|别|不能|不可以|不允许|禁止|切勿|别再)"
    r"\s*(?:把|将)?\s*(?:它|其|这些|该|这个)?\s*(?:删除|删掉|删去|去掉|移除)"
)


class BaselineValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        if context.design_type == "flow_design":
            return self._validate_flow(output, context)
        if context.design_type == "form_design":
            return self._validate_form(output, context)
        return ValidationResult.ok()

    def _has_delete_intent(self, context: ValidatorContext) -> bool:
        text = _NEGATED_DELETE_RE.sub("", context.user_input or "")
        return any(keyword in text for keyword in DELETE_KEYWORDS)

    def _validate_flow(
        self, output: dict, context: ValidatorContext
    ) -> ValidationResult:
        baseline_nodes = context.current_form_data.get("nodes") or []
        if not baseline_nodes:
            return ValidationResult.ok()
        baseline_ids = {n.get("id") for n in baseline_nodes if n.get("id")}
        output_ids = {n.get("id") for n in (output.get("nodes") or []) if n.get("id")}
        deleted = baseline_ids - output_ids
        if deleted and not self._has_delete_intent(context):
            return ValidationResult.from_errors(
                [
                    ValidationError(
                        "BASE_B001",
                        f"删除了基线节点 {sorted(deleted)}，但用户未要求删除",
                    )
                ]
            )
        baseline_edges = {
            (e.get("source"), e.get("target"))
            for e in (context.current_form_data.get("edges") or [])
        }
        output_edges = {
            (e.get("source"), e.get("target")) for e in (output.get("edges") or [])
        }
        deleted_edges = {
            edge
            for edge in baseline_edges - output_edges
            if not _is_valid_edge_split(edge, output)
        }
        if deleted_edges and not self._has_delete_intent(context):
            return ValidationResult.from_errors(
                [
                    ValidationError(
                        "BASE_B002",
                        f"删除了基线连线 {sorted(map(str, deleted_edges))}，但用户未要求删除",
                    )
                ]
            )
        baseline_by_id = {n.get("id"): n for n in baseline_nodes if n.get("id")}
        changed = []
        for out_node in output.get("nodes") or []:
            base = baseline_by_id.get(out_node.get("id"))
            if base is None:
                continue
            label = out_node.get("name") or out_node.get("id")
            if base.get("type") and base.get("type") != out_node.get("type"):
                changed.append(f"{label}:type")
            if base.get("form_key") and not out_node.get("form_key"):
                changed.append(f"{label}:form_key")
        if changed and not self._has_delete_intent(context):
            return ValidationResult.from_errors(
                [
                    ValidationError(
                        "BASE_B004",
                        f"修改了基线节点的结构字段 {changed}，用户未要求",
                    )
                ]
            )
        return ValidationResult.ok()

    def _validate_form(
        self, output: dict, context: ValidatorContext
    ) -> ValidationResult:
        baseline_widgets = context.current_form_data.get("widgetList") or []
        if not baseline_widgets:
            return ValidationResult.ok()
        deleted = _widget_names(baseline_widgets) - _widget_names(
            output.get("widgetList") or []
        )
        if deleted and not self._has_delete_intent(context):
            return ValidationResult.from_errors(
                [
                    ValidationError(
                        "BASE_B003",
                        f"删除了基线字段 {sorted(deleted)}，但用户未要求删除",
                    )
                ]
            )
        return ValidationResult.ok()


def _is_valid_edge_split(edge: tuple, output: dict) -> bool:
    output_edges = {
        (item.get("source"), item.get("target")) for item in output.get("edges") or []
    }
    for operation in output.get("operations") or []:
        node_id = (operation.get("node") or {}).get("id")
        if operation.get("op") != "add_node" or not node_id:
            continue
        splits_after = operation.get("after_id") == edge[0]
        splits_before = operation.get("before_id") == edge[1]
        if not (splits_after or splits_before):
            continue
        if (edge[0], node_id) in output_edges and (node_id, edge[1]) in output_edges:
            return True
    return False


def _widget_names(widgets: list[dict]) -> set[str]:
    names: set[str] = set()
    for widget in iter_widgets(widgets):
        name = (widget.get("options") or {}).get("name")
        if name:
            names.add(name)
    return names
