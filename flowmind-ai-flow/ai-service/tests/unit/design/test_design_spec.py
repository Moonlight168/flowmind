"""
FlowMind 智能流程设计服务 - 表 A 设计能力注册表单元测试
"""

import pytest

from app.config.llm_task import Task
from app.design.design_specs import DESIGN_SPECS, get_spec, resolve_spec
from app.domain.design_models import (
    BasicDesign,
    CategoryDesign,
    FlowDesign,
    FormDesign,
)


def test_specs_has_four_designs():
    assert set(DESIGN_SPECS) == {"flow_basic", "flow_model", "form", "category"}
    for spec in DESIGN_SPECS.values():
        assert spec.task and spec.schema and spec.validators
        assert isinstance(spec.lookups, frozenset)


def test_resolve_spec_normalizes_flow_mode():
    assert resolve_spec("flow_design", "basic").key == "flow_basic"
    assert resolve_spec("flow_design", "design").key == "flow_model"
    assert resolve_spec("form_design").key == "form"
    assert resolve_spec("category_design").key == "category"


def test_resolve_spec_rejects_unknown_type():
    assert get_spec("unknown") is None
    with pytest.raises(ValueError, match="不支持的设计类型"):
        resolve_spec("unknown")


def test_flow_basic_spec():
    spec = resolve_spec("flow_design", "basic")
    assert spec.task is Task.FLOW_DESIGN_BASIC
    assert spec.schema is BasicDesign
    assert {tool.name for tool in spec.tools} == {"search_categories"}
    assert spec.lookups == frozenset({"categories"})


def test_flow_model_spec():
    spec = resolve_spec("flow_design", "design")
    assert spec.task is Task.FLOW_DESIGN
    assert spec.schema is FlowDesign
    tools = {tool.name for tool in spec.tools}
    assert tools == {
        "search_categories",
        "search_forms",
        "search_roles",
        "search_users",
        "search_flow_models",
    }
    assert spec.lookups == frozenset({"forms", "roles"})


def test_form_spec():
    spec = resolve_spec("form_design")
    assert spec.task is Task.FORM_DESIGN
    assert spec.schema is FormDesign
    assert {tool.name for tool in spec.tools} == {"search_forms"}
    assert spec.lookups == frozenset()


def test_category_spec():
    spec = resolve_spec("category_design")
    assert spec.task is Task.CATEGORY_DESIGN
    assert spec.schema is CategoryDesign
    assert {tool.name for tool in spec.tools} == {"search_categories"}
    assert spec.lookups == frozenset({"categories"})
