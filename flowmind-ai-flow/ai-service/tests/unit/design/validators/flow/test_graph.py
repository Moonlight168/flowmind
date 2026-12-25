"""流程图校验器（节点 + 连线）单元测试。"""

import pytest
from lxml import etree

from app.design.validators import (
    BPMNXMLValidator,
    FlowGraphValidator,
    ValidatorContext,
)
from app.design.validators.flow.graph import missing_node_request_message


@pytest.mark.parametrize("assignee", [None, "${INITIATOR}", "${initiator}"])
def test_bpmn_artifact_uses_model_key_and_flowable_initiator(
    assignee: str | None,
) -> None:
    output = {
        "code": "hr",
        "nodes": [
            {
                "id": "start",
                "type": "START_EVENT",
                "name": "提交请假申请",
                "form_key": "1",
            },
            {
                "id": "approve",
                "type": "USER_TASK",
                "name": "审批",
                "data_type": "INITIATOR",
                "assignee": assignee,
            },
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [
            {"source": "start", "target": "approve"},
            {"source": "approve", "target": "end"},
        ],
    }
    baseline = _ctx(current_form_data={"modelKey": "current_leave"})
    assert FlowGraphValidator().validate(output, baseline).is_valid
    assert BPMNXMLValidator().validate(output, baseline).is_valid
    first_xml = output["bpmn_xml"]
    updated = _ctx(current_form_data={"bpmnXml": first_xml, "modelKey": "target_leave"})
    assert BPMNXMLValidator().validate(output, updated).is_valid
    root = etree.fromstring(output["bpmn_xml"].encode())
    assert root.find(".//{*}process").get("id") == "target_leave"
    assert root.find(".//{*}BPMNPlane").get("bpmnElement") == "target_leave"
    start = root.find(".//{*}startEvent")
    assert (start.get("id"), start.get("name")) == ("start", "提交请假申请")
    assert any(
        flow.get("sourceRef") == "start" for flow in root.findall(".//{*}sequenceFlow")
    )
    task = root.find(".//{*}userTask")
    assert task.get("{http://flowable.org/bpmn}assignee") == "${initiator}"


def _ctx(
    design_type: str = "flow_design", mode: str = "design", **kw
) -> ValidatorContext:
    return ValidatorContext(design_type=design_type, mode=mode, **kw)


def _nodes(*types: str) -> list[dict]:
    return [{"id": f"n{i}", "name": f"节点{i}", "type": t} for i, t in enumerate(types)]


# ---------- NodeValidator ----------


def test_node_empty():
    result = FlowGraphValidator().validate({"nodes": []}, _ctx())
    assert not result.is_valid
    assert any(e.rule_id == "NODE_N001" for e in result.errors)


def test_missing_node_request_asks_with_existing_nodes():
    baseline = {
        "nodes": [
            {"id": "n0", "name": "研发总监初审", "type": "USER_TASK"},
            {"id": "n1", "name": "财务预算复核", "type": "USER_TASK"},
        ]
    }
    message = missing_node_request_message("把直属主管审批的审批人改为陈志远", baseline)
    assert message is not None
    assert "直属主管审批" in message
    assert "研发总监初审、财务预算复核" in message


def test_existing_node_request_is_allowed():
    baseline = {
        "nodes": [
            {"id": "n0", "name": "研发总监初审", "type": "USER_TASK"},
            {"id": "n1", "name": "财务预算复核", "type": "USER_TASK"},
        ]
    }
    assert (
        missing_node_request_message("把研发总监初审的审批人改为陈志远", baseline)
        is None
    )
    assert (
        missing_node_request_message("在财务预算复核前增加测试影响评估节点", baseline)
        is None
    )


def test_node_duplicate_id():
    nodes = [
        {"id": "n0", "name": "a", "type": "START_EVENT"},
        {"id": "n0", "name": "b", "type": "END_EVENT"},
    ]
    result = FlowGraphValidator().validate({"nodes": nodes}, _ctx())
    assert any(e.rule_id == "NODE_N003" for e in result.errors)


def test_node_unknown_type():
    nodes = [{"id": "n0", "name": "a", "type": "ROBOT_TASK"}]
    result = FlowGraphValidator().validate({"nodes": nodes}, _ctx())
    assert any(e.rule_id == "NODE_N007" for e in result.errors)


def test_node_gateway_needs_two_outgoing():
    nodes = [
        {"id": "g", "name": "网关", "type": "EXCLUSIVE_GATEWAY"},
        {"id": "u", "name": "审批", "type": "USER_TASK", "form_key": "f1"},
    ]
    edges = [{"source": "g", "target": "u"}]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert any(e.rule_id == "NODE_N006" for e in result.errors)


def test_node_merge_gateway_accepts_one_outgoing():
    nodes = [
        {"id": "a", "name": "分支A", "type": "USER_TASK", "form_key": "f1"},
        {"id": "b", "name": "分支B", "type": "USER_TASK", "form_key": "f1"},
        {"id": "g", "name": "汇聚", "type": "PARALLEL_GATEWAY"},
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [
        {"source": "a", "target": "g"},
        {"source": "b", "target": "g"},
        {"source": "g", "target": "e"},
    ]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert not any(e.rule_id == "NODE_N006" for e in result.errors)


def test_node_start_missing_form_key():
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT"}]
    result = FlowGraphValidator().validate({"nodes": nodes}, _ctx())
    assert any(e.rule_id == "NODE_N005" for e in result.errors)


def test_node_form_key_is_rejected_when_authoritative_form_list_is_empty():
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"}]
    result = FlowGraphValidator().validate(
        {"nodes": nodes}, _ctx(forms_lookup_complete=True, available_forms=[])
    )
    assert any(e.rule_id == "NODE_N005" for e in result.errors)


def test_no_forms_at_all_reports_actionable_hint():
    """开始节点强制要 form_key 且必须来自 search_forms，一个表单都没有时重试无解。"""
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"}]
    result = FlowGraphValidator().validate(
        {"nodes": nodes}, _ctx(forms_lookup_complete=True, available_forms=[])
    )
    assert any(e.rule_id == "NODE_N010" for e in result.errors)


def test_no_forms_hint_only_applies_to_flow_design():
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"}]
    result = FlowGraphValidator().validate(
        {"nodes": nodes},
        _ctx(
            design_type="form_design",
            mode="design",
            forms_lookup_complete=True,
            available_forms=[],
        ),
    )
    assert not any(e.rule_id == "NODE_N010" for e in result.errors)


def test_node_numeric_form_id_matches_string_form_key():
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "key_12"}]
    result = FlowGraphValidator().validate(
        {"nodes": nodes},
        _ctx(forms_lookup_complete=True, available_forms=[{"formId": 12}]),
    )
    assert not any(e.rule_id == "NODE_N005" for e in result.errors)


