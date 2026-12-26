"""
FlowMind 智能流程设计服务 - 变更文案生成测试

build_change_report 把表单/流程模型的操作翻译成面向用户的摘要与明细，
按动作分组，每组一行。分类与流程基本信息走原有呈现，不经过这里。
"""

import json

from app.design.change_report import build_change_report
from app.design.form.vform3_transformer import transform_to_vform3
from app.design.operations import apply_design_operations


def _widget(name: str, label: str, **options) -> dict:
    return {
        "type": "input",
        "formItemFlag": True,
        "options": {"name": name, "label": label, **options},
    }


def _form_baseline(*widgets: dict) -> dict:
    return {"content": json.dumps({"widgetList": list(widgets)})}


def _lines(details: list[dict]) -> list[str]:
    """把 {label, detail} 还原成一行，便于按可读文本断言。"""
    return [f"{item['label']}：{item['detail']}" for item in details]


# ---------- 表单：整体替换 ----------


def test_form_replace_on_new_form_reports_generated_fields():
    result = {
        "widgetList": [
            _widget("applicant_name", "申请人"),
            _widget("leave_type", "请假类型"),
        ]
    }

    summary, details = build_change_report(
        "form_design", [{"op": "replace_form"}], {}, result
    )

    assert summary == "生成 2 个字段"
    assert details == [
        {"action": "replace", "label": "生成 2 个字段", "detail": "申请人、请假类型"}
    ]


def test_form_replace_on_existing_form_reports_scale_change():
    baseline = _form_baseline(_widget("a", "甲"), _widget("b", "乙"))
    result = {
        "widgetList": [_widget("a", "甲"), _widget("b", "乙"), _widget("c", "丙")]
    }

    summary, details = build_change_report(
        "form_design", [{"op": "replace_form"}], baseline, result
    )

    assert summary == "整体替换表单（2 → 3 个字段）"
    assert _lines(details) == ["整体替换表单（2 → 3 个字段）：甲、乙、丙"]


def test_many_fields_keep_the_name_list_for_preview():
    """整体替换也必须有可展开的字段明细，不能只显示摘要。"""
    result = {"widgetList": [_widget(f"f{i}", f"字段{i}") for i in range(10)]}

    summary, details = build_change_report(
        "form_design", [{"op": "replace_form"}], {}, result
    )

    assert summary == "生成 10 个字段"
    assert _lines(details) == [
        "生成 10 个字段：" + "、".join(f"字段{i}" for i in range(10))
    ]


# ---------- 表单：增量（按动作分组，一行一组）----------


def test_form_groups_each_action_into_one_line():
    operations = [
        {"op": "add_widget", "widget": _widget("attachment", "附件")},
        {"op": "add_widget", "widget": _widget("approver", "审批人")},
        {
            "op": "update_widget",
            "widget_name": "leave_reason",
            "changes": {"options": {"placeholder": "请详细说明"}},
        },
    ]
    baseline = _form_baseline(
        _widget("leave_reason", "请假事由", placeholder="请输入请假事由")
    )

    summary, details = build_change_report("form_design", operations, baseline, {})

    assert summary == "新增 2 个字段、修改 1 个字段"
    assert details == [
        {"action": "add", "label": "新增 2 个字段", "detail": "附件、审批人"},
        {
            "action": "update",
            "label": "修改 1 个字段",
            "detail": "请假事由 · 占位符 请输入请假事由 → 请详细说明",
        },
    ]


def test_update_reads_old_value_from_nested_baseline():
    operations = [
        {
            "op": "update_widget",
            "widget_name": "leave_type",
            "changes": {"options": {"defaultValue": "personal", "required": True}},
        }
    ]
    baseline = {
        "content": (
            '{"widgetList": [{"type": "grid", "cols": [{"widgetList": '
            '[{"options": {"name": "leave_type", "label": "请假类型", '
            '"defaultValue": "", "required": false}}]}]}]}'
        )
    }

    _, details = build_change_report("form_design", operations, baseline, {})

    assert _lines(details) == [
        "修改 1 个字段：请假类型 · 默认值 未设置 → personal、必填 否 → 是"
    ]


