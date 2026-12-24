"""流程节点 / 连线能力表测试。"""

from app.design.catalog.flow_nodes import EDGE_FIELDS, NODE_FIELDS, NODE_TYPES
from app.design.catalog.flow_schema import (
    flow_fields_prompt,
    validate_edge_fields,
    validate_node_fields,
)
from app.domain.design_models import FlowEdge, FlowNode


def test_node_catalog_matches_flow_node_model():
    assert set(NODE_FIELDS) == set(FlowNode.model_fields)
    assert len(NODE_TYPES) == 9
    for node_type in NODE_TYPES:
        assert node_type in FlowNode.model_fields["type"].annotation.__args__


def test_edge_catalog_matches_flow_edge_model():
    assert set(EDGE_FIELDS) == set(FlowEdge.model_fields)


def test_validate_node_and_edge_fields_reports_unknown_keys():
    assert validate_node_fields({"id": "a", "type": "START_EVENT", "ghost": 1}) == [
        "ghost"
    ]
    assert validate_edge_fields({"source": "a", "target": "b", "ghost": 1}) == ["ghost"]
    assert validate_node_fields({"id": "a", "type": "START_EVENT"}) == []
    assert validate_edge_fields({"source": "a", "target": "b"}) == []


def test_flow_fields_prompt_lists_types_and_fields():
    prompt = flow_fields_prompt()
    assert "START_EVENT" in prompt and "PARALLEL_GATEWAY" in prompt
    assert "form_key" in prompt and "candidate_users" in prompt
    assert "is_default" in prompt and "condition" in prompt
    assert "只允许输出清单中的字段" in prompt
