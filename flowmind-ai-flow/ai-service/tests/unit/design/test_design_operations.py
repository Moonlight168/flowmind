"""FlowMind AI 增量设计操作测试。"""

import json

import pytest
from langchain_core.messages import HumanMessage

import app.graph.nodes.generate as generate_module
from app.design.intent import Intent
from app.design.operations import apply_design_operations, normalize_design_baseline


def test_flow_update_does_not_mutate_or_drop_unmentioned_nodes() -> None:
    baseline = {
        "nodes": [
            {"id": "start", "type": "START_EVENT", "name": "开始", "form_key": "1"},
            {
                "id": "manager",
                "type": "USER_TASK",
                "name": "经理审批",
                "candidate_groups": ["ROLE1"],
            },
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [
            {"source": "start", "target": "manager"},
            {"source": "manager", "target": "end"},
        ],
    }

    result = apply_design_operations(
        "flow_design",
        baseline,
        [
            {
                "op": "update_node",
                "node_id": "manager",
                "changes": {"name": "部门经理审批"},
            }
        ],
    )

    assert baseline["nodes"][1]["name"] == "经理审批"
    assert [node["name"] for node in result["nodes"]] == [
        "开始",
        "部门经理审批",
        "结束",
    ]
    assert result["edges"] == baseline["edges"]


def test_flow_update_normalizes_singular_role_assignment_type() -> None:
    """模型偶尔返回 ROLE，但前端设计器只识别 ROLES。"""
    baseline = {
        "nodes": [
            {
                "id": "manager",
                "type": "USER_TASK",
                "name": "直属主管审批",
                "data_type": "INITIATOR",
                "assignee": "${initiator}",
                "text": "流程发起人",
            }
        ],
        "edges": [],
    }

    result = apply_design_operations(
        "flow_design",
        baseline,
        [
            {
                "op": "update_node",
                "node_id": "manager",
                "changes": {
                    "data_type": "ROLE",
                    "assignee": None,
                    "candidate_groups": ["ROLE1"],
                    "text": "超级管理员",
                },
            }
        ],
    )

    assert result["nodes"][0]["data_type"] == "ROLES"
    assert result["nodes"][0]["candidate_groups"] == ["ROLE1"]
    assert result["nodes"][0]["text"] == "超级管理员"


def test_flow_node_insert_rewires_single_outgoing_edge() -> None:
    baseline = {
        "nodes": [
            {"id": "manager", "type": "USER_TASK", "name": "经理审批"},
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [{"source": "manager", "target": "end"}],
    }

    result = apply_design_operations(
        "flow_design",
        baseline,
        [
            {
                "op": "add_node",
                "after_id": "manager",
                "node": {"id": "finance", "type": "USER_TASK", "name": "财务审批"},
            }
        ],
    )

    assert result["edges"] == [
        {"source": "manager", "target": "finance"},
        {"source": "finance", "target": "end"},
    ]


def test_flow_node_insert_before_rewires_all_incoming_branches() -> None:
    baseline = {
        "nodes": [
            {"id": "gateway", "type": "EXCLUSIVE_GATEWAY", "name": "金额判断"},
            {"id": "gm", "type": "USER_TASK", "name": "总经理审批"},
            {"id": "dm", "type": "USER_TASK", "name": "部门经理审批"},
            {"id": "finance", "type": "USER_TASK", "name": "财务复核"},
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [
            {"source": "gateway", "target": "gm"},
            {"source": "gateway", "target": "dm"},
            {"source": "gm", "target": "finance"},
            {"source": "dm", "target": "finance"},
            {"source": "finance", "target": "end"},
        ],
    }

    result = apply_design_operations(
        "flow_design",
        baseline,
        [
            {
                "op": "add_node",
                "before_id": "finance",
                "node": {
                    "id": "cashier",
                    "type": "USER_TASK",
                    "name": "出纳付款",
                },
            }
        ],
    )

    pairs = {(edge["source"], edge["target"]) for edge in result["edges"]}
    assert ("gm", "finance") not in pairs
    assert ("dm", "finance") not in pairs
    assert ("gm", "cashier") in pairs
    assert ("dm", "cashier") in pairs
    assert ("cashier", "finance") in pairs
    assert ("finance", "end") in pairs
    assert sum(1 for edge in result["edges"] if edge["source"] == "cashier") == 1


def test_flow_node_insert_before_rejects_node_without_incoming_edge() -> None:
    baseline = {
        "nodes": [
            {"id": "start", "type": "START_EVENT", "name": "开始"},
            {"id": "end", "type": "END_EVENT", "name": "结束"},
        ],
        "edges": [{"source": "start", "target": "end"}],
    }

    with pytest.raises(ValueError, match="没有入边"):
        apply_design_operations(
            "flow_design",
            baseline,
            [
                {
                    "op": "add_node",
                    "before_id": "start",
                    "node": {"id": "x", "type": "USER_TASK", "name": "前置审批"},
                }
            ],
        )


def test_duplicate_add_edge_enriches_automatic_edge_instead_of_branching() -> None:
    result = apply_design_operations(
        "flow_design",
        {"nodes": [], "edges": []},
        [
            {"op": "add_node", "node": {"id": "start", "type": "START_EVENT"}},
            {
                "op": "add_node",
                "after_id": "start",
                "node": {"id": "approve", "type": "USER_TASK"},
            },
            {
                "op": "add_edge",
                "edge": {
                    "id": "Flow_start_approve",
                    "source": "start",
                    "target": "approve",
                },
            },
        ],
    )

    assert result["edges"] == [
        {
            "id": "Flow_start_approve",
            "source": "start",
            "target": "approve",
        }
    ]


def test_add_edge_does_not_overwrite_existing_conditional_edge() -> None:
    baseline_edge = {
        "id": "approved",
        "source": "review",
        "target": "end",
        "condition": "approved == true",
    }

    result = apply_design_operations(
        "flow_design",
        {"nodes": [], "edges": [baseline_edge]},
        [
            {
                "op": "add_edge",
                "edge": {
                    "id": "rejected",
                    "source": "review",
                    "target": "end",
                    "condition": "approved == false",
                },
            }
        ],
    )

    assert result["edges"] == [
        baseline_edge,
        {
            "id": "rejected",
            "source": "review",
            "target": "end",
            "condition": "approved == false",
        },
    ]


def test_form_content_is_normalized_and_add_widget_preserves_metadata() -> None:
    form_json = {
        "widgetList": [
            {
                "id": "input_old",
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "reason", "label": "事由"},
            }
        ],
        "formConfig": {"modelName": "leaveForm"},
    }
    baseline = normalize_design_baseline(
        "form_design",
        {"formId": 7, "formName": "请假表", "content": json.dumps(form_json)},
    )

    result = apply_design_operations(
        "form_design",
        baseline,
        [
            {
                "op": "add_widget",
                "after_name": "reason",
                "widget": {
                    "type": "date",
                    "formItemFlag": True,
                    "options": {"name": "start_date", "label": "开始日期"},
                },
            }
        ],
    )

    assert result["formId"] == 7
    assert [item["options"]["name"] for item in result["widgetList"]] == [
        "reason",
        "start_date",
    ]
    assert result["formConfig"] == {"modelName": "leaveForm"}


def test_unknown_operation_is_rejected_without_mutating_baseline() -> None:
    baseline = {"nodes": [], "edges": []}

    with pytest.raises(ValueError, match="不支持的流程操作"):
        apply_design_operations("flow_design", baseline, [{"op": "guess"}])

    assert baseline == {"nodes": [], "edges": []}


def test_add_node_preserves_replaced_edge_id_on_the_continuation() -> None:
    baseline = {
        "nodes": [{"id": "a"}, {"id": "b"}],
        "edges": [
            {"id": "Flow_2", "source": "a", "target": "b", "name": "原连线"},
            {"id": "Flow_5", "source": "x", "target": "y"},
        ],
    }

    result = apply_design_operations(
        "flow_design",
        baseline,
        [{"op": "add_node", "after_id": "a", "node": {"id": "new"}}],
    )

    assert {edge.get("id") for edge in result["edges"]} == {
        None,
        "Flow_2",
        "Flow_5",
    }
    assert any(
        edge.get("id") == "Flow_2" and edge["source"] == "new" and edge["target"] == "b"
        for edge in result["edges"]
    )


def test_nested_form_widget_can_be_updated_and_removed() -> None:
    baseline = {
        "widgetList": [
            {
                "type": "card",
                "formItemFlag": False,
                "options": {"name": "employee_card", "label": "员工信息"},
                "widgetList": [
                    {
                        "type": "input",
                        "formItemFlag": True,
                        "options": {"name": "employee_name", "label": "姓名"},
                    },
                    {
                        "type": "input",
                        "formItemFlag": True,
                        "options": {"name": "employee_phone", "label": "电话"},
                    },
                ],
            }
        ]
    }

    result = apply_design_operations(
        "form_design",
        baseline,
        [
            {
                "op": "update_widget",
                "widget_name": "employee_name",
                "changes": {"options": {"label": "员工姓名"}},
            },
            {"op": "remove_widget", "widget_name": "employee_phone"},
        ],
    )

    children = result["widgetList"][0]["widgetList"]
    assert [item["options"]["name"] for item in children] == ["employee_name"]
    assert children[0]["options"]["label"] == "员工姓名"


def test_invalid_operation_target_is_repaired_once(monkeypatch) -> None:
    responses = iter(
        [
            {
                "operations": [
                    {
                        "op": "update_node",
                        "node_id": "missing",
                        "changes": {"name": "新名称"},
                    }
                ]
            },
            {
                "operations": [
                    {
                        "op": "update_node",
                        "node_id": "task",
                        "changes": {"name": "新名称"},
                    }
                ]
            },
        ]
    )
    calls = []

    def run_agent(**kwargs):
        calls.append(kwargs["messages"])
        return next(responses)

    monkeypatch.setattr(generate_module, "run_react_agent", run_agent)
    monkeypatch.setattr(
        generate_module,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(kind="design"),
    )
    state = {
        "messages": [HumanMessage(content="修改审批节点名称")],
        "design_type": "flow_design",
        "mode": "design",
        "current_form_data": {
            "nodes": [{"id": "task", "type": "USER_TASK", "name": "审批"}],
            "edges": [],
        },
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert len(calls) == 2
    assert result["intent"] == "success"
    assert result["design_output"]["nodes"][0]["name"] == "新名称"


def test_empty_flow_requires_complete_replace_graph(monkeypatch) -> None:
    calls = []

    def run_agent(**kwargs):
        calls.append(kwargs["messages"])
        return {
            "operations": [
                {
                    "op": "replace_graph",
                    "nodes": [
                        {"id": "start", "type": "START_EVENT", "name": "开始"},
                        {
                            "id": "finance_approve",
                            "type": "USER_TASK",
                            "name": "财务审批",
                        },
                        {"id": "end", "type": "END_EVENT", "name": "结束"},
                    ],
                    "edges": [
                        {"source": "start", "target": "finance_approve"},
                        {"source": "finance_approve", "target": "end"},
                    ],
                }
            ]
        }

    monkeypatch.setattr(generate_module, "run_react_agent", run_agent)
    monkeypatch.setattr(
        generate_module,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(kind="design"),
    )
    state = {
        "messages": [HumanMessage(content="补充审批节点")],
        "design_type": "flow_design",
        "mode": "design",
        "current_form_data": {"nodes": [], "edges": []},
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert len(calls) == 1
    assert result["intent"] == "success"
    output = result["design_output"]
    assert [node["type"] for node in output["nodes"]] == [
        "START_EVENT",
        "USER_TASK",
        "END_EVENT",
    ]
    assert output["edges"] == [
        {"source": "start", "target": "finance_approve"},
        {"source": "finance_approve", "target": "end"},
    ]


def test_new_approval_node_can_remain_unbound_without_form_requirement() -> None:
    result = apply_design_operations(
        "flow_design",
        {
            "nodes": [
                {"id": "start", "type": "START_EVENT", "form_key": "leave_form"},
                {"id": "end", "type": "END_EVENT"},
            ],
            "edges": [{"source": "start", "target": "end"}],
        },
        [
            {
                "op": "add_node",
                "after_id": "start",
                "node": {"id": "manager", "type": "USER_TASK", "name": "主管审批"},
            }
        ],
    )

    assert "form_key" not in result["nodes"][2]


def test_generate_node_propagates_clarification_choices(monkeypatch):
    monkeypatch.setattr(
        generate_module,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(
            kind="clarification",
            message="请选择流程类型",
            choices=["请假流程", "报销流程"],
        ),
    )
    state = {
        "messages": [HumanMessage(content="帮我设计流程")],
        "design_type": "flow_design",
        "current_form_data": {},
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert result["design_output"]["choices"] == ["请假流程", "报销流程"]


def test_update_form_config_operation_merges_changes():
    baseline = {
        "form_name": "请假",
        "widgetList": [
            {"type": "input", "options": {"name": "reason", "label": "原因"}}
        ],
        "formConfig": {"labelWidth": 80, "customClass": "legacy"},
    }
    result = apply_design_operations(
        "form_design",
        baseline,
        [
            {
                "op": "update_form_config",
                "changes": {"labelWidth": 120, "functions": "function onLoad(){}"},
            }
        ],
    )
    assert result["formConfig"]["labelWidth"] == 120
    assert result["formConfig"]["customClass"] == "legacy"
    assert result["formConfig"]["functions"] == "function onLoad(){}"
    assert result["widgetList"][0]["options"]["name"] == "reason"


@pytest.mark.parametrize(
    "user_input,needle",
    [
        (
            "创建一个通知流程：开始 → 审批 → 自动发送邮件通知申请人 → 结束，审批人是当前登录账号",
            "不支持自动发送邮件",
        ),
        (
            "增加一个自动发送邮件的脚本节点",
            "不支持自动发送邮件",
        ),
        (
            "把流程分类改成办公用品采购审批，流程名称改成员工请假审批",
            "不能修改流程名称或流程分类",
        ),
        (
            "流程名称改成员工请假审批，流程分类改成办公用品采购审批，不要修改流程节点",
            "不能修改流程名称或流程分类",
        ),
    ],
)
def test_generate_blocks_unsupported_flow_requests_without_llm(
    monkeypatch, user_input: str, needle: str
) -> None:
    def run_agent(**kwargs):
        raise AssertionError("不受支持的流程请求不应调用 LLM 生成节点")

    monkeypatch.setattr(generate_module, "run_react_agent", run_agent)
    state = {
        "messages": [HumanMessage(content=user_input)],
        "design_type": "flow_design",
        "mode": "design",
        "current_form_data": {"nodes": [], "edges": []},
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert result["intent"] == "clarification"
    assert needle in result["design_output"]["message"]


def test_generate_preserves_explicit_category_name_and_code(monkeypatch) -> None:
    def run_agent(**kwargs):
        return {
            "operations": [
                {
                    "op": "update_category",
                    "changes": {"category_name": "请假", "code": "leave_approval_2"},
                }
            ]
        }

    monkeypatch.setattr(generate_module, "run_react_agent", run_agent)
    monkeypatch.setattr(
        generate_module,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(kind="design"),
    )
    state = {
        "messages": [
            HumanMessage(content="创建一个流程分类，编码 leave_approval，名称重复请假")
        ],
        "design_type": "category_design",
        "mode": "design",
        "current_form_data": {},
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert result["intent"] == "success"
    assert result["design_output"]["category_name"] == "重复请假"
    assert result["design_output"]["code"] == "leave_approval"
    assert result["design_output"]["operations"][0]["changes"] == {
        "category_name": "重复请假",
        "code": "leave_approval",
    }


def test_invalid_form_baseline_is_rejected_with_readable_message() -> None:
    with pytest.raises(ValueError, match="字段列表格式不正确"):
        normalize_design_baseline(
            "form_design",
            {"content": json.dumps({"widgetList": "not-a-list"})},
        )
    with pytest.raises(ValueError, match="合法 JSON"):
        normalize_design_baseline("form_design", {"content": "{broken"})


@pytest.mark.parametrize(
    "user_input, needles",
    [
        ("事件属性帮我配置和css", ["不支持", "事件属性", "自定义 CSS 样式", "手动设置"]),
        ("css样式", ["不支持", "自定义 CSS 样式", "手动设置"]),
        (
            "表单设置的全局css,字体都改成绿色给我",
            ["不支持", "全局 CSS", "字体颜色", "表单设置 › 全局 CSS"],
        ),
        ("表单事件脚本", ["不支持", "表单事件设置"]),
    ],
)
def test_generate_explains_unsupported_form_properties_without_llm(
    monkeypatch, user_input: str, needles: list[str]
) -> None:
    def run_agent(**kwargs):
        raise AssertionError("不支持的表单属性请求不应调用 LLM 生成")

    monkeypatch.setattr(generate_module, "run_react_agent", run_agent)
    state = {
        "messages": [HumanMessage(content=user_input)],
        "design_type": "form_design",
        "mode": "design",
        "current_form_data": {
            "formName": "员工请假申请单",
            "widgetList": [
                {
                    "type": "textarea",
                    "formItemFlag": True,
                    "options": {"name": "reason", "label": "请假事由"},
                }
            ],
        },
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert result["intent"] == "clarification"
    message = result["design_output"]["message"]
    assert "没有识别到" not in message
    for needle in needles:
        assert needle in message


def test_empty_form_generation_with_unsupported_property_explains_manual_setting(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        generate_module,
        "run_react_agent",
        lambda **kwargs: {"operations": []},
    )
    monkeypatch.setattr(
        generate_module,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(kind="design"),
    )
    state = {
        "messages": [
            HumanMessage(content="给请假事由字段设置onChange事件，并把标题改成请假原因")
        ],
        "design_type": "form_design",
        "mode": "design",
        "current_form_data": {
            "formName": "员工请假申请单",
            "widgetList": [
                {
                    "type": "textarea",
                    "formItemFlag": True,
                    "options": {"name": "reason", "label": "请假事由"},
                }
            ],
        },
        "review_retry_count": 0,
    }

    result = generate_module.generate_node(state)

    assert result["intent"] == "clarification"
    message = result["design_output"]["message"]
    assert "不支持" in message
    assert "事件属性" in message
    assert "没有识别到" not in message
