"""
FlowMind 智能审批服务 - 审查节点

职责：
1. 按 design_type + mode 选择校验 Pipeline，在 JSON 层校验 LLM 输出
2. 失败时注入错误反馈到 messages，并增加重试计数
3. 死循环检测（连续 2 次同 rule_id 集合 → intent=error）
4. BPMNXMLValidator 生成并缓存 bpmn_xml，供 format_node 复用
"""

import re

from langchain_core.messages import AIMessage, HumanMessage

from app.config.settings import settings
from app.core.auth_context import get_auth_token
from app.core.exceptions import ErrorCode
from app.design.design_specs import get_spec
from app.design.error_messages import build_validation_error_message
from app.design.validators import (
    ValidationError,
    ValidationResult,
    ValidatorContext,
    ValidatorPipeline,
    resolve_category_code,
)
from app.graph.nodes.base import node_handler
from app.graph.state import AppState
from app.infra.logger import logger
from app.integrations import (
    CategoryClient,
    FormClient,
    RoleClient,
    request_cache,
)
from app.prompts.loader import render_prompt


@node_handler("review")
def review_node(state: AppState) -> AppState:
    """审查节点：JSON 层结构校验"""
    design_type = state.get("design_type", "")
    design_output = state.get("design_output") or {}
    intent = state.get("intent", "")

    # 追问/错误场景跳过校验
    if intent in ("clarification", "error") or not design_type:
        design_output["review"] = {"passed": True, "errors": [], "suggestions": []}
        state["design_output"] = design_output
        return state

    context = _build_context(state)
    state["available_forms"] = context.available_forms
    ambiguous_form = _ambiguous_form_choice_message(context)
    if ambiguous_form:
        state["intent"] = "clarification"
        design_output["message"] = ambiguous_form
        design_output["kind"] = "clarification"
        design_output["review"] = {"passed": True, "errors": [], "suggestions": []}
        state["design_output"] = design_output
        state.setdefault("messages", []).append(AIMessage(content=ambiguous_form))
        logger.info("[review] 表单同名，转为向用户追问具体表单")
        return state
    if state.get("leave_demo_assignee"):
        _bind_leave_demo_form(design_output, context.available_forms)
    _resolve_existing_category(design_output, context)
    pipeline = _build_pipeline(design_type, context.mode)
    result = pipeline.run(design_output, context)

    # 依赖实体由模型保存事务创建，校验只放行已经有明确草案的引用。
    _clear_pending_entity_errors(result, design_output, context)

    # 兜底：模型没给建议名时仍按追问处理，避免校验失败重试到死循环。
    ask = _design_clarification(result.errors, context)
    if not ask:
        ask = _ask_for_approver(result.errors, design_output, context)
    if ask:
        state["intent"] = "clarification"
        design_output["message"] = ask
        design_output["kind"] = "clarification"
        design_output["review"] = {"passed": True, "errors": [], "suggestions": []}
        state["design_output"] = design_output
        state.setdefault("messages", []).append(AIMessage(content=ask))
        logger.info("[review] 依赖数据不可用，转为向用户追问")
        return state

    # 死循环检测：连续 2 次错误 rule_id 集合相同 → error
    history = state.get("review_error_history") or []
    if pipeline.detect_loop(result.errors, [frozenset(h) for h in history]):
        logger.error(
            f"[review] 检测到死循环，rule_ids={sorted({e.rule_id for e in result.errors})}"
        )
        state["intent"] = "error"
        # 确定性校验失败：优先透出具体校验原因（如"还没有流程分类"），
        # 它比通用文案更能指导用户下一步动作；无具体原因时才退回通用提示
        design_output["error_type"] = ErrorCode.VALIDATION_FAILED.value
        design_output["message"] = build_validation_error_message(
            [e.message for e in result.errors]
        )
        design_output["retryable"] = False
        design_output["review"] = {
            "passed": False,
            "errors": [e.message for e in result.errors],
            "suggestions": [],
            "dead_loop": True,
        }
        state["design_output"] = design_output
        return state

    current_rule_set = sorted({e.rule_id for e in result.errors})
    state["review_error_history"] = [*history, current_rule_set][-3:]

    if result.is_valid:
        logger.info("[review] 校验通过")
        design_output["review"] = {
            "passed": True,
            "errors": [],
            "suggestions": [],
            "manual_hints": result.manual_hints,
        }
    else:
        retry_count = (state.get("review_retry_count") or 0) + 1
        design_output["review"] = {
            "passed": False,
            "errors": [e.message for e in result.errors],
            "warnings": [e.message for e in result.warnings],
            "manual_hints": result.manual_hints,
        }
        # 仅在还会触发下一次 design 重试时追加反馈；已达上限时不再留无人消费的 AIMessage
        if retry_count < settings.validation.review_max_retry_count:
            logger.warning(
                f"[review] 校验失败（第 {retry_count}/{settings.validation.review_max_retry_count} 次）："
                f"{[e.rule_id for e in result.errors]}"
            )
            feedback = _build_error_feedback(result.errors, design_output)
            state["messages"].append(AIMessage(content=feedback))
        else:
            logger.warning(
                f"[review] 校验失败，已达最大重试次数 ({settings.validation.review_max_retry_count})"
            )
        state["review_retry_count"] = retry_count

    state["design_output"] = design_output
    return state


