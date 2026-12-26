"""
FlowMind 智能审批服务 - 设计生成节点

本模块实现设计工作流的 ReAct Agent 节点，负责：
1. 从 state["messages"] 提取对话历史
2. 调用 LLM 生成内容
3. 根据结果设置 intent (clarification/success)
4. 将 AI 回复追加到 messages
"""

import re
from itertools import pairwise

from langchain_core.messages import AIMessage, HumanMessage

from app.core.auth_context import get_current_user
from app.core.exceptions import ErrorCode
from app.design.generation import run_react_agent
from app.design.history import compress_history
from app.design.intent import Intent, discriminate_intent, is_retry_command
from app.design.operations import apply_design_operations
from app.design.validators.category import (
    apply_explicit_category_fields,
    missing_category_info_message,
)
from app.design.validators.flow.graph import (
    missing_node_request_message,
    unsupported_flow_automation_message,
    unsupported_flow_boundary_removal_message,
    unsupported_flow_metadata_message,
)
from app.design.validators.form.field import (
    ambiguous_add_field_message,
    explicit_form_rename,
    is_form_rename_only,
    missing_field_request_message,
    unsupported_form_property_message,
    unsupported_form_script_message,
)
from app.graph.nodes.base import node_handler
from app.graph.state import AppState
from app.infra.logger import logger


@node_handler("design")
def generate_node(state: AppState) -> AppState:
    """执行意图识别、历史压缩与 ReAct 结构化生成。"""
    design_type = state.get("design_type", "")
    # 用户原始输入：取最后一条 HumanMessage（重试时最后一条是 feedback AIMessage，不能取 messages[-1]）
    messages = state.get("messages")
    user_input = ""
    for msg in reversed(messages or []):
        if isinstance(msg, HumanMessage):
            user_input = msg.content or ""
            break
    current_form_data = state.get("current_form_data", {})

    if not design_type:
        state["intent"] = "clarification"
        state["design_output"] = {"message": "请告诉我您想设计什么？"}
        return state

    if not user_input:
        state["intent"] = "clarification"
        state["design_output"] = {"message": "请明确您的需求"}
        return state

    if design_type == "category_design":
        clarification = missing_category_info_message(user_input, current_form_data)
        if clarification:
            state["intent"] = "clarification"
            state["design_output"] = {
                "intent": "clarification",
                "message": clarification,
            }
            state["messages"].append(AIMessage(content=clarification))
            return state

    if design_type == "form_design":
        clarification = (
            unsupported_form_script_message(user_input)
            or unsupported_form_property_message(user_input, skip_if_mixed=True)
            or ambiguous_add_field_message(user_input)
            or missing_field_request_message(user_input, current_form_data)
        )
        if clarification:
            state["intent"] = "clarification"
            state["design_output"] = {
                "intent": "clarification",
                "message": clarification,
            }
            state["messages"].append(AIMessage(content=clarification))
            return state

    if design_type == "flow_design" and state.get("mode", "design") == "design":
        clarification = (
            unsupported_flow_automation_message(user_input)
            or unsupported_flow_boundary_removal_message(user_input)
            or unsupported_flow_metadata_message(user_input)
            or missing_node_request_message(user_input, current_form_data)
        )
        if clarification:
            state["intent"] = "clarification"
            state["design_output"] = {
                "intent": "clarification",
                "message": clarification,
            }
            state["messages"].append(AIMessage(content=clarification))
            return state

    # 构建对话历史（从 messages 提取）
    history_messages = state.get("messages", [])
    history_count = state.get("history_count")
    if history_count is not None and 0 <= history_count < len(history_messages):
        # 回退场景：只保留回退点之前的历史 + 本次新输入
        history_messages = [*history_messages[:history_count], history_messages[-1]]
    conversation_history = []
    for msg in history_messages:
        if isinstance(msg, HumanMessage):
            conversation_history.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            conversation_history.append({"role": "assistant", "content": msg.content})
    previous_history = conversation_history[:-1] if conversation_history else []

    # 阶段1：意图判别（clarification/rollback 提前分流，不调生成）
    intent = None
    if not state.get("review_retry_count") and not state.get("leave_demo_assignee"):
        if is_retry_command(user_input) and any(
            item.get("role") == "user" for item in previous_history
        ):
            # 明确的“重试”指令直接沿用上一轮需求，不让意图模型反问指什么
            intent = Intent(kind="design")
        else:
            intent = discriminate_intent(
                user_input,
                design_type=design_type,
                baseline_summary=_baseline_summary(current_form_data, design_type),
                conversation_history=previous_history[-6:],
            )
    if intent and intent.kind == "clarification":
        msg = intent.message or "请更具体地描述您的需求"
        state["intent"] = "clarification"
        state["design_output"] = {
            "intent": "clarification",
            "message": msg,
            "choices": intent.choices,
        }
        state["messages"].append(AIMessage(content=msg))
        return state
    if intent and intent.kind == "rollback":
        state["intent"] = "clarification"  # 走 format 跳过 review
        state["design_output"] = {
            "intent": "clarification",
            "kind": "rollback",
            "target": intent.target or "start",
            "message": "已回到指定版本",
        }
        state["messages"].append(AIMessage(content="已回到指定版本"))
        return state

    mode = state.get("mode", "design")

    # 前置压缩：消息过多时裁剪/摘要，再喂给 LLM
    conversation_history = compress_history(conversation_history)

    result = _generate_design_result(
        design_type,
        current_form_data,
        conversation_history,
        mode,
        bool(state.get("allow_full_replace")),
        user_input=user_input,
    )
    if (demo_assignee := state.get("leave_demo_assignee")) and "operations" in result:
        _apply_demo_assignee(result, demo_assignee)
    if design_type == "category_design" and "operations" in result:
        apply_explicit_category_fields(result, user_input)

    logger.debug(f"[design] LLM 返回: {str(result)[:200]}")

    # 解析结果，设置 intent
    if result.get("intent") == "clarification":
        state["intent"] = "clarification"
        state["design_output"] = result
        ai_message = result.get("message", "请明确您的需求")
    elif result.get("intent") == "error":
        state["intent"] = "error"
        state["design_output"] = result
        ai_message = result.get("message", "AI 服务暂时异常")
    else:
        state["intent"] = "success"
        state["design_output"] = result
        operation_count = result.get("operation_count", 0)
        ai_message = f"已生成 {operation_count} 项变更，正在校验…"

    # 将 AI 回复追加到 messages
    state["messages"].append(AIMessage(content=ai_message))

    return state


