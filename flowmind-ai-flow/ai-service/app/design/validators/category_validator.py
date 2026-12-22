"""
FlowMind 智能流程设计服务 - 分类校验器

在 JSON 层校验分类字段（category_design + flow_design basic 模式专属）。
"""

import re

from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)

CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")


class CategoryValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        errors: list[ValidationError] = []
        warnings: list[ValidationError] = []

        # basic 模式输出字段是 flow_name，兼容两种字段名
        name = output.get("category_name") or output.get("flow_name") or ""
        code = output.get("code", "") or ""
        remark = output.get("remark", "") or ""

        # CAT_C005: flow basic 只能选用已有分类。系统一个分类都没有时，
        # 模型无论输出什么编码都过不了校验，重试也不会变——直接给出可操作提示，
        # 避免退化成"反复未通过校验"这种无法据以修改需求的死循环报错。
        if (
            context.design_type == "flow_design"
            and context.mode == "basic"
            and context.categories_lookup_complete
            and not context.available_categories
        ):
            errors.append(
                ValidationError(
                    "CAT_C005",
                    "当前系统还没有流程分类，请先在「流程分类」中创建分类，再回来生成流程",
                )
            )
            return ValidationResult.from_errors(errors)

        # CAT_C001: category_name 长度 1-30 非空白
        if not name or not name.strip() or len(name) > 30:
            errors.append(
                ValidationError("CAT_C001", f"分类名称长度应为 1-30 且非空白: '{name}'")
            )

        # CAT_C002: code 命名规范
        uses_existing = context.design_type == "flow_design" and context.mode == "basic"
        existing_code = (
            resolve_category_code(code, context.available_categories)
            if uses_existing
            else None
        )
        creates_category = not uses_existing or (
            bool(output.get("category_name")) and existing_code is None
        )
        if not code or (creates_category and not CODE_PATTERN.fullmatch(code)):
            errors.append(
                ValidationError(
                    "CAT_C002", f"分类编码不符合 [a-z][a-z0-9_]* 规范: '{code}'"
                )
            )

        # CAT_C003: code 唯一性（依赖 available_categories，空则跳过）
        current_id = context.current_form_data.get(
            "categoryId", context.current_form_data.get("id")
        )
        current_code = context.current_form_data.get("code")
        if context.categories_lookup_complete and code:
            if context.design_type == "category_design":
                other_categories = [
                    category
                    for category in context.available_categories
                    if not _is_current_category(category, current_id, current_code)
                ]
                available_codes = _category_codes(other_categories)
                # 新建：code 不应已存在
                if code in available_codes:
                    errors.append(
                        ValidationError(
                            "CAT_C003", f"分类编码 '{code}' 已存在，请换一个"
                        )
                    )
            elif context.design_type == "flow_design" and context.mode == "basic":
                # 选用：code 应已存在
                if existing_code is None:
                    errors.append(
                        ValidationError(
                            "CAT_C003",
                            f"分类编码 '{code}' 不存在，请从 search_categories 结果中选择",
                        )
                    )

        # CAT_C004: remark 长度 ≤200
        if remark and len(remark) > 200:
            warnings.append(
                ValidationError(
                    "CAT_C004",
                    "备注长度超过 200 字",
                    severity=ValidationSeverity.WARNING,
                )
            )

        # CAT_C006: flow basic 的流程描述长度 ≤200（与前端表单 maxlength 一致）
        if context.design_type == "flow_design" and context.mode == "basic":
            description = output.get("description", "") or ""
            if len(description) > 200:
                errors.append(
                    ValidationError(
                        "CAT_C006",
                        f"流程描述不能超过 200 字（当前 {len(description)} 字），请提炼要点",
                    )
                )

        return ValidationResult.from_errors(errors + warnings)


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
