"""
FlowMind 智能流程设计服务 - 流程图校验器

在 JSON 层校验节点与连线结构（flow_design 设计模式专属），生成 BPMN 之前早失败。
合并原 NodeValidator 与 EdgeValidator：节点规则 NODE_N*，连线规则 EDGE_E*。
"""

import json
import re
from collections import deque

from app.design.bpmn.generator import user_task_assignee
from app.design.catalog.flow_nodes import GATEWAY_TYPES, NODE_TYPES
from app.design.catalog.flow_schema import validate_edge_fields, validate_node_fields
from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)

ALLOWED_NODE_TYPES = set(NODE_TYPES)
VIRTUAL_START = "start"
VIRTUAL_END = "end"
_CONDITION_FIELD_RE = re.compile(r"\$\{\s*([A-Za-z_][\w.]*)")
_UNSUPPORTED_AUTOMATION_RE = re.compile(
    r"(?:自动)?(?:发送|发)(?:邮件|短信)|"
    r"(?:邮件|短信).{0,8}(?:通知|提醒|发送)|"
    r"(?:脚本节点|脚本任务|执行脚本|运行脚本)|"
    r"自动发送.{0,6}(?:通知|消息)"
)
_UNSUPPORTED_AUTO_ACTION_RE = re.compile(
    r"自动(?:通过|审批|同意|驳回|转办|催办|提醒|抄送)|"
    r"(?:超时|到期|逾期|过期).{0,8}自动"
)
_BOUNDARY_REMOVE_RE = re.compile(
    r"(?:删除|删掉|去掉|移除|去除).{0,8}(?:开始节点|结束节点|开始事件|结束事件)|"
    r"(?:开始节点|结束节点|开始事件|结束事件).{0,8}(?:删除|删掉|去掉|移除|去除)"
)
_UNSUPPORTED_AUTOMATION_NAME_RE = re.compile(r"邮件|短信|脚本|发送通知|自动通知|发通知")
_FLOW_METADATA_TARGET_RE = re.compile(
    r"流程名称|流程名|模型名称|流程分类|模型分类|分类编码"
)
_FLOW_METADATA_VERB_RE = re.compile(
    r"改成|改为|改叫|修改|更改|调整|设置|设为|换成|换为|重命名|命名"
)
_NODE_ATTR_TARGET_RE = re.compile(
    r"(?:把|将|给|修改|更改|调整|改|设置|设为)\s*(?:节点\s*)?[「“\"']?"
    r"([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9_（）()]{0,30}?)"
    r"[」”\"']?\s*(?:节点)?\s*(?:的)?"
    r"(?:审批人|办理人|候选审批人|候选角色|候选用户|候选部门|表单|标题|名称|"
    r"优先级|到期策略|时限|多实例|任务监听器|执行监听器|扩展属性|分支条件|条件|配置)"
)
_NODE_QUOTED_TARGET_RE = re.compile(
    r"(?:节点|审批节点|任务节点)\s*[「“\"']([^」”\"'\s，,。的]{1,30})[」”\"']"
)
_NODE_QUOTED_ACTION_RE = re.compile(
    r"(?:修改|更改|调整|设置|删除|删掉|移除|去掉|把|将)\s*(?:节点\s*)?"
    r"[「“\"']([^」”\"'\s，,。的]{1,30})[」”\"']"
)
_NODE_DELETE_TARGET_RE = re.compile(
    r"(?:删除|删掉|移除|去掉)\s*(?:节点\s*)?[「“\"']?"
    r"([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9_（）()]{0,30}?)"
    r"[」”\"']?\s*(?:节点|审批节点|任务节点)"
)
_NODE_BEFORE_DELETE_RE = re.compile(
    r"(?:把|将)\s*(?:节点\s*)?[「“\"']?"
    r"([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9_（）()]{0,30}?)"
    r"[」”\"']?\s*(?:节点)?\s*(?:删除|删掉|移除|去掉)"
)
_GENERIC_NODE_TARGETS = {
    "节点",
    "审批节点",
    "任务节点",
    "该节点",
    "这个节点",
    "当前节点",
    "此节点",
    "所有节点",
    "全部节点",
    "每个节点",
    "某个节点",
    "新节点",
    "下一个节点",
    "上一个节点",
    "开始",
    "结束",
    "开始节点",
    "结束节点",
    "开始事件",
    "结束事件",
}