def _bind_leave_demo_form(output: dict, forms: list[dict]) -> None:
    """Reuse the seeded leave application form when the model omits the binding."""
    form_id = next(
        (
            form["formId"]
            for form in forms
            if form.get("formName") in {"员工请假申请单", "员工请假申请表单"} and form.get("formId")
        ),
        None,
    )
    if form_id is None:
        return
    pending_nodes = {
        str(node_id)
        for draft in output.get("new_forms") or []
        for node_id in draft.get("node_ids") or []
    }
    for node in output.get("nodes") or []:
        if (
            node.get("type", "").upper() != "START_EVENT"
            or node.get("form_key")
            or str(node["id"]) in pending_nodes
        ):
            continue
        changes = {"form_key": f"key_{form_id}"}
        node.update(changes)
        output["operations"].append(
            {"op": "update_node", "node_id": node["id"], "changes": changes}
        )
    output["operation_count"] = len(output["operations"])


def _resolve_existing_category(output: dict, context: ValidatorContext) -> None:
    if context.design_type != "flow_design" or context.mode != "basic":
        return
    code = resolve_category_code(
        str(output.get("code") or ""), context.available_categories
    )
    if code is not None:
        output["code"] = code
        if any(
            category.get("code") == code
            and category.get("categoryName") == output.get("category_name")
            for category in context.available_categories
        ):
            output.pop("category_name", None)


def _build_context(state: AppState) -> ValidatorContext:
    """Fetch only the authoritative data required by this design spec."""
    auth_token = get_auth_token()
    user_input = ""
    for msg in reversed(state.get("messages", []) or []):
        if isinstance(msg, HumanMessage):
            user_input = msg.content or ""
            break
    design_type = state.get("design_type", "")
    mode = state.get("mode", "design")
    spec = get_spec(design_type, mode)
    lookups = spec.lookups if spec else frozenset()
    available_forms = _lookup_forms(lookups, auth_token)
    available_categories = _lookup_categories(lookups, auth_token)
    available_roles = _lookup_roles(lookups, auth_token)
    return ValidatorContext(
        design_type=design_type,
        mode=mode,
        current_form_data=state.get("current_form_data") or {},
        available_forms=available_forms,
        available_categories=available_categories,
        available_roles=available_roles,
        forms_lookup_complete="forms" in lookups,
        categories_lookup_complete="categories" in lookups,
        roles_lookup_complete="roles" in lookups,
        auth_token=auth_token,
        user_input=user_input,
    )


def _lookup_forms(lookups: frozenset[str], auth_token: str | None) -> list[dict]:
    if "forms" not in lookups:
        return []
    return request_cache.get(
        "backend:forms:",
        lambda: FormClient(auth_token=auth_token).search_forms(""),
    )


def _lookup_roles(lookups: frozenset[str], auth_token: str | None) -> list[dict]:
    if "roles" not in lookups:
        return []
    return request_cache.get(
        "backend:roles:",
        lambda: RoleClient(auth_token=auth_token).search_roles(""),
    )


def _lookup_categories(lookups: frozenset[str], auth_token: str | None) -> list[dict]:
    if "categories" not in lookups:
        return []
    return request_cache.get(
        "backend:categories:",
        lambda: CategoryClient(auth_token=auth_token).search_categories(),
    )


def _build_pipeline(design_type: str, mode: str) -> ValidatorPipeline:
    """按设计能力注册表选择校验组件。"""
    spec = get_spec(design_type, mode)
    return ValidatorPipeline(list(spec.validators)) if spec else ValidatorPipeline([])


