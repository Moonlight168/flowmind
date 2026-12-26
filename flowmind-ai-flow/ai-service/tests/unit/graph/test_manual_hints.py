"""AI 不支持属性的手动设置提示：校验管线 → finalize 回复贯通测试。"""

from app.design.validators import (
    FormFieldValidator,
    ValidatorContext,
    ValidatorPipeline,
)
from app.graph.nodes.finalize import finalize_node


def _form_output() -> dict:
    widget = {
        "type": "input",
        "formItemFlag": True,
        "options": {"name": "amount", "label": "金额", "customClass": "red"},
    }
    return {
        "widgetList": [widget],
        "operations": [{"op": "add_widget", "widget": widget}],
    }


def test_pipeline_keeps_manual_hints_for_unsupported_property():
    pipeline = ValidatorPipeline([FormFieldValidator()])
    result = pipeline.run(
        _form_output(), ValidatorContext(design_type="form_design", mode="design")
    )
    assert result.is_valid
    assert any(hint["prop"] == "customClass" for hint in result.manual_hints)


def test_finalize_message_lists_manual_hint_to_user():
    review = {
        "passed": True,
        "errors": [],
        "suggestions": [],
        "manual_hints": [
            {
                "field": "amount",
                "prop": "customClass",
                "where": "常见属性 › 自定义 CSS 样式",
            }
        ],
    }
    state = {
        "design_type": "form_design",
        "mode": "design",
        "intent": "success",
        "current_form_data": {},
        "design_output": {
            **_form_output(),
            "form_name": "报销",
            "operation_count": 1,
            "review": review,
        },
    }
    result = finalize_node(state)["design_output"]
    assert result["status"] == "ready"
    assert "以下属性不支持 AI 生成，请在设计器中手动设置" in result["message"]
    assert "amount 的 customClass" in result["message"]
    assert "常见属性 › 自定义 CSS 样式" in result["message"]