def test_flat_required_update_matches_vform_preview() -> None:
    widget = {
        "id": "textarea_1",
        "key": 1,
        "type": "textarea",
        "options": {"name": "reason", "label": "请假事由", "required": True},
    }
    baseline = {"widgetList": [widget]}
    operations = [
        {"op": "update_widget", "widget_name": "reason", "changes": {"required": False}}
    ]
    materialized = apply_design_operations("form_design", baseline, operations)
    preview = transform_to_vform3(materialized, baseline)

    assert preview["widgetList"][0]["options"]["required"] is False
    assert _lines(
        build_change_report("form_design", operations, baseline, preview)[1]
    ) == ["修改 1 个字段：请假事由 · 必填 是 → 否"]
    assert build_change_report("form_design", operations, baseline, baseline) == (
        "未修改字段",
        [],
    )


def test_remove_and_move_use_baseline_label_and_group_separately():
    operations = [
        {"op": "remove_widget", "widget_name": "old_field"},
        {"op": "move_widget", "widget_name": "leave_reason"},
    ]
    baseline = _form_baseline(
        _widget("old_field", "旧字段"), _widget("leave_reason", "请假事由")
    )

    summary, details = build_change_report("form_design", operations, baseline, {})

    assert summary == "删除 1 个字段、调整 1 个字段位置"
    assert details == [
        {"action": "remove", "label": "删除 1 个字段", "detail": "旧字段"},
        {"action": "move", "label": "调整 1 个字段位置", "detail": "请假事由"},
    ]


def test_widget_missing_from_baseline_falls_back_to_field_name():
    _, details = build_change_report(
        "form_design", [{"op": "remove_widget", "widget_name": "ghost"}], {}, {}
    )

    assert _lines(details) == ["删除 1 个字段：ghost"]


# ---------- 流程模型 ----------


def test_flow_replace_reports_scale_change():
    baseline = {"nodes": [{"id": "s", "name": "开始"}, {"id": "e", "name": "结束"}]}
    result = {
        "nodes": [
            {"id": "s", "name": "开始"},
            {"id": "m", "name": "主管审批"},
            {"id": "e", "name": "结束"},
        ]
    }

    summary, details = build_change_report(
        "flow_design", [{"op": "replace_graph"}], baseline, result
    )

    assert summary == "整体替换流程图（2 → 3 个节点）"
    assert _lines(details) == ["整体替换流程图（2 → 3 个节点）：开始、主管审批、结束"]


def test_flow_groups_nodes_and_edges_separately():
    operations = [
        {"op": "add_node", "node": {"id": "finance", "name": "财务审批"}},
        {"op": "add_edge", "edge": {"source": "a", "target": "b"}},
        {"op": "update_node", "node_id": "manager", "changes": {"name": "主管复核"}},
    ]
    baseline = {"nodes": [{"id": "manager", "name": "主管审批"}], "edges": []}

    summary, details = build_change_report("flow_design", operations, baseline, {})

    assert summary == "新增 1 个节点、修改 1 个节点、新增 1 条连线"
    assert details == [
        {"action": "add", "label": "新增 1 个节点", "detail": "财务审批"},
        {
            "action": "update",
            "label": "修改 1 个节点",
            "detail": "主管审批 · 名称 主管审批 → 主管复核",
        },
        {"action": "add", "label": "新增 1 条连线", "detail": "a → b"},
    ]


def test_flow_edge_prefers_name():
    _, details = build_change_report(
        "flow_design",
        [{"op": "remove_edge", "edge": {"name": "驳回", "source": "a", "target": "b"}}],
        {},
        {},
    )

    assert _lines(details) == ["删除 1 条连线：驳回"]


def test_flow_node_preview_summarizes_runtime_configuration():
    _, details = build_change_report(
        "flow_design",
        [
            {
                "op": "add_node",
                "node": {
                    "id": "manager",
                    "name": "直属主管审批",
                    "form_key": "key_12",
                    "candidate_groups": ["ROLE_MANAGER"],
                    "multi_instance": {"collection": "managers"},
                    "task_listeners": [{"event": "create"}],
                    "execution_listeners": [{"event": "start"}],
                    "priority": 50,
                },
            }
        ],
        {},
        {},
    )

    assert details[0]["detail"] == (
        "直属主管审批（已绑定表单、候选审批人、多实例、任务监听器1个、"
        "执行监听器1个、时限配置）"
    )