def _build_error_feedback(
    errors: list[ValidationError], design_output: dict | None = None
) -> str:
    """构建错误反馈消息，将 BPMN 术语翻译为 JSON nodes/edges 术语"""
    error_lines = []

    if design_output:
        nodes = design_output.get("nodes", [])
        edges = design_output.get("edges", [])
        node_map = {n.get("id"): n for n in nodes}

        for err in errors:
            msg = err.message
            if (
                "出线数量不足" in msg
                or "出边数量不足" in msg
                or "缺少 condition" in msg
            ):
                gw_id = _extract_gateway_id(msg)
                if gw_id:
                    gw_node = node_map.get(gw_id, {})
                    gw_name = gw_node.get("name", gw_id)
                    outgoing = [e for e in edges if e.get("source") == gw_id]
                    error_lines.append(
                        render_prompt(
                            "agents/gateway_feedback.md",
                            {
                                "gateway_name": gw_name,
                                "gateway_id": gw_id,
                                "outgoing_count": len(outgoing),
                            },
                        )
                    )
                else:
                    error_lines.append(f"- {msg}")
            else:
                error_lines.append(f"- {msg}")
    else:
        for err in errors:
            error_lines.append(f"- {err.message}")

    return render_prompt(
        "agents/review_feedback.md",
        {"errors": "\n".join(error_lines)},
    )


def _extract_gateway_id(error_message: str) -> str | None:
    """从验证错误信息中提取网关 ID，如 'Gateway_1' / 'gateway_condition'"""
    match = re.search(r"'(Gateway_\w+|gw_\w+|gateway_\w+)'", error_message)
    return match.group(1) if match else None


#: "分类不可用"的校验规则（flow basic 选用分类）
_CATEGORY_ASK_RULES = {"FLOW_B001", "FLOW_B004", "FLOW_B006"}
#: 模型已给出明确新分类名时，由生成结果承载，不再追问“选哪个分类”
_CATEGORY_CREATE_RULES = {"FLOW_B001", "FLOW_B004"}


def _clear_pending_entity_errors(
    result: ValidationResult, design_output: dict, context: ValidatorContext
) -> None:
    """只放行由本次设计草案覆盖的节点引用。"""
    if context.design_type != "flow_design":
        return
    pending_form_nodes = {
        str(node_id)
        for draft in (design_output.get("new_forms") or [])
        for node_id in (draft.get("node_ids") or [])
    }
    start_ids = {
        str(node.get("id"))
        for node in (design_output.get("nodes") or [])
        if node.get("type", "").upper() == "START_EVENT" and node.get("id")
    }
    has_pending_start_form = bool(start_ids & pending_form_nodes)
    if context.mode == "design" and pending_form_nodes:
        result.errors = [
            error
            for error in result.errors
            if not (
                (
                    error.rule_id == "NODE_N005"
                    and error.element_id in pending_form_nodes
                )
                or (error.rule_id == "NODE_N010" and has_pending_start_form)
            )
        ]
    elif (
        context.mode == "basic"
        and str(design_output.get("category_name") or "").strip()
    ):
        result.errors = [
            error
            for error in result.errors
            if error.rule_id not in _CATEGORY_CREATE_RULES
        ]
    else:
        return
    result.is_valid = not result.errors