def _apply_demo_assignee(result: dict, assignee: str) -> None:
    """仅对空白演示绑定当前用户，确保预览操作与导出的 BPMN 一致。"""
    updates = []
    changes = {
        "assignee": assignee,
        "candidate_users": [],
        "candidate_groups": [],
        "data_type": "USERS",
    }
    for node in result.get("nodes") or []:
        if node.get("type", "").upper() == "USER_TASK":
            node.update(changes)
            updates.append(
                {"op": "update_node", "node_id": node["id"], "changes": changes}
            )
    result["operations"] = [*result["operations"], *updates]
    result["operation_count"] = len(result["operations"])


def _generate_design_result(
    design_type: str,
    current_form_data: dict,
    conversation_history: list[dict],
    mode: str,
    allow_full_replace: bool = False,
    *,
    user_input: str = "",
) -> dict:
    for attempt in range(2):
        result = run_react_agent(
            design_type=design_type,
            messages=conversation_history,
            current_form_data=current_form_data,
            task_name=design_type,
            mode=mode,
            allow_full_replace=allow_full_replace
            or (
                design_type == "flow_design"
                and mode == "design"
                and not current_form_data.get("nodes")
                and not current_form_data.get("edges")
            ),
        )
        if "operations" not in result:
            return result
        result = _normalize_generated_operations(
            result, design_type, current_form_data, mode, user_input
        )
        if result.get("intent") == "clarification":
            return result
        try:
            return _materialize_result(
                result,
                design_type,
                current_form_data,
                mode,
                allow_full_replace=allow_full_replace,
            )
        except ValueError as exc:
            logger.warning("[design] operation application failed: %s", exc)
            if attempt == 0:
                conversation_history.append(_operation_retry_feedback(exc))
    operations = result.get("operations") or []
    return _invalid_operation_result(operations)


_CURRENT_USER_ALIASES = {
    "当前登录账号",
    "当前登录用户",
    "当前用户",
    "我自己",
    "本人",
}
_FIRST_POSITION_RE = re.compile(r"最前|第一|开头|首位|最上面")