def missing_node_request_message(
    user_input: str, current_form_data: dict
) -> str | None:
    """用户要修改/删除当前流程不存在的节点时追问，避免模型改到其他节点。"""
    text = (user_input or "").strip()
    if not text:
        return None
    nodes = [
        node
        for node in (current_form_data.get("nodes") or [])
        if isinstance(node, dict)
    ]
    if not nodes:
        return None
    names = [
        str(node.get("name") or "").strip()
        for node in nodes
        if str(node.get("name") or "").strip()
    ]
    identifiers = {str(node.get("id") or "").strip() for node in nodes}
    for pattern in (
        _NODE_ATTR_TARGET_RE,
        _NODE_QUOTED_TARGET_RE,
        _NODE_QUOTED_ACTION_RE,
        _NODE_DELETE_TARGET_RE,
        _NODE_BEFORE_DELETE_RE,
    ):
        for match in pattern.finditer(text):
            target = match.group(1).strip()
            if not target or target in _GENERIC_NODE_TARGETS:
                continue
            if _node_target_exists(target, names, identifiers):
                continue
            current = "、".join(names[:10]) if names else "无"
            return (
                f"流程里没有找到「{target}」节点。当前节点有：{current}，"
                "请确认要调整哪个节点。"
            )
    return None


def _node_target_exists(target: str, names: list[str], identifiers: set[str]) -> bool:
    normalized = re.sub(r"\s+", "", target)
    if target in identifiers or normalized in identifiers:
        return True
    for name in names:
        compact = re.sub(r"\s+", "", name)
        if normalized == compact or normalized in compact or compact in normalized:
            return True
    return False


def unsupported_flow_automation_message(user_input: str) -> str | None:
    """邮件/短信/脚本/超时自动动作等能力当前流程引擎不落地，生成前直接说明。"""
    text = (user_input or "").strip()
    if not text:
        return None
    if _UNSUPPORTED_AUTO_ACTION_RE.search(text):
        return (
            "当前流程引擎只支持人工审批节点和网关，不支持超时自动通过、自动审批、"
            "自动提醒或自动催办。可以设置审批到期时间，但到期后仍需人工处理；"
            "请改为人工审批步骤。"
        )
    if not _UNSUPPORTED_AUTOMATION_RE.search(text):
        return None
    return (
        "当前流程引擎只支持人工审批节点和网关，不支持自动发送邮件、短信或执行脚本，"
        "不能生成这类节点。可以改为由人工节点处理通知，或先移除自动发送步骤。"
    )


def unsupported_flow_boundary_removal_message(user_input: str) -> str | None:
    """流程必须保留开始与结束节点，删除边界节点的请求在生成前直接拦截。"""
    if not _BOUNDARY_REMOVE_RE.search((user_input or "").strip()):
        return None
    return (
        "流程必须保留一个开始节点和一个结束节点，不能删除开始或结束节点。"
        "如果只是想调整中间步骤，请说明要删除或修改的审批/处理节点。"
    )


def unsupported_flow_metadata_message(user_input: str) -> str | None:
    """流程设计器只改节点与连线，不把名称/分类修改伪装成节点变更。"""
    text = (user_input or "").strip()
    if not text:
        return None
    if not (
        _FLOW_METADATA_TARGET_RE.search(text) and _FLOW_METADATA_VERB_RE.search(text)
    ):
        return None
    return (
        "流程设计器只能调整流程节点、连线和办理人，不能修改流程名称或流程分类。"
        "请在流程模型列表点「修改」调整名称/分类；如果还要改节点，请单独描述节点调整。"
    )


