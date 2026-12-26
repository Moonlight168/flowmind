"""表单字段与属性能力校验测试。"""

from app.design.validators import FormFieldValidator, ValidatorContext
from app.design.validators.form.field import unsupported_form_property_message


def _ctx(design_type: str = "form_design", **kw) -> ValidatorContext:
    return ValidatorContext(design_type=design_type, **kw)


def test_form_bad_name():
    widgets = [
        {
            "type": "input",
            "formItemFlag": True,
            "options": {"name": "1bad", "label": "字段"},
        }
    ]
    result = FormFieldValidator().validate({"widgetList": widgets}, _ctx("form_design"))
    assert any(e.rule_id == "FORM_FF003" for e in result.errors)


def test_form_required_disabled_conflict():
    widgets = [
        {
            "type": "input",
            "formItemFlag": True,
            "options": {
                "name": "field1",
                "label": "字段",
                "required": True,
                "disabled": True,
            },
        }
    ]
    result = FormFieldValidator().validate({"widgetList": widgets}, _ctx("form_design"))
    assert any(e.rule_id == "FORM_FF005" for e in result.errors)


def test_form_nested_field_is_validated():
    widgets = [
        {
            "type": "card",
            "formItemFlag": False,
            "options": {},
            "widgetList": [
                {
                    "type": "input",
                    "formItemFlag": True,
                    "options": {"name": "1bad", "label": "字段"},
                }
            ],
        }
    ]
    result = FormFieldValidator().validate({"widgetList": widgets}, _ctx("form_design"))
    assert any(e.rule_id == "FORM_FF003" for e in result.errors)


def test_unknown_widget_option_is_rejected():
    widgets = [
        {
            "type": "input",
            "formItemFlag": True,
            "options": {"name": "amount", "label": "金额", "inventedProp": 1},
        }
    ]
    result = FormFieldValidator().validate({"widgetList": widgets}, _ctx("form_design"))
    assert any(
        e.rule_id == "FORM_FF011" and "inventedProp" in e.message for e in result.errors
    )


def test_unsupported_properties_produce_manual_hints_not_errors():
    widgets = [
        {
            "type": "input",
            "formItemFlag": True,
            "options": {
                "name": "amount",
                "label": "金额",
                "required": True,
                "customClass": "red",
                "maxLength": 20,
                "onChange": "alert(1)",
            },
        }
    ]
    result = FormFieldValidator().validate({"widgetList": widgets}, _ctx("form_design"))
    assert result.is_valid
    hint_map = {(hint["prop"]): hint["where"] for hint in result.manual_hints}
    assert set(hint_map) == {"customClass", "maxLength", "onChange"}
    assert hint_map["customClass"] == "常见属性 › 自定义 CSS 样式"
    assert hint_map["maxLength"].startswith("高级属性")
    assert hint_map["onChange"].startswith("事件属性")


def test_update_widget_only_validates_ai_changes_not_baseline_defaults():
    baseline_widget = {
        "id": "w1",
        "key": 1,
        "type": "input",
        "formItemFlag": True,
        "options": {
            "name": "amount",
            "label": "金额",
            "customClass": "legacy",
            "maxLength": 20,
            "onChange": "console.log(1)",
        },
    }
    output = {
        "widgetList": [baseline_widget],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "amount",
                "changes": {"options": {"label": "报销金额"}},
            }
        ],
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert result.is_valid
    assert result.manual_hints == []


def test_update_widget_unknown_option_is_rejected():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "amount", "label": "金额"},
            }
        ],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "amount",
                "changes": {"options": {"ghostProp": 1}},
            }
        ],
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert any(
        e.rule_id == "FORM_FF011" and "ghostProp" in e.message for e in result.errors
    )


def test_form_config_unknown_key_is_rejected_and_manual_key_hinted():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "title", "label": "标题"},
            }
        ],
        "operations": [
            {
                "op": "update_form_config",
                "changes": {"labelWidth": 100, "customClass": "x", "ghost": 1},
            }
        ],
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert any(
        e.rule_id == "FORM_FF012" and "ghost" in e.message for e in result.errors
    )
    assert any(hint["prop"] == "customClass" for hint in result.manual_hints)