def _normalize_generated_operations(
    result: dict,
    design_type: str,
    current_form_data: dict,
    mode: str,
    user_input: str,
) -> dict:
    """在应用操作前做确定性归一，避免模型漏填字段或误改无关配置。"""
    operations = result.get("operations") or []
    if design_type == "form_design":
        form_name = explicit_form_rename(user_input)
        if form_name:
            result["form_name"] = form_name
            if is_form_rename_only(user_input):
                operations = []
        operations = [
            operation
            for operation in operations
            if not (
                isinstance(operation, dict)
                and operation.get("op") == "update_form_config"
                and not (operation.get("changes") or {})
            )
        ]
        if not is_form_rename_only(user_input):
            _anchor_first_position_moves(operations, current_form_data, user_input)
        if not operations and not str(result.get("form_name") or "").strip():
            unsupported = unsupported_form_property_message(user_input)
            if unsupported:
                return {"intent": "clarification", "message": unsupported}
            return {
                "intent": "clarification",
                "message": (
                    "没有识别到可以应用的修改。请说明要改哪个字段、改成什么，"
                    "例如「把请假天数设为必填」。"
                ),
            }
    elif design_type == "flow_design" and mode == "design":
        operations = [
            operation
            for operation in operations
            if not (
                isinstance(operation, dict)
                and operation.get("op") == "update_node"
                and not (operation.get("changes") or {})
            )
        ]
        _apply_current_user_alias(operations)
        if not operations:
            return {
                "intent": "clarification",
                "message": (
                    "没有识别到可以应用的流程修改。请说明要调整的节点、连线或办理人，"
                    "例如「把测试影响评估的审批人改为周明轩」。"
                ),
            }
    result["operations"] = operations
    return result


def _anchor_first_position_moves(
    operations: list[dict], current_form_data: dict, user_input: str
) -> None:
    if not _FIRST_POSITION_RE.search(user_input or ""):
        return
    widgets = current_form_data.get("widgetList") or []
    if not widgets or not isinstance(widgets[0], dict):
        return
    first_name = str((widgets[0].get("options") or {}).get("name") or "").strip()
    if not first_name:
        return
    for operation in operations:
        if (
            isinstance(operation, dict)
            and operation.get("op") == "move_widget"
            and not operation.get("after_name")
            and not operation.get("before_name")
        ):
            operation["before_name"] = first_name


def _apply_current_user_alias(operations: list[dict]) -> None:
    current_user = get_current_user()
    if current_user is None or not current_user.user_id:
        return
    user_id = str(current_user.user_id)

    def replace_assignee(target: dict) -> None:
        assignee = str(target.get("assignee") or "").strip()
        if assignee in _CURRENT_USER_ALIASES:
            target["assignee"] = user_id

    for operation in operations:
        if not isinstance(operation, dict):
            continue
        op = operation.get("op")
        if op == "update_node" and isinstance(operation.get("changes"), dict):
            replace_assignee(operation["changes"])
        elif op == "add_node" and isinstance(operation.get("node"), dict):
            replace_assignee(operation["node"])
        elif op == "replace_graph":
            for node in operation.get("nodes") or []:
                if isinstance(node, dict):
                    replace_assignee(node)


def _complete_empty_flow_result(
    result: dict,
    design_type: str,
    current_form_data: dict,
    mode: str,
) -> dict:
    """Turn a misplaced empty-flow insertion into a minimal complete graph."""
    return result
    if design_type != "flow_design" or mode != "design":
        return result
    if current_form_data.get("nodes") or current_form_data.get("edges"):
        return result
    operations = result.get("operations") or []
    if not operations or any(
        operation.get("op") != "add_node" for operation in operations
    ):
        return result
    if not any(operation.get("after_id") for operation in operations):
        return result

    nodes = [dict(operation.get("node") or {}) for operation in operations]
    if any(not node.get("id") for node in nodes):
        return result
    if any(
        str(node.get("type") or "").upper() in {"START_EVENT", "END_EVENT"}
        for node in nodes
    ):
        return result

    node_ids = {str(node["id"]) for node in nodes}
    start_id = "start" if "start" not in node_ids else "start_event"
    end_id = "end" if "end" not in node_ids else "end_event"
    complete_nodes = [
        {"id": start_id, "type": "START_EVENT", "name": "开始"},
        *nodes,
        {"id": end_id, "type": "END_EVENT", "name": "结束"},
    ]
    complete_edges = [
        {"source": source["id"], "target": target["id"]}
        for source, target in pairwise(complete_nodes)
    ]
    return {
        **result,
        "operations": [
            {
                "op": "replace_graph",
                "nodes": complete_nodes,
                "edges": complete_edges,
            }
        ],
    }