class FlowGraphValidator:
    """校验 nodes / edges 的结构、办理人、表单引用、网关分支与连通性。"""

    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        nodes = output.get("nodes", []) or []
        if not nodes:
            return ValidationResult.from_errors(
                [ValidationError("NODE_N001", "nodes 数组为空")]
            )
        errors: list[ValidationError] = []
        warnings: list[ValidationError] = []
        self._validate_nodes(output, context, errors, warnings)
        self._validate_edges(
            nodes,
            output.get("edges", []) or [],
            context,
            errors,
            warnings,
            output.get("new_forms") or [],
        )
        return ValidationResult.from_errors(errors + warnings)

    def _validate_nodes(
        self,
        output: dict,
        context: ValidatorContext,
        errors: list[ValidationError],
        warnings: list[ValidationError],
    ) -> None:
        nodes = output.get("nodes") or []
        edges = output.get("edges") or []
        seen_ids: set[str] = set()
        for node in nodes:
            self._check_node_basic(node, context, seen_ids, errors, warnings)
            self._check_node_assignee(node, context, errors)
        self._check_boundary_nodes(nodes, errors)
        self._check_forms_available(context, errors)
        for node in nodes:
            self._check_node_form(node, context, errors)
            self._check_gateway(node, edges, errors)

    def _check_node_basic(
        self,
        node: dict,
        context: ValidatorContext,
        seen_ids: set[str],
        errors: list[ValidationError],
        warnings: list[ValidationError],
    ) -> None:
        node_id = node.get("id")
        name = node.get("name", "")
        if not node.get("type") or not name:
            errors.append(
                ValidationError(
                    "NODE_N002",
                    f"节点缺少 type 或 name: {node_id or '<无id>'}",
                    element_id=node_id,
                )
            )
        unknown_fields = validate_node_fields(node)
        if unknown_fields:
            errors.append(
                ValidationError(
                    "NODE_N011",
                    f"节点 '{name or node_id}' 包含不支持的字段: {unknown_fields}",
                    element_id=node_id,
                )
            )
        self._check_candidate_groups(node, context, errors)
        if node_id:
            if node_id in seen_ids:
                errors.append(
                    ValidationError(
                        "NODE_N003", f"节点 id 重复: '{node_id}'", element_id=node_id
                    )
                )
            seen_ids.add(node_id)
        node_type = (node.get("type") or "").upper()
        if node_type and node_type not in ALLOWED_NODE_TYPES:
            errors.append(
                ValidationError(
                    "NODE_N007",
                    f"节点类型不在白名单内: '{node.get('type')}'",
                    element_id=node_id,
                )
            )
        if (
            node_type == "INTERMEDIATE_THROW_EVENT"
            and _UNSUPPORTED_AUTOMATION_NAME_RE.search(str(name))
        ):
            errors.append(
                ValidationError(
                    "NODE_N012",
                    f"当前流程引擎不支持自动发送邮件/短信或执行脚本，不能生成节点「{name}」",
                    element_id=node_id,
                )
            )
        if not name or not name.strip() or len(name) > 50:
            warnings.append(
                ValidationError(
                    "NODE_N008",
                    f"节点名称长度应为 1-50 且非空白: '{name}'",
                    severity=ValidationSeverity.WARNING,
                    element_id=node_id,
                )
            )

    def _check_candidate_groups(
        self, node: dict, context: ValidatorContext, errors: list[ValidationError]
    ) -> None:
        candidate_groups = _candidate_values(node.get("candidate_groups"))
        if not candidate_groups or not context.roles_lookup_complete:
            return
        available_role_keys = {
            f"ROLE{role.get('roleId')}"
            for role in context.available_roles
            if role.get("roleId") is not None
        }
        missing_groups = sorted(set(candidate_groups) - available_role_keys)
        if missing_groups:
            errors.append(
                ValidationError(
                    "NODE_N009",
                    f"节点 '{node.get('name')}' 引用了不存在的角色: {missing_groups}",
                    element_id=node.get("id"),
                )
            )

    def _check_boundary_nodes(
        self, nodes: list[dict], errors: list[ValidationError]
    ) -> None:
        types = {(node.get("type") or "").upper() for node in nodes}
        if "START_EVENT" not in types:
            errors.append(
                ValidationError("NODE_N013", "流程必须保留一个开始节点（START_EVENT）")
            )
        if "END_EVENT" not in types:
            errors.append(
                ValidationError("NODE_N014", "流程必须保留一个结束节点（END_EVENT）")
            )

    def _check_node_assignee(
        self,
        node: dict,
        context: ValidatorContext,
        errors: list[ValidationError],
    ) -> None:
        if (node.get("type") or "").upper() != "USER_TASK":
            return
        assignee = user_task_assignee(node)
        if assignee and not _is_valid_assignee(assignee):
            if _matches_baseline_assignee(node, context):
                return
            errors.append(
                ValidationError(
                    "NODE_N015",
                    f"审批节点 '{node.get('name')}' 的办理人 '{assignee}' 不是有效的用户 ID，"
                    "请提供数字用户 ID 或 ${initiator} 等流程变量表达式",
                    element_id=node.get("id"),
                )
            )
            return
        has_assignee = bool(assignee)
        if (
            has_assignee
            or _candidate_values(node.get("candidate_groups"))
            or _candidate_values(node.get("candidate_users"))
        ):
            return
        errors.append(
            ValidationError(
                "NODE_N004",
                f"审批节点 '{node.get('name')}' 缺少办理人，请指定审批人、候选用户或候选角色",
                element_id=node.get("id"),
            )
        )

    def _check_forms_available(
        self, context: ValidatorContext, errors: list[ValidationError]
    ) -> None:
        if (
            context.design_type == "flow_design"
            and context.mode == "design"
            and context.forms_lookup_complete
            and not context.available_forms
        ):
            errors.append(
                ValidationError(
                    "NODE_N010",
                    "当前系统还没有表单，请先创建表单后再生成流程",
                )
            )

    def _check_node_form(
        self, node: dict, context: ValidatorContext, errors: list[ValidationError]
    ) -> None:
        form_key = node.get("form_key", "")
        is_start = (node.get("type") or "").upper() == "START_EVENT"
        if is_start and not form_key:
            errors.append(
                ValidationError(
                    "NODE_N005",
                    "开始节点缺少 form_key，请调用 search_forms 选择表单",
                    element_id=node.get("id"),
                )
            )
        elif (
            form_key
            and context.forms_lookup_complete
            and not _form_key_exists(form_key, context.available_forms)
        ):
            errors.append(
                ValidationError(
                    "NODE_N005",
                    f"节点 '{node.get('name')}' 的 form_key '{form_key}' 不在可用表单列表中",
                    element_id=node.get("id"),
                )
            )

    def _check_gateway(
        self, node: dict, edges: list[dict], errors: list[ValidationError]
    ) -> None:
        if (node.get("type") or "").upper() not in GATEWAY_TYPES:
            return
        out_count = sum(1 for edge in edges if edge.get("source") == node.get("id"))
        in_count = sum(1 for edge in edges if edge.get("target") == node.get("id"))
        is_split = out_count >= 2
        is_merge = in_count >= 2 and out_count == 1
        if not (is_split or is_merge):
            errors.append(
                ValidationError(
                    "NODE_N006",
                    f"网关 '{node.get('name')}' 不是有效分支或汇聚"
                    f"（入边 {in_count} 条，出边 {out_count} 条）",
                    element_id=node.get("id"),
                )
            )

    def _validate_edges(
        self,
        nodes: list[dict],
        edges: list[dict],
        context: ValidatorContext,
        errors: list[ValidationError],
        warnings: list[ValidationError],
        new_forms: list[dict] | None = None,
    ) -> None:
        if not edges:
            return
        node_ids = {node.get("id") for node in nodes if node.get("id")}
        node_by_id = {node.get("id"): node for node in nodes if node.get("id")}
        valid_refs = node_ids | {VIRTUAL_START, VIRTUAL_END}
        gateway_ids = {
            node.get("id")
            for node in nodes
            if (node.get("type") or "").upper() in GATEWAY_TYPES
        }
        defaults_by_gateway: dict[str, int] = {}
        for edge in edges:
            self._check_edge_refs(edge, valid_refs, errors)
            self._check_edge_fields(edge, errors)
            self._check_gateway_edge(
                edge, gateway_ids, node_by_id, defaults_by_gateway, errors
            )
        for gateway_id, count in defaults_by_gateway.items():
            if count > 1:
                errors.append(
                    ValidationError(
                        "EDGE_E008",
                        f"排他网关 '{gateway_id}' 最多只能有一条默认分支",
                    )
                )
        self._check_conditions(nodes, edges, context, new_forms or [], errors)
        self._check_self_loops(edges, errors)
        self._check_start_out(nodes, edges, errors)
        self._check_reachability(nodes, edges, node_ids, warnings)

    def _check_edge_refs(
        self, edge: dict, valid_refs: set[str], errors: list[ValidationError]
    ) -> None:
        for field in ("source", "target"):
            ref = edge.get(field)
            if ref not in valid_refs:
                errors.append(
                    ValidationError(
                        "EDGE_E001", f"连线 {field} 引用不存在的节点: '{ref}'"
                    )
                )

    def _check_edge_fields(self, edge: dict, errors: list[ValidationError]) -> None:
        unknown_fields = validate_edge_fields(edge)
        if unknown_fields:
            errors.append(
                ValidationError(
                    "EDGE_E010",
                    f"连线 {edge.get('source')}->{edge.get('target')} 包含不支持的字段: "
                    f"{unknown_fields}",
                )
            )

    def _check_gateway_edge(
        self,
        edge: dict,
        gateway_ids: set[str],
        node_by_id: dict[str, dict],
        defaults_by_gateway: dict[str, int],
        errors: list[ValidationError],
    ) -> None:
        src = edge.get("source")
        if src not in gateway_ids:
            return
        src_type = (node_by_id.get(src, {}).get("type") or "").upper()
        is_default = bool(edge.get("is_default"))
        if is_default:
            defaults_by_gateway[src] = defaults_by_gateway.get(src, 0) + 1
        if (
            src_type == "EXCLUSIVE_GATEWAY"
            and not is_default
            and not edge.get("condition")
        ):
            errors.append(
                ValidationError(
                    "EDGE_E002", f"排他网关 '{src}' 的出边缺少 condition 表达式"
                )
            )
        elif src_type == "PARALLEL_GATEWAY" and (edge.get("condition") or is_default):
            errors.append(
                ValidationError(
                    "EDGE_E003",
                    f"并行网关 '{src}' 的出边不能有 condition（语义冲突）",
                )
            )

    def _check_conditions(
        self,
        nodes: list[dict],
        edges: list[dict],
        context: ValidatorContext,
        new_forms: list[dict],
        errors: list[ValidationError],
    ) -> None:
        if not context.forms_lookup_complete:
            return
        form_fields = _available_form_fields(
            _bound_forms(nodes, context.available_forms)
        ) | _available_form_fields(new_forms)
        for edge in edges:
            condition = edge.get("condition")
            if isinstance(condition, dict):
                if condition.get("field") not in form_fields:
                    errors.append(
                        ValidationError(
                            "EDGE_E009",
                            f"条件字段 '{condition.get('field')}' 不存在于已绑定表单"
                            f"或本次待创建表单中，可用字段: {sorted(form_fields)}",
                        )
                    )
            elif isinstance(condition, str):
                field = _first_condition_field(condition)
                if field and field not in form_fields:
                    errors.append(
                        ValidationError(
                            "EDGE_E009",
                            f"条件字段 '{field}' 不存在于已绑定表单或本次待创建表单中，"
                            f"可用字段: {sorted(form_fields)}",
                        )
                    )

    def _check_self_loops(
        self, edges: list[dict], errors: list[ValidationError]
    ) -> None:
        for edge in edges:
            source = edge.get("source")
            if source == edge.get("target") and source not in (
                VIRTUAL_START,
                VIRTUAL_END,
            ):
                errors.append(ValidationError("EDGE_E005", f"不允许自环: '{source}'"))

    def _check_start_out(
        self, nodes: list[dict], edges: list[dict], errors: list[ValidationError]
    ) -> None:
        start_ids = {
            node.get("id")
            for node in nodes
            if (node.get("type") or "").upper() == "START_EVENT"
        }
        start_out = [
            edge
            for edge in edges
            if edge.get("source") in (start_ids | {VIRTUAL_START})
        ]
        if len(start_out) > 1:
            errors.append(
                ValidationError(
                    "EDGE_E006",
                    f"START_EVENT 只能有 1 条出边，当前 {len(start_out)} 条",
                )
            )

    def _check_reachability(
        self,
        nodes: list[dict],
        edges: list[dict],
        node_ids: set[str],
        warnings: list[ValidationError],
    ) -> None:
        start_ids = {
            node.get("id")
            for node in nodes
            if (node.get("type") or "").upper() == "START_EVENT"
        }
        end_ids = {
            node.get("id")
            for node in nodes
            if (node.get("type") or "").upper() == "END_EVENT"
        }
        reachable = _reachable_from_start(edges, start_ids)
        for node_id in node_ids:
            if node_id not in reachable and node_id not in (start_ids | end_ids):
                warnings.append(
                    ValidationError(
                        "EDGE_E004",
                        f"节点 '{node_id}' 无法从 startEvent 到达",
                        severity=ValidationSeverity.WARNING,
                        element_id=node_id,
                    )
                )


