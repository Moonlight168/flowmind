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
    message = unsupported_form_property_message(
        "表单设置的全局css,字体都改成绿色给我"
    )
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