def test_flow_assignment_preview_uses_business_labels_and_role_name():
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
        ]
    }
    operations = [
        {
            "op": "update_node",
            "node_id": "manager",
            "changes": {
                "assignee": None,
                "text": "超级管理员",
                "data_type": "ROLE",
                "candidate_groups": ["ROLE1"],
            },
        }
    ]

    _, details = build_change_report("flow_design", operations, baseline, {})

    assert details == [
        {
            "action": "update",
            "label": "修改 1 个节点",
            "detail": (
                "直属主管审批 · 审批方式 发起人 → 角色、候选角色 未设置 → 超级管理员"
            ),
        }
    ]


def test_form_replace_preview_summarizes_required_and_options():
    result = {
        "widgetList": [
            _widget("reason", "审批意见", required=True),
            _widget(
                "result", "审批结论", optionItems=[{"label": "通过"}, {"label": "驳回"}]
            ),
        ]
    }

    _, details = build_change_report(
        "form_design", [{"op": "replace_form"}], {}, result
    )

    assert details[0]["detail"] == "审批意见（必填）、审批结论（2个选项）"


def test_form_option_items_change_summarizes_added_labels_instead_of_dicts():
    old_options = [
        {"label": "年假", "value": "annual"},
        {"label": "事假", "value": "personal"},
        {"label": "病假", "value": "sick"},
        {"label": "调休", "value": "compensatory"},
    ]
    new_options = [
        *old_options,
        {"label": "婚假", "value": "marriage"},
        {"label": "产假", "value": "maternity"},
        {"label": "陪产假", "value": "paternity"},
        {"label": "丧假", "value": "funeral"},
        {"label": "工伤假", "value": "injury"},
    ]
    baseline = _form_baseline(
        _widget("leave_type", "请假类型", optionItems=old_options)
    )
    operations = [
        {
            "op": "update_widget",
            "widget_name": "leave_type",
            "changes": {"options": {"optionItems": new_options}},
        }
    ]

    _, details = build_change_report("form_design", operations, baseline, {})

    assert _lines(details) == [
        "修改 1 个字段：请假类型 · 选项 新增 婚假、产假、陪产假、丧假、工伤假"
    ]


def test_form_option_items_change_handles_remove_replace_and_truncate():
    old_options = [
        {"label": "年假", "value": "annual"},
        {"label": "事假", "value": "personal"},
        {"label": "病假", "value": "sick"},
    ]
    new_options = [
        {"label": "年假", "value": "annual"},
        {"label": "年休假", "value": "annualized"},
        {"label": "婚假", "value": "marriage"},
        {"label": "产假", "value": "maternity"},
        {"label": "陪产假", "value": "paternity"},
        {"label": "丧假", "value": "funeral"},
        {"label": "工伤假", "value": "injury"},
        {"label": "调休", "value": "compensatory"},
    ]
    baseline = _form_baseline(
        _widget("leave_type", "请假类型", optionItems=old_options)
    )
    operations = [
        {
            "op": "update_widget",
            "widget_name": "leave_type",
            "changes": {"options": {"optionItems": new_options}},
        }
    ]

    _, details = build_change_report("form_design", operations, baseline, {})
    detail = _lines(details)[0]
    assert "{'label'" not in detail
    assert "删除 事假、病假" in detail
    assert "新增 年休假、婚假、产假、陪产假、丧假、工伤假 等7项" in detail


def test_form_long_nested_value_is_compact_and_not_python_dict_repr():
    baseline = _form_baseline(
        _widget("leave_days", "请假天数", defaultValue=0, validation=[])
    )
    new_validation = [
        {"required": True, "message": "请假天数不能为空", "trigger": "blur"},
        {
            "min": 1,
            "max": 30,
            "message": "请假天数需在 1 到 30 天之间",
            "trigger": "change",
        },
    ]
    operations = [
        {
            "op": "update_widget",
            "widget_name": "leave_days",
            "changes": {"options": {"defaultValue": 1, "validation": new_validation}},
        }
    ]

    _, details = build_change_report("form_design", operations, baseline, {})
    detail = _lines(details)[0]
    assert "默认值 0 → 1" in detail
    assert "{'required'" not in detail
    assert len(detail) <= 120