def _is_valid_assignee(value: str) -> bool:
    text = value.strip()
    if re.fullmatch(r"\d+(?:\s*,\s*\d+)*", text):
        return True
    return text.startswith("${") and text.endswith("}") and len(text) > 3


def _matches_baseline_assignee(node: dict, context: ValidatorContext) -> bool:
    node_id = node.get("id")
    baseline_assignee = user_task_assignee(node)
    for baseline_node in context.current_form_data.get("nodes") or []:
        if isinstance(baseline_node, dict) and baseline_node.get("id") == node_id:
            return user_task_assignee(baseline_node) == baseline_assignee
    return False


def _candidate_values(value: object) -> set[str]:
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return set()
    return {
        candidate.strip()
        for candidate in value
        if isinstance(candidate, str) and candidate.strip()
    }


def _form_key_exists(form_key: str, available_forms: list[dict]) -> bool:
    """匹配后端可能返回的数字 ID、业务 key 和 Flowable key。"""
    expected = _normalize_form_key(form_key)
    for form in available_forms:
        identifiers = (
            form.get("formId"),
            form.get("id"),
            form.get("formKey"),
            form.get("form_key"),
        )
        if any(
            _normalize_form_key(value) == expected
            for value in identifiers
            if value is not None
        ):
            return True
    return False