def _design_clarification(
    errors: list[ValidationError], context: ValidatorContext
) -> str | None:
    """权威数据缺失/不匹配导致的问题，重试无法修复，转为面向用户的追问。

    无相关内容返回 None（交给正常的重试或死循环处理）。
    """
    rule_ids = {e.rule_id for e in errors}

    # 表单：模糊新增字段 / 目标字段不存在，直接把校验器的用户向追问透出
    for rule_id in ("FORM_FF013", "FORM_FF014", "NODE_N012", "NODE_N013", "NODE_N014"):
        if rule_id in rule_ids:
            return next(error.message for error in errors if error.rule_id == rule_id)

    invalid_assignee = next(
        (error for error in errors if error.rule_id == "NODE_N015"), None
    )
    if invalid_assignee is not None:
        return (
            f"{invalid_assignee.message}。请直接告诉我审批人的数字用户 ID，"
            "或改为流程发起人 / 审批角色。"
        )

    # 分类：编码格式不合法或与已有分类冲突时直接追问，不让模型自行加后缀
    if context.design_type == "category_design":
        conflict = next((e for e in errors if e.rule_id == "CAT_C003"), None)
        if conflict is not None:
            return f"{conflict.message}。请提供一个未被占用的新编码后再生成。"
        invalid = next((e for e in errors if e.rule_id == "CAT_C002"), None)
        if invalid is not None:
            return (
                "分类编码格式不正确：需以小写字母开头，只能包含小写字母、数字和下划线。"
                "请提供新的分类编码。"
            )

    # 流程：开始节点缺表单时不要向用户暴露 form_key/search_forms 内部术语
    missing_start_form = next(
        (
            error
            for error in errors
            if error.rule_id == "NODE_N005" and "缺少 form_key" in error.message
        ),
        None,
    )
    if missing_start_form is not None:
        available = context.available_forms
        if available:
            names = "\n".join(_available_form_lines(available))
            return (
                "开始节点还没有绑定表单。\n\n"
                f"现有表单：\n{names}\n\n"
                "请说明开始时要填写哪些申请信息，或指定使用哪张表单。"
            )
        return "开始节点需要一张申请表单。\n\n请说明开始时要填写哪些申请信息。"

    # 流程设计没有表单：开始节点强制要 form_key，重试不可能通过
    if "NODE_N010" in rule_ids:
        return "当前系统还没有表单。\n\n请先创建表单，再回来生成流程。"

    # 流程基本信息选用分类：没有分类 / 模型给的分类不存在
    if context.design_type == "flow_design" and context.mode == "basic":
        if rule_ids & _CATEGORY_ASK_RULES:
            available = context.available_categories
            if not available:
                return "当前系统还没有流程分类。\n\n请先在「流程分类」中创建分类，再回来生成流程。"
            names = "\n".join(
                f"- {category.get('categoryName') or category.get('code')}"
                for category in available[:10]
                if category.get("categoryName") or category.get("code")
            )
            return (
                "没有找到匹配的流程分类。\n\n"
                f"现有分类：\n{names}\n\n"
                "请确认要归到哪个分类；如果要新建分类，请明确说明分类名称和编码。"
            )

    return None


def _ambiguous_form_choice_message(context: ValidatorContext) -> str | None:
    """用户按名称指定了重名表单时，列出 ID 追问具体哪一张。"""
    if context.design_type != "flow_design" or context.mode != "design":
        return None
    text = context.user_input or ""
    grouped: dict[str, list[dict]] = {}
    for form in context.available_forms:
        name = str(form.get("formName") or "").strip()
        if name:
            grouped.setdefault(name, []).append(form)
    for name, forms in grouped.items():
        if len(forms) < 2 or name not in text:
            continue
        lines = "\n".join(
            f"- {name}（ID: {form.get('formId')}）"
            for form in forms[:10]
            if form.get("formId") is not None
        )
        return (
            f"有 {len(forms)} 张表单都叫「{name}」，请明确要使用哪一张：\n"
            f"{lines}\n\n请回复表单 ID 或「名称 + ID」。"
        )
    return None


def _available_form_lines(forms: list[dict]) -> list[str]:
    name_counts: dict[str, int] = {}
    for form in forms:
        name = str(form.get("formName") or form.get("formKey") or "").strip()
        if name:
            name_counts[name] = name_counts.get(name, 0) + 1
    lines: list[str] = []
    for form in forms[:10]:
        name = str(form.get("formName") or form.get("formKey") or "").strip()
        if not name:
            continue
        form_id = form.get("formId")
        label = (
            f"{name}（ID: {form_id}）" if name_counts[name] > 1 and form_id else name
        )
        lines.append(f"- {label}")
    return lines


def _ask_for_approver(
    errors: list[ValidationError], output: dict, context: ValidatorContext
) -> str | None:
    """Turn a missing assignee into a business question with usable choices."""
    missing = next((err for err in errors if err.rule_id == "NODE_N004"), None)
    if missing is None:
        return None
    node = next(
        (
            node
            for node in output.get("nodes") or []
            if node.get("id") == missing.element_id
        ),
        {},
    )
    name = node.get("name") or "这个审批节点"
    # 后端角色名本身已带「角色」后缀，统一去掉后再拼一次，避免「普通角色角色」
    labels: list[str] = []
    for role in context.available_roles:
        role_name = str(role.get("roleName") or "").strip()
        if not role_name:
            continue
        label = f"由{role_name.removesuffix('角色')}角色审批"
        if label not in labels:
            labels.append(label)
    output["target"] = missing.element_id
    output["choices"] = ["由流程发起人审批", *labels[:5]]
    return f"「{name}」这一步由谁审批？可以填写审批人姓名，或选择下面的选项。"
