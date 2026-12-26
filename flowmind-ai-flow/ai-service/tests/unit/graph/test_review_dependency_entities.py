"""Review behavior for dependencies created only after preview confirmation."""

from app.design.validators import ValidationError, ValidationResult, ValidatorContext
from app.graph.nodes.review import (
    _ask_for_approver,
    _clear_pending_entity_errors,
    _design_clarification,
    _resolve_existing_category,
)


def _ctx(design_type: str = "flow_design", mode: str = "basic", **kw):
    return ValidatorContext(design_type=design_type, mode=mode, **kw)


def _result(*rule_ids: str) -> ValidationResult:
    return ValidationResult.from_errors(
        [ValidationError(rule_id, f"{rule_id} 说明") for rule_id in rule_ids]
    )


def _pending_start_form() -> dict:
    return {
        "nodes": [{"id": "start", "type": "START_EVENT", "name": "开始"}],
        "new_forms": [
            {
                "form_name": "申请信息表",
                "node_ids": ["start"],
                "widgetList": [
                    {
                        "type": "input",
                        "formItemFlag": True,
                        "options": {"name": "reason", "label": "申请原因"},
                    }
                ],
                "formConfig": {},
            }
        ],
    }


def test_complete_pending_start_form_clears_form_errors():
    result = ValidationResult.from_errors(
        [
            ValidationError("NODE_N010", "没有已有表单"),
            ValidationError("NODE_N005", "开始节点缺表单", element_id="start"),
        ]
    )

    _clear_pending_entity_errors(result, _pending_start_form(), _ctx(mode="design"))

    assert result.errors == []
    assert result.is_valid


def test_pending_category_clears_category_errors():
    result = _result("FLOW_B001")

    _clear_pending_entity_errors(
        result, {"category_name": "人事管理"}, _ctx(mode="basic")
    )

    assert result.is_valid


def test_pending_form_does_not_clear_unrelated_errors():
    result = _result("NODE_N010", "EDGE_E001")

    _clear_pending_entity_errors(result, _pending_start_form(), _ctx(mode="design"))

    assert [error.rule_id for error in result.errors] == ["EDGE_E001"]
    assert not result.is_valid


def test_pending_start_form_does_not_hide_another_nodes_bad_reference() -> None:
    invalid = ValidationError("NODE_N005", "主管节点引用无效", element_id="manager")
    result = ValidationResult.from_errors([invalid])
    _clear_pending_entity_errors(result, _pending_start_form(), _ctx(mode="design"))
    assert result.errors == [invalid]


def test_existing_uppercase_category_overrides_model_proposed_category() -> None:
    output = {"code": "general", "category_name": "通用流程"}
    context = _ctx(
        available_categories=[{"code": "GENERAL", "categoryName": "通用流程"}]
    )
    _resolve_existing_category(output, context)
    assert output == {"code": "GENERAL"}


def test_form_draft_for_other_node_does_not_clear_start_form_errors():
    result = _result("NODE_N010")
    output = _pending_start_form()
    output["new_forms"][0]["node_ids"] = ["manager"]

    _clear_pending_entity_errors(result, output, _ctx(mode="design"))

    assert not result.is_valid


def test_pending_category_does_not_clear_form_errors():
    result = _result("NODE_N010", "FLOW_B001")

    _clear_pending_entity_errors(
        result, {"category_name": "人事管理"}, _ctx(mode="basic")
    )

    assert [error.rule_id for error in result.errors] == ["NODE_N010"]


def test_no_pending_entity_keeps_errors():
    result = _result("NODE_N010")

    _clear_pending_entity_errors(result, {}, _ctx(mode="design"))

    assert not result.is_valid


def test_unrelated_error_returns_none():
    errors = [ValidationError("CAT_C002", "分类编码格式错误")]
    assert _design_clarification(errors, _ctx()) is None


def test_empty_category_list_asks_user_to_create_one():
    message = _design_clarification(
        [ValidationError("FLOW_B001", "当前系统还没有流程分类")], _ctx()
    )

    assert message is not None
    assert "没有流程分类" in message


def test_mismatched_code_lists_available_categories():
    context = _ctx(
        available_categories=[
            {"categoryId": 1, "code": "hr", "categoryName": "人事管理"},
            {"categoryId": 2, "code": "fin", "categoryName": "财务管理"},
        ]
    )
    message = _design_clarification(
        [ValidationError("FLOW_B004", "分类编码不存在")], context
    )

    assert message is not None
    assert "人事管理" in message
    assert "财务管理" in message


def test_category_design_code_conflict_becomes_user_question():
    context = _ctx(design_type="category_design", mode="design")
    errors = [ValidationError("CAT_C003", "分类编码 'leave_approval' 已存在，请换一个")]

    message = _design_clarification(errors, context)

    assert message is not None
    assert "leave_approval" in message
    assert "已存在" in message


def test_category_design_invalid_code_becomes_user_question():
    context = _ctx(design_type="category_design", mode="design")
    message = _design_clarification(
        [ValidationError("CAT_C002", "分类编码不符合规范")], context
    )

    assert message is not None
    assert "小写字母开头" in message


def test_missing_form_without_complete_draft_asks_for_input():
    errors = [ValidationError("NODE_N010", "当前系统还没有表单")]
    message = _design_clarification(errors, _ctx(mode="design"))

    assert message is not None
    assert "没有表单" in message


def test_form_missing_field_request_becomes_user_facing_clarification():
    context = _ctx(design_type="form_design", mode="design")
    message = _design_clarification(
        [ValidationError("FORM_FF014", "表单里没有找到「备用联系电话」字段。")], context
    )
    assert message == "表单里没有找到「备用联系电话」字段。"


def test_flow_start_missing_form_becomes_friendly_clarification():
    context = _ctx(
        mode="design",
        available_forms=[{"formKey": "key_1", "formName": "请假申请表单"}],
    )
    message = _design_clarification(
        [
            ValidationError(
                "NODE_N005",
                "开始节点缺少 form_key，请调用 search_forms 选择表单",
                element_id="start",
            )
        ],
        context,
    )
    assert message is not None
    assert "form_key" not in message
    assert "search_forms" not in message
    assert "请假申请表单" in message


def test_approver_choices_do_not_duplicate_role_suffix():
    context = _ctx(
        mode="design",
        available_roles=[
            {"roleId": 1, "roleName": "普通角色"},
            {"roleId": 2, "roleName": "部门经理"},
        ],
    )
    output = {"nodes": [{"id": "approve", "name": "主管审批", "type": "USER_TASK"}]}
    errors = [
        ValidationError(
            "NODE_N004",
            "审批节点 '主管审批' 缺少办理人",
            element_id="approve",
        )
    ]

    message = _ask_for_approver(errors, output, context)

    assert message is not None
    assert output["choices"] == [
        "由流程发起人审批",
        "由普通角色审批",
        "由部门经理角色审批",
    ]