def test_display_widgets_use_friendly_names_and_component_unit():
    result = {
        "widgetList": [
            _widget("project_name", "项目名称"),
            {
                "type": "static-text",
                "formItemFlag": False,
                "options": {"name": "notice_text", "textContent": "请如实填写评估信息"},
            },
            {
                "type": "divider",
                "formItemFlag": False,
                "options": {"name": "divider_line", "label": ""},
            },
            {
                "type": "button",
                "formItemFlag": False,
                "options": {"name": "submit_btn", "label": "提交"},
            },
        ]
    }
    operations = [
        {"op": "add_widget", "widget": widget} for widget in result["widgetList"]
    ]

    summary, details = build_change_report("form_design", operations, {}, result)

    assert summary == "新增 4 个组件"
    assert details == [
        {
            "action": "add",
            "label": "新增 4 个组件",
            "detail": "项目名称、说明文字「请如实填写评估信息」、分隔线、提交按钮",
        }
    ]
    assert "static_text" not in details[0]["detail"]
    assert "divider" not in details[0]["detail"]


def test_validation_hint_attribute_has_chinese_label():
    baseline = _form_baseline(_widget("name", "姓名", validationHint=""))
    operations = [
        {
            "op": "update_widget",
            "widget_name": "name",
            "changes": {"options": {"validationHint": "最多输入20个字符"}},
        }
    ]

    _, details = build_change_report("form_design", operations, baseline, {})

    assert _lines(details) == [
        "修改 1 个字段：姓名 · 校验提示 未设置 → 最多输入20个字符"
    ]


def test_flow_assignee_update_reads_existing_assignee_when_text_absent():
    baseline = {
        "nodes": [
            {
                "id": "manager",
                "type": "USER_TASK",
                "name": "直属主管审批",
                "assignee": "12",
                "data_type": "USERS",
            }
        ]
    }
    operations = [
        {
            "op": "update_node",
            "node_id": "manager",
            "changes": {"assignee": "10", "data_type": "USERS"},
        }
    ]

    _, details = build_change_report("flow_design", operations, baseline, {})

    assert _lines(details) == ["修改 1 个节点：直属主管审批 · 审批人 12 → 10"]


def test_flow_noop_update_is_not_reported_as_change():
    baseline = {
        "nodes": [
            {
                "id": "director",
                "type": "USER_TASK",
                "name": "研发总监初审",
                "assignee": "10",
                "data_type": "USERS",
                "text": "陈志远",
            }
        ]
    }
    operations = [
        {
            "op": "update_node",
            "node_id": "director",
            "changes": {"assignee": "10", "data_type": "USERS", "text": "陈志远"},
        }
    ]

    assert build_change_report("flow_design", operations, baseline, {}) == (
        "未修改节点",
        [],
    )


def test_update_form_config_is_reported_in_summary_and_details():
    baseline = {
        "formName": "员工信息登记表",
        "formConfig": {"labelWidth": 80, "labelPosition": "left"},
        "widgetList": [_widget("name", "姓名")],
    }
    operations = [
        {
            "op": "update_form_config",
            "changes": {
                "labelWidth": 120,
                "labelPosition": "top",
                "size": "small",
            },
        }
    ]
    result = {
        "formConfig": {
            "labelWidth": 120,
            "labelPosition": "top",
            "size": "small",
        }
    }

    summary, details = build_change_report("form_design", operations, baseline, result)

    assert summary == "修改 3 项表单设置"
    assert details == [
        {
            "action": "update",
            "label": "修改 3 项表单设置",
            "detail": (
                "表单设置 · 标签宽度 80 → 120、标签位置 左侧 → 顶部、"
                "组件尺寸 未设置 → 小"
            ),
        }
    ]


def test_tab_container_summary_uses_pane_titles_not_internal_name():
    tab = {
        "type": "tab",
        "formItemFlag": False,
        "options": {"name": "tabBasicInfo"},
        "tabs": [
            {"title": "基本信息", "widgetList": []},
            {"label": "附件材料", "widgetList": []},
        ],
    }
    operations = [{"op": "add_widget", "widget": tab}]

    _, details = build_change_report(
        "form_design", operations, {}, {"widgetList": [tab]}
    )

    assert _lines(details) == ["新增 1 个组件：标签页「基本信息、附件材料」"]
    assert "tabBasicInfo" not in _lines(details)[0]
