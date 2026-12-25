"""VForm3 transformation and validation regression tests."""

import pytest

from app.design.form.vform3_transformer import transform_to_vform3
from app.design.validators import FormFieldValidator, ValidatorContext


def test_existing_widget_identity_and_options_are_preserved():
    existing = {
        "id": "input-existing",
        "key": 12345,
        "type": "input",
        "formItemFlag": True,
        "options": {"name": "reason", "label": "原因", "customClass": "wide"},
    }
    result = transform_to_vform3(
        {"form_name": "请假", "widgetList": [existing], "formConfig": {}},
        {"formId": 9, "widgetList": [existing], "formConfig": {}},
    )
    assert result["widgetList"][0] == existing
    assert result["formId"] == 9


def test_display_widget_is_not_a_form_item():
    result = transform_to_vform3(
        {
            "form_name": "说明",
            "widgetList": [
                {
                    "type": "static-text",
                    "formItemFlag": False,
                    "options": {
                        "name": "notice",
                        "label": "说明",
                        "textContent": "请填写",
                    },
                }
            ],
        }
    )
    assert result["widgetList"][0]["formItemFlag"] is False


def test_unknown_widget_type_is_rejected_by_business_validation():
    result = FormFieldValidator().validate(
        {
            "widgetList": [
                {
                    "type": "invented-widget",
                    "formItemFlag": True,
                    "options": {"name": "invented", "label": "未知"},
                }
            ]
        },
        ValidatorContext(design_type="form_design"),
    )
    assert any(error.rule_id == "FORM_FF009" for error in result.errors)


def test_transformer_refuses_unknown_widget_type():
    with pytest.raises(ValueError, match="不支持的 VForm3 组件"):
        transform_to_vform3(
            {
                "form_name": "错误",
                "widgetList": [
                    {
                        "type": "invented-widget",
                        "formItemFlag": True,
                        "options": {"name": "invented", "label": "未知"},
                    }
                ],
            }
        )


def test_tab_simplified_page_labels_are_preserved():
    result = transform_to_vform3(
        {
            "form_name": "资料登记",
            "widgetList": [
                {
                    "type": "tab",
                    "formItemFlag": False,
                    "options": {"name": "tabs"},
                    "tabs": [
                        {"title": "基本信息", "widgetList": []},
                        {"label": "附件材料", "widgetList": []},
                    ],
                }
            ],
        }
    )
    tabs = result["widgetList"][0]["tabs"]
    assert [tab["options"]["label"] for tab in tabs] == ["基本信息", "附件材料"]


def test_tab_nested_widgets_are_preserved():
    nested = {
        "type": "input",
        "formItemFlag": True,
        "options": {"name": "reason", "label": "原因"},
    }
    result = transform_to_vform3(
        {
            "form_name": "请假",
            "widgetList": [
                {
                    "type": "tab",
                    "formItemFlag": False,
                    "options": {},
                    "tabs": [{"options": {"label": "申请"}, "widgetList": [nested]}],
                }
            ],
        }
    )

    assert (
        result["widgetList"][0]["tabs"][0]["widgetList"][0]["options"]["name"]
        == "reason"
    )


def test_all_catalog_widgets_transform_with_full_options():
    from app.design.catalog.vform3_widgets import WIDGETS

    for widget_type, spec in WIDGETS.items():
        result = transform_to_vform3(
            {
                "form_name": "全量",
                "widgetList": [
                    {
                        "type": widget_type,
                        "formItemFlag": spec.get("formItemFlag", False),
                        "options": {},
                    }
                ],
            }
        )
        widget = result["widgetList"][0]
        assert widget["type"] == widget_type
        assert widget["icon"] == spec["icon"]
        assert list(widget["options"]) == list(spec["options"])
    tab_result = transform_to_vform3(
        {
            "form_name": "tabs",
            "widgetList": [{"type": "tab", "options": {}, "tabs": [{}]}],
        }
    )
    assert tab_result["widgetList"][0]["displayType"] == "border-card"


def test_form_config_only_accepts_supported_ai_fields_without_polluting_current():
    current = {
        "formId": 9,
        "formConfig": {
            "customClass": "legacy-class",
            "cssCode": ".legacy{color:blue}",
            "onFormMounted": "console.log('old')",
            "labelWidth": 80,
        },
    }
    result = transform_to_vform3(
        {
            "form_name": "请假",
            "widgetList": [],
            "formConfig": {
                "labelWidth": 120,
                "refName": "leaveForm",
                "functions": "function onLoad(){}",
                "cssCode": ".box{color:red}",
                "customClass": "injected-class",
                "onFormCreated": "alert(1)",
                "unknownKey": "x",
            },
        },
        current,
    )
    config = result["formConfig"]
    assert config["labelWidth"] == 120
    assert config["refName"] == "leaveForm"
    assert config["functions"] == "function onLoad(){}"
    assert config["cssCode"] == ".legacy{color:blue}"
    assert config["customClass"] == "legacy-class"
    assert config["onFormMounted"] == "console.log('old')"
    assert config["onFormCreated"] == ""
    assert "unknownKey" not in config


def test_grid_implicit_columns_are_normalized_to_grid_col():
    result = transform_to_vform3(
        {
            "form_name": "合同初审",
            "widgetList": [
                {
                    "type": "grid",
                    "formItemFlag": False,
                    "options": {"gutter": 12},
                    "cols": [
                        {
                            "span": 12,
                            "widgetList": [
                                {
                                    "type": "input",
                                    "formItemFlag": True,
                                    "options": {
                                        "name": "contract_name",
                                        "label": "合同名称",
                                    },
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    )
    col = result["widgetList"][0]["cols"][0]
    assert col["type"] == "grid-col"
    assert col["options"]["span"] == 12
    assert col["widgetList"][0]["options"]["name"] == "contract_name"