def test_user_task_explicit_form_reference_must_exist():
    nodes = [
        {"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"},
        {"id": "u", "name": "审批", "type": "USER_TASK", "form_key": "missing"},
    ]
    result = FlowGraphValidator().validate(
        {"nodes": nodes},
        _ctx(forms_lookup_complete=True, available_forms=[{"formId": 1}]),
    )
    assert any(e.rule_id == "NODE_N005" and e.element_id == "u" for e in result.errors)


def test_approval_form_and_role_type_do_not_assign_an_approver() -> None:
    nodes = [
        {"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"},
        {
            "id": "u",
            "name": "主管审批",
            "type": "USER_TASK",
            "form_key": "1",
            "data_type": "ROLES",
        },
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    result = FlowGraphValidator().validate({"nodes": nodes}, _ctx())
    assert [error.rule_id for error in result.errors] == ["NODE_N004"]

    nodes[1]["candidate_users"] = ["42"]
    assert FlowGraphValidator().validate({"nodes": nodes}, _ctx()).is_valid


def test_throw_event_faking_email_notification_is_rejected() -> None:
    nodes = [
        {"id": "s", "name": "开始", "type": "START_EVENT", "form_key": "1"},
        {"id": "u", "name": "审批", "type": "USER_TASK", "candidate_users": ["42"]},
        {
            "id": "mail",
            "name": "发送邮件通知申请人",
            "type": "INTERMEDIATE_THROW_EVENT",
        },
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [
        {"source": "s", "target": "u"},
        {"source": "u", "target": "mail"},
        {"source": "mail", "target": "e"},
    ]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert any(
        e.rule_id == "NODE_N012" and e.element_id == "mail" for e in result.errors
    )


def test_unsupported_flow_automation_requests_are_blocked() -> None:
    from app.design.validators.flow.graph import unsupported_flow_automation_message

    assert (
        unsupported_flow_automation_message(
            "创建一个通知流程：开始 → 审批 → 自动发送邮件通知申请人 → 结束，审批人是当前登录账号"
        )
        is not None
    )
    assert (
        unsupported_flow_automation_message("增加一个自动发送邮件的脚本节点")
        is not None
    )
    assert unsupported_flow_automation_message("创建一个请假审批流程") is None


def test_unsupported_flow_metadata_requests_are_blocked() -> None:
    from app.design.validators.flow.graph import unsupported_flow_metadata_message

    assert (
        unsupported_flow_metadata_message(
            "把流程分类改成办公用品采购审批，流程名称改成员工请假审批"
        )
        is not None
    )
    assert (
        unsupported_flow_metadata_message(
            "流程名称改成员工请假审批，流程分类改成办公用品采购审批，不要修改流程节点"
        )
        is not None
    )
    assert unsupported_flow_metadata_message("创建采购申请审批流程") is None


# ---------- 连线校验 ----------


def test_edge_bad_ref():
    nodes = _nodes("START_EVENT", "END_EVENT")
    edges = [{"source": "start", "target": "ghost"}]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert any(e.rule_id == "EDGE_E001" for e in result.errors)


def test_edge_self_loop():
    nodes = _nodes("START_EVENT", "USER_TASK", "END_EVENT")
    nodes[1]["form_key"] = "f1"
    edges = [{"source": "n1", "target": "n1"}]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert any(e.rule_id == "EDGE_E005" for e in result.errors)


def test_edge_exclusive_gateway_condition_required():
    nodes = [
        {"id": "g", "name": "网关", "type": "EXCLUSIVE_GATEWAY"},
        {"id": "u", "name": "审批", "type": "USER_TASK", "form_key": "f1"},
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [{"source": "g", "target": "u"}, {"source": "g", "target": "e"}]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert any(e.rule_id == "EDGE_E002" for e in result.errors)


def test_edge_exclusive_gateway_allows_one_default_branch():
    nodes = [
        {"id": "g", "name": "网关", "type": "EXCLUSIVE_GATEWAY"},
        {"id": "u", "name": "审批", "type": "USER_TASK", "form_key": "f1"},
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [
        {"source": "g", "target": "u", "condition": "${amount > 100}"},
        {"source": "g", "target": "e", "is_default": True},
    ]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert not any(e.rule_id == "EDGE_E002" for e in result.errors)


def test_edge_end_event_accepts_multiple_incoming():
    nodes = [
        {"id": "a", "name": "分支A", "type": "USER_TASK", "form_key": "f1"},
        {"id": "b", "name": "分支B", "type": "USER_TASK", "form_key": "f1"},
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [{"source": "a", "target": "e"}, {"source": "b", "target": "e"}]
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, _ctx())
    assert not any(e.rule_id == "EDGE_E007" for e in result.errors)


def test_edge_condition_field_must_exist_in_available_form():
    nodes = [
        {"id": "g", "name": "判断", "type": "EXCLUSIVE_GATEWAY"},
        {"id": "a", "name": "审批", "type": "USER_TASK", "form_key": "1"},
        {"id": "e", "name": "结束", "type": "END_EVENT"},
    ]
    edges = [
        {
            "source": "g",
            "target": "a",
            "condition": {"field": "missing", "operator": "gt", "value": 1},
        },
        {"source": "g", "target": "e", "is_default": True},
    ]
    context = _ctx(
        forms_lookup_complete=True,
        available_forms=[
            {"formId": 1, "content": '{"widgetList":[{"options":{"name":"amount"}}]}'}
        ],
    )
    result = FlowGraphValidator().validate({"nodes": nodes, "edges": edges}, context)
    assert any(e.rule_id == "EDGE_E009" for e in result.errors)


def test_gateway_condition_can_reference_pending_new_form_field():
    output = {
        "nodes": [
            {"id": "start", "type": "START_EVENT", "name": "提交申请"},
            {"id": "gw", "type": "EXCLUSIVE_GATEWAY", "name": "金额判断"},
            {
                "id": "high",
                "type": "USER_TASK",
                "name": "财务审批",
                "assignee": "admin",
            },
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [
            {"source": "start", "target": "gw"},
            {
                "source": "gw",
                "target": "high",
                "condition": {
                    "field": "contract_amount",
                    "operator": "gt",
                    "value": 50000,
                },
            },
            {"source": "gw", "target": "end", "is_default": True},
            {"source": "high", "target": "end"},
        ],
        "new_forms": [
            {
                "form_name": "合同申请单",
                "node_ids": ["start"],
                "widgetList": [
                    {
                        "type": "number",
                        "formItemFlag": True,
                        "options": {"name": "contract_amount", "label": "合同金额"},
                    }
                ],
                "formConfig": {},
            }
        ],
    }
    context = _ctx(
        available_forms=[{"formId": 1, "formName": "已有表单"}],
        forms_lookup_complete=True,
    )
    result = FlowGraphValidator().validate(output, context)
    assert not any(e.rule_id == "EDGE_E009" for e in result.errors)