def test_ambiguous_add_field_asks_instead_of_updating_existing_widget():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "reason", "label": "请假事由", "required": True},
            }
        ],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "reason",
                "changes": {"options": {"required": True}},
            }
        ],
    }
    context = _ctx(
        "form_design",
        user_input="在请假申请单中再加一个字段",
        current_form_data={
            "widgetList": [
                {
                    "type": "input",
                    "formItemFlag": True,
                    "options": {"name": "reason", "label": "请假事由"},
                }
            ]
        },
    )
    result = FormFieldValidator().validate(output, context)
    assert any(e.rule_id == "FORM_FF013" for e in result.errors)


def test_removing_missing_field_asks_instead_of_touching_other_widget():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "phone", "label": "手机号"},
            }
        ],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "phone",
                "changes": {"options": {"label": "手机号"}},
            }
        ],
    }
    context = _ctx(
        "form_design",
        user_input="删除备用联系电话字段",
        current_form_data={
            "widgetList": [
                {
                    "type": "input",
                    "formItemFlag": True,
                    "options": {"name": "phone", "label": "手机号"},
                }
            ]
        },
    )
    result = FormFieldValidator().validate(output, context)
    assert any(e.rule_id == "FORM_FF014" for e in result.errors)
    assert any("备用联系电话" in e.message for e in result.errors)


def test_missing_field_question_only_lists_visible_labels():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "employee_name", "label": "姓名"},
            },
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "leave_type", "label": "请假类型"},
            },
        ],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "leave_type",
                "changes": {"options": {"label": "请假类型"}},
            }
        ],
    }
    context = _ctx(
        "form_design",
        user_input="删除紧急联系人字段",
        current_form_data={"widgetList": output["widgetList"]},
    )
    result = FormFieldValidator().validate(output, context)
    errors = [e.message for e in result.errors if e.rule_id == "FORM_FF014"]
    assert errors
    assert "姓名、请假类型" in errors[0]
    assert "employee_name" not in errors[0]
    assert "leave_type" not in errors[0]


def test_unsupported_request_hints_even_when_model_emits_no_property():
    output = {
        "widgetList": [
            {
                "type": "textarea",
                "formItemFlag": True,
                "options": {"name": "reason", "label": "请假事由"},
            }
        ],
        "operations": [{"op": "update_form_config", "changes": {}}],
    }
    context = _ctx(
        "form_design",
        user_input="给请假事由字段生成自定义 CSS 样式和任意 JavaScript onchange 事件并直接执行",
        current_form_data={
            "widgetList": [
                {
                    "type": "textarea",
                    "formItemFlag": True,
                    "options": {"name": "reason", "label": "请假事由"},
                }
            ]
        },
    )
    result = FormFieldValidator().validate(output, context)
    assert result.is_valid
    assert {hint["prop"] for hint in result.manual_hints} >= {"customClass", "onChange"}
    assert any(hint["field"] == "请假事由" for hint in result.manual_hints)


def test_attachment_field_must_use_upload_widget():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "attachment", "label": "附件", "required": True},
            }
        ]
    }
    context = _ctx("form_design")
    result = FormFieldValidator().validate(output, context)
    assert any(e.rule_id == "FORM_FF015" for e in result.errors)

    output["widgetList"] = [
        {
            "type": "file-upload",
            "formItemFlag": True,
            "options": {"name": "attachment", "label": "附件", "required": True},
        }
    ]
    fixed = FormFieldValidator().validate(output, context)
    assert not any(e.rule_id == "FORM_FF015" for e in fixed.errors)


def test_global_css_and_font_color_request_is_explicitly_unsupported():
    message = unsupported_form_property_message("表单设置的全局css,字体都改成绿色给我")
    assert message is not None
    assert "不支持" in message
    assert "全局 CSS 或字体颜色" in message
    assert "表单设置 › 全局 CSS" in message
    assert "没有识别到" not in message


