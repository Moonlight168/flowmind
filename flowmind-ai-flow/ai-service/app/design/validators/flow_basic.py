"""
FlowMind 智能流程设计服务 - 流程基本信息校验器

只校验「流程基本信息」（flow_design + mode=basic）：必须选用已有流程分类、
分类名/编码合法、流程描述不超过 200 字。
"""

import re

from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidatorContext,
)
from app.design.validators.category import CODE_PATTERN, resolve_category_code

_GENERIC_CATEGORY_NAME_RE = re.compile(
    r"^(?:不存在的?|没有的?|未知的?|随便的?|任意的?|其他|别的?|新的?|新|"
    r"未命名的?|演示用的?)(?:流程)?分类$|^(?:不存在|没有|未知|随便|任意)$"
)


class FlowBasicValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        errors: list[ValidationError] = []
        if context.categories_lookup_complete and not context.available_categories:
            errors.append(
                ValidationError(
                    "FLOW_B001",
                    "当前系统还没有流程分类，请先在「流程分类」中创建分类，再回来生成流程",
                )
            )
            return ValidationResult.from_errors(errors)

        name = output.get("category_name") or output.get("flow_name") or ""
        code = output.get("code", "") or ""
        if not name or not name.strip() or len(name) > 30:
            errors.append(
                ValidationError(
                    "FLOW_B002",
                    f"流程名称 / 分类名称长度应为 1-30 且非空白: '{name}'",
                )
            )

        existing_code = resolve_category_code(code, context.available_categories)
        creates_category = bool(output.get("category_name")) and existing_code is None
        if not code or (creates_category and not CODE_PATTERN.fullmatch(code)):
            errors.append(
                ValidationError(
                    "FLOW_B003",
                    f"分类编码不符合 [a-z][a-z0-9_]* 规范: '{code}'",
                )
            )
        elif context.categories_lookup_complete and existing_code is None:
            errors.append(
                ValidationError(
                    "FLOW_B004",
                    f"分类编码 '{code}' 不存在，请从 search_categories 结果中选择",
                )
            )

        category_name = str(output.get("category_name") or "").strip()
        if (
            creates_category
            and category_name
            and (
                category_name not in (context.user_input or "")
                or _GENERIC_CATEGORY_NAME_RE.fullmatch(category_name)
            )
        ):
            errors.append(
                ValidationError(
                    "FLOW_B006",
                    f"未找到匹配的流程分类，且不能按「{category_name}」自动新建分类",
                )
            )

        description = output.get("description", "") or ""
        if len(description) > 200:
            errors.append(
                ValidationError(
                    "FLOW_B005",
                    f"流程描述不能超过 200 字（当前 {len(description)} 字），请提炼要点",
                )
            )
        return ValidationResult.from_errors(errors)