def _normalize_form_key(value: object) -> str:
    normalized = str(value).strip()
    return normalized[4:] if normalized.startswith("key_") else normalized


def _first_condition_field(condition: str) -> str | None:
    """提取字符串条件（如 ${amount > 1000}）中引用的第一个表单字段。"""
    match = _CONDITION_FIELD_RE.search(condition)
    return match.group(1).split(".")[0] if match else None


def _reachable_from_start(edges: list[dict], start_ids: set[str]) -> set[str]:
    """从虚拟起点 'start' 及真实 START_EVENT 节点出发做 BFS。"""
    adj: dict[str, list[str]] = {}
    for edge in edges:
        adj.setdefault(edge.get("source"), []).append(edge.get("target"))
    visited: set[str] = set()
    queue: deque[str] = deque([VIRTUAL_START, *start_ids])
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        for neighbor in adj.get(node, []):
            if neighbor not in visited:
                queue.append(neighbor)
    return visited


def _available_form_fields(forms: list[dict]) -> set[str]:
    fields: set[str] = set()
    for form in forms or []:
        content = form.get("content") or form
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError:
                continue
        widgets = content.get("widgetList", []) if isinstance(content, dict) else []
        for widget in _walk_widgets(widgets):
            name = (widget.get("options") or {}).get("name")
            if name:
                fields.add(str(name))
    return fields


def _bound_forms(nodes: list[dict], forms: list[dict]) -> list[dict]:
    keys = {node.get("form_key") for node in nodes if node.get("form_key")}
    return [
        form for form in forms if any(_form_key_exists(key, [form]) for key in keys)
    ]


def _walk_widgets(widgets: list[dict]):
    for widget in widgets:
        yield widget
        yield from _walk_widgets(widget.get("widgetList") or [])
        for column in widget.get("cols") or []:
            yield from _walk_widgets(column.get("widgetList") or [])
        for tab in widget.get("tabs") or []:
            yield from _walk_widgets(tab.get("widgetList") or [])
        for row in widget.get("rows") or []:
            for cell in row.get("cols") or []:
                yield from _walk_widgets(cell.get("widgetList") or [])
