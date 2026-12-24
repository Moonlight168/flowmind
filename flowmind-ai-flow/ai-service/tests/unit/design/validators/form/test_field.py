"""表单字段与属性能力校验测试。"""

from app.design.validators import FormFieldValidator, ValidatorContext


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