def test_photo_field_must_use_picture_upload_widget():
    output = {
        "widgetList": [
            {
                "type": "textarea",
                "formItemFlag": True,
                "options": {"name": "photo", "label": "上传照片"},
            }
        ]
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert any(
        e.rule_id == "FORM_FF015" and "picture-upload" in e.message
        for e in result.errors
    )


def test_container_title_with_attachment_word_is_not_upload_field():
    output = {
        "widgetList": [
            {
                "type": "tab",
                "formItemFlag": False,
                "options": {"name": "tabs"},
                "tabs": [
                    {
                        "title": "附件材料",
                        "widgetList": [
                            {
                                "type": "picture-upload",
                                "formItemFlag": True,
                                "options": {
                                    "name": "id_photo",
                                    "label": "身份证照片",
                                },
                            },
                            {
                                "type": "file-upload",
                                "formItemFlag": True,
                                "options": {
                                    "name": "proof_file",
                                    "label": "证明材料",
                                },
                            },
                        ],
                    }
                ],
            }
        ]
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert not any(e.rule_id == "FORM_FF015" for e in result.errors)


def test_custom_class_with_spaces_is_explicitly_unsupported():
    message = unsupported_form_property_message("给姓名组件加个自定义class为highlight")
    assert message is not None
    assert "不支持" in message
    assert "自定义 CSS 样式" in message
    assert "没有识别到" not in message


def test_max_length_request_adds_manual_hint_for_named_field():
    output = {
        "widgetList": [
            {
                "type": "input",
                "formItemFlag": True,
                "options": {"name": "name", "label": "姓名"},
            }
        ],
        "operations": [
            {
                "op": "update_widget",
                "widget_name": "name",
                "changes": {"options": {"placeholder": "请输入姓名"}},
            }
        ],
    }
    context = _ctx(
        "form_design",
        user_input="把姓名最大长度改为20，占位符改为请输入姓名",
        current_form_data={"widgetList": output["widgetList"]},
    )
    result = FormFieldValidator().validate(output, context)
    assert result.is_valid
    hint = next(h for h in result.manual_hints if h["prop"] == "maxLength")
    assert hint["field"] == "姓名"
    assert hint["where"].startswith("高级属性")


def test_pure_max_length_request_is_explicitly_unsupported():
    message = unsupported_form_property_message("把姓名最大长度改为20")
    assert message is not None
    assert "不支持" in message
    assert "最大长度" in message
    assert "姓名" in message
    assert "没有识别到" not in message


def test_new_widget_max_length_hint_uses_nearest_field_label():
    name_widget = {
        "type": "input",
        "formItemFlag": True,
        "options": {"name": "name", "label": "姓名", "required": True},
    }
    dept_widget = {
        "type": "select",
        "formItemFlag": True,
        "options": {
            "name": "dept",
            "label": "部门",
            "optionItems": [{"label": "研发部", "value": "rd"}],
        },
    }
    output = {
        "widgetList": [name_widget, dept_widget],
        "operations": [
            {"op": "add_widget", "widget": name_widget},
            {"op": "add_widget", "widget": dept_widget},
        ],
    }
    context = _ctx(
        "form_design",
        user_input="员工报名表：姓名（必填，最多20字）、部门（下拉）",
        current_form_data={"widgetList": []},
    )
    result = FormFieldValidator().validate(output, context)
    assert result.is_valid
    hint = next(h for h in result.manual_hints if h["prop"] == "maxLength")
    assert hint["field"] == "姓名"


def test_grid_implicit_columns_are_accepted():
    output = {
        "widgetList": [
            {
                "type": "grid",
                "formItemFlag": False,
                "options": {"name": "grid1"},
                "cols": [
                    {
                        "span": 12,
                        "widgetList": [
                            {
                                "type": "input",
                                "formItemFlag": True,
                                "options": {"name": "name", "label": "姓名"},
                            }
                        ],
                    }
                ],
            }
        ]
    }
    result = FormFieldValidator().validate(output, _ctx("form_design"))
    assert not any(e.rule_id == "FORM_FF010" for e in result.errors)