def _invalid_operation_result(operations: list[dict]) -> dict:
    return {
        "intent": "error",
        "message": "生成的变更无法应用，请明确要修改的节点或字段后重试",
        "error_type": ErrorCode.INVALID_OPERATION.value,
        "retryable": True,
        "operation_count": len(operations),
    }


def _materialize_result(
    result: dict,
    design_type: str,
    current_form_data: dict,
    mode: str,
    *,
    allow_full_replace: bool = False,
) -> dict:
    operations = result["operations"]
    materialized = apply_design_operations(
        design_type, current_form_data, operations, mode=mode
    )
    logger.info(
        "[design] operations applied, type=%s, mode=%s, count=%s",
        design_type,
        mode,
        len(operations),
    )
    payload = {
        **materialized,
        "operations": operations,
        "operation_count": len(operations),
    }
    # 依赖实体缺失时模型给出的建议名，透传给前端在应用变更时创建
    for key in ("category_name",):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            payload[key] = value.strip()
    if result.get("new_forms"):
        node_ids = {
            str(node.get("id"))
            for node in (payload.get("nodes") or [])
            if node.get("id")
        }
        bound_nodes: set[str] = set()
        for draft in result["new_forms"]:
            targets = {str(node_id) for node_id in (draft.get("node_ids") or [])}
            unknown = targets - node_ids
            if unknown:
                raise ValueError(
                    f"new form targets unknown nodes: {', '.join(sorted(unknown))}"
                )
            duplicate = targets & bound_nodes
            if duplicate:
                raise ValueError(
                    "multiple new forms target the same nodes: "
                    + ", ".join(sorted(duplicate))
                )
            bound_nodes.update(targets)
    if design_type == "flow_design" and mode == "design":
        pending_forms = _retain_form_drafts(
            current_form_data.get("new_forms") or [],
            payload,
            result.get("new_forms") or [],
        )
        if pending_forms:
            payload["new_forms"] = pending_forms
        else:
            payload.pop("new_forms", None)

    # 模型建议的表单名：新建表单时写入，已有名字的表单在用户明确要求改名时覆盖
    llm_form_name = result.get("form_name")
    if (
        isinstance(llm_form_name, str)
        and llm_form_name.strip()
        and (
            not str(payload.get("form_name") or "").strip()
            or design_type == "form_design"
        )
    ):
        name = llm_form_name.strip()
        payload["form_name"] = name
        if design_type == "form_design":
            payload["formName"] = name

    # 需要新建开始表单时先写占位 key，让 review 生成的 bpmn_xml 带上 formKey；
    # 前端创建表单后按占位替换成真实 key（AI 服务对业务后端只读，不在这里建）
    return payload


def _retain_form_drafts(
    previous: list[dict], payload: dict, new: list[dict]
) -> list[dict]:
    """追问保留未改绑的候选表单，删除或重新绑定的节点不再引用旧草案。"""
    operations = payload["operations"]
    if any(operation.get("op") == "replace_graph" for operation in operations):
        return new
    nodes = {str(node.get("id")) for node in payload.get("nodes") or []}
    overridden = {
        str(node_id) for draft in new for node_id in draft.get("node_ids") or []
    }
    overridden.update(
        str(operation.get("node_id"))
        for operation in operations
        if operation.get("op") == "update_node"
        and "form_key" in (operation.get("changes") or {})
    )
    remaining = nodes - overridden
    kept = []
    for draft in previous:
        targets = [
            node_id
            for node_id in draft.get("node_ids") or []
            if str(node_id) in remaining
        ]
        if targets:
            kept.append({**draft, "node_ids": targets})
    return [*kept, *new]


def _operation_retry_feedback(exc: ValueError) -> dict[str, str]:
    return {
        "role": "assistant",
        "content": (
            f"操作无法应用：{exc}。请只修正目标标识或操作参数，"
            "不要扩大用户要求的修改范围。"
        ),
    }


def _baseline_summary(current_form_data: dict, design_type: str) -> str:
    """生成基线摘要（供意图判别用），无基线返回空串"""
    if not current_form_data:
        return ""
    if design_type == "flow_design":
        nodes = current_form_data.get("nodes") or []
        return f"{len(nodes)} 个节点" if nodes else ""
    if design_type == "form_design":
        widgets = current_form_data.get("widgetList") or []
        return f"{len(widgets)} 个字段" if widgets else ""
    if design_type == "category_design":
        name = current_form_data.get("category_name")
        return f"分类 {name}" if name else ""
    return ""
