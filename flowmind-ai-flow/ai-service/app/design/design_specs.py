"""表 A：AI 设计能力注册表（4 种设计）。

每一行把一种「设计类型 + 模式」需要的全部差异集中起来：
提示词任务、结构化输出 schema、检索工具、校验器、需要预取的权威数据。
对外协议仍是 design_type（flow_design / form_design / category_design）+ mode，
`resolve_spec` 负责把 flow_design + mode 归一为 flow_basic / flow_model 两行。
"""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.config.llm_task import Task
from app.design.tools import (
    search_categories,
    search_flow_models,
    search_forms,
    search_roles,
    search_users,
)
from app.design.validators import (
    BaselineValidator,
    BPMNXMLValidator,
    CategoryValidator,
    FlowBasicValidator,
    FlowGraphValidator,
    FormFieldValidator,
    Validator,
    VForm3Validator,
)
from app.domain.design_models import (
    BasicDesign,
    CategoryDesign,
    FlowDesign,
    FormDesign,
)

FLOW_BASIC = "flow_basic"
FLOW_MODEL = "flow_model"
FORM = "form"
CATEGORY = "category"


@dataclass(frozen=True)
class DesignSpec:
    """一种 AI 设计的完整能力定义。"""

    key: str
    design_type: str
    mode: str
    task: Task
    schema: type[BaseModel]
    tools: tuple[Any, ...]
    validators: tuple[Validator, ...]
    lookups: frozenset[str]


DESIGN_SPECS: dict[str, DesignSpec] = {
    FLOW_BASIC: DesignSpec(
        key=FLOW_BASIC,
        design_type="flow_design",
        mode="basic",
        task=Task.FLOW_DESIGN_BASIC,
        schema=BasicDesign,
        tools=(search_categories,),
        validators=(FlowBasicValidator(),),
        lookups=frozenset({"categories"}),
    ),
    FLOW_MODEL: DesignSpec(
        key=FLOW_MODEL,
        design_type="flow_design",
        mode="design",
        task=Task.FLOW_DESIGN,
        schema=FlowDesign,
        tools=(search_categories, search_forms, search_roles, search_users, search_flow_models),
        validators=(BaselineValidator(), FlowGraphValidator(), BPMNXMLValidator()),
        lookups=frozenset({"forms", "roles"}),
    ),
    FORM: DesignSpec(
        key=FORM,
        design_type="form_design",
        mode="design",
        task=Task.FORM_DESIGN,
        schema=FormDesign,
        tools=(search_forms,),
        validators=(BaselineValidator(), FormFieldValidator(), VForm3Validator()),
        lookups=frozenset(),
    ),
    CATEGORY: DesignSpec(
        key=CATEGORY,
        design_type="category_design",
        mode="design",
        task=Task.CATEGORY_DESIGN,
        schema=CategoryDesign,
        tools=(search_categories,),
        validators=(CategoryValidator(),),
        lookups=frozenset({"categories"}),
    ),
}


def get_spec(design_type: str, mode: str = "design") -> DesignSpec | None:
    """按对外 design_type + mode 查表，未知类型返回 None。"""
    if design_type == "flow_design":
        key = FLOW_BASIC if mode == "basic" else FLOW_MODEL
    elif design_type == "form_design":
        key = FORM
    elif design_type == "category_design":
        key = CATEGORY
    else:
        return None
    return DESIGN_SPECS.get(key)


def resolve_spec(design_type: str, mode: str = "design") -> DesignSpec:
    """查表，未知类型抛 ValueError。"""
    spec = get_spec(design_type, mode)
    if spec is None:
        raise ValueError(f"不支持的设计类型: {design_type}")
    return spec
