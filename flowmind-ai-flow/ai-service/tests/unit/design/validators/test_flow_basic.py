"""流程基本信息校验器单元测试（选用已有流程分类）。"""

from app.design.validators import FlowBasicValidator, ValidatorContext


def _ctx(**kw) -> ValidatorContext:
    return ValidatorContext(design_type="flow_design", mode="basic", **kw)


def test_basic_flow_can_reuse_uppercase_category_code():
    context = _ctx(
        categories_lookup_complete=True,
        available_categories=[{"code": "GENERAL", "categoryName": "通用流程"}],
    )
    assert (
        FlowBasicValidator()
        .validate({"flow_name": "访客登记", "code": "GENERAL"}, context)
        .is_valid
    )
    assert (
        FlowBasicValidator()
        .validate({"flow_name": "访客登记", "code": "general"}, context)
        .is_valid
    )


def test_flow_basic_category_must_come_from_authoritative_list():
    result = FlowBasicValidator().validate(
        {"flow_name": "报销", "code": "invented"},
        _ctx(
            categories_lookup_complete=True,
            available_categories=[{"categoryId": 1, "code": "leave"}],
        ),
    )
    assert any(e.rule_id == "FLOW_B004" for e in result.errors)


def test_flow_basic_without_any_category_reports_actionable_hint():
    result = FlowBasicValidator().validate(
        {"flow_name": "报销", "code": ""},
        _ctx(categories_lookup_complete=True, available_categories=[]),
    )
    assert any(e.rule_id == "FLOW_B001" for e in result.errors)
    assert not any(e.rule_id == "FLOW_B003" for e in result.errors)


def test_flow_basic_description_over_200_chars_is_rejected():
    result = FlowBasicValidator().validate(
        {"flow_name": "报销", "code": "leave", "description": "描" * 201},
        _ctx(
            categories_lookup_complete=True,
            available_categories=[{"categoryId": 1, "code": "leave"}],
        ),
    )
    assert any(e.rule_id == "FLOW_B005" for e in result.errors)


def test_flow_basic_description_at_200_chars_is_allowed():
    result = FlowBasicValidator().validate(
        {"flow_name": "报销", "code": "leave", "description": "描" * 200},
        _ctx(
            categories_lookup_complete=True,
            available_categories=[{"categoryId": 1, "code": "leave"}],
        ),
    )
    assert not any(e.rule_id == "FLOW_B005" for e in result.errors)
