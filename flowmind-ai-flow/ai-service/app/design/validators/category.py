"""
FlowMind 智能流程设计服务 - 流程分类校验器

只校验「流程分类设计」（category_design）：新建/编辑分类的名称、编码、备注。
流程基本信息选用已有分类的规则在 flow_basic.py。
"""

import re

from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)

CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_CATEGORY_FILLER_RE = re.compile(
    r"帮我|帮忙|请|创建|新建|建立|设计|修改|编辑|添加|新增|做|建|一个|一下|个|"
    r"分类|吧|的"
)
_PUNCTUATION_RE = re.compile(r"[\s，,。.!！?？、:：;；\"'“”‘’（）()]")


class CategoryValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        errors: list[ValidationError] = []
        warnings: list[ValidationError] = []
        name = output.get("category_name") or output.get("flow_name") or ""
        code = output.get("code", "") or ""
        remark = output.get("remark", "") or ""

        # CAT_C001: category_name 长度 1-30 非空白
        if not name or not name.strip() or len(name) > 30:
            errors.append(
                ValidationError("CAT_C001", f"分类名称长度应为 1-30 且非空白: '{name}'")
            )

        # CAT_C002: code 命名规范
        if not code or not CODE_PATTERN.fullmatch(code):
            errors.append(
                ValidationError(
                    "CAT_C002", f"分类编码不符合 [a-z][a-z0-9_]* 规范: '{code}'"
                )
            )

        # CAT_C003: code 不能与其他分类重复（依赖 available_categories，空则跳过）
        current_id = context.current_form_data.get(
            "categoryId", context.current_form_data.get("id")
        )
        current_code = context.current_form_data.get("code")
        if context.categories_lookup_complete and code:
            other_categories = [
                category
                for category in context.available_categories
                if not _is_current_category(category, current_id, current_code)
            ]
            if code in _category_codes(other_categories):
                errors.append(
                    ValidationError("CAT_C003", f"分类编码 '{code}' 已存在，请换一个")
                )

        # CAT_C004: remark 长度 ≤200（仅告警）
        if remark and len(remark) > 200:
            warnings.append(
                ValidationError(
                    "CAT_C004",
                    "备注长度超过 200 字",
                    severity=ValidationSeverity.WARNING,
                )
            )
        return ValidationResult.from_errors(errors + warnings)


def missing_category_info_message(
    user_input: str, current_form_data: dict
) -> str | None:
    """用户只说“帮我建个分类”时，先追问分类名称和编码。"""
    if current_form_data.get("category_name") or current_form_data.get("code"):
        return None
    text = (user_input or "").strip()
    if not text:
        return None
    remainder = _PUNCTUATION_RE.sub("", _CATEGORY_FILLER_RE.sub("", text))
    if remainder:
        return None
    return "请告诉我分类名称和编码，例如：采购管理，编码 purchase_management。"


def _is_current_category(
    category: dict, current_id: object | None, current_code: object | None
) -> bool:
    category_id = category.get("categoryId", category.get("id"))
    if current_id is not None and category_id is not None:
        return str(category_id) == str(current_id)
    return current_code is not None and str(category.get("code")) == str(current_code)


def _category_codes(categories: list[dict]) -> set[str]:
    return {
        str(category.get("code"))
        for category in categories
        if category.get("code") is not None
    }


def resolve_category_code(code: str, categories: list[dict]) -> str | None:
    """优先精确匹配，其次接受唯一的大小写等价编码。"""
    candidates = _category_codes(categories)
    code = code.strip()
    if code in candidates:
        return code
    matches = [stored for stored in candidates if stored.casefold() == code.casefold()]
    return matches[0] if len(matches) == 1 else None
