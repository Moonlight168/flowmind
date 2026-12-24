"""流程分类设计校验器单元测试。"""

from app.design.validators import CategoryValidator, ValidatorContext


def _ctx(**kw) -> ValidatorContext:
    return ValidatorContext(design_type="category_design", mode="design", **kw)


def test_category_bad_code():
    result = CategoryValidator().validate(
        {"category_name": "请假", "code": "1bad"}, _ctx()
    )
    assert any(e.rule_id == "CAT_C002" for e in result.errors)


def test_category_edit_excludes_itself_and_allows_duplicate_name():
    result = CategoryValidator().validate(
        {"category_name": "通用审批", "code": "leave_v2"},
        _ctx(
            current_form_data={"categoryId": 7, "code": "leave"},
            categories_lookup_complete=True,
            available_categories=[
                {"categoryId": 7, "categoryName": "通用审批", "code": "leave_v2"},
                {"categoryId": 8, "categoryName": "通用审批", "code": "expense"},
            ],
        ),
    )
    assert result.is_valid


def test_category_edit_rejects_code_owned_by_another_category():
    result = CategoryValidator().validate(
        {"category_name": "请假", "code": "expense"},
        _ctx(
            current_form_data={"categoryId": 7, "code": "leave"},
            categories_lookup_complete=True,
            available_categories=[
                {"categoryId": 7, "categoryName": "请假", "code": "leave"},
                {"categoryId": 8, "categoryName": "报销", "code": "expense"},
            ],
        ),
    )
    assert any(error.rule_id == "CAT_C003" for error in result.errors)


def test_category_remark_over_200_is_warning_only():
    result = CategoryValidator().validate(
        {"category_name": "请假", "code": "leave", "remark": "备" * 201}, _ctx()
    )
    assert result.is_valid
    assert any(error.rule_id == "CAT_C004" for error in result.warnings)

def test_missing_category_info_asks_for_name_and_code():
    from app.design.validators.category import missing_category_info_message

    assert missing_category_info_message("帮我建个分类", {}) is not None
    assert missing_category_info_message("创建分类", {}) is not None
    assert (
        missing_category_info_message("创建一个采购管理分类，编码 purchase", {})
        is None
    )
    assert missing_category_info_message("修改名字", {"code": "leave"}) is None
