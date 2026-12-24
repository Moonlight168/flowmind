"""校验管线单元测试。"""

from app.design.validators import (
    FlowGraphValidator,
    ValidationError,
    ValidatorContext,
    ValidatorPipeline,
)


def _ctx(design_type: str = "flow_design", **kw) -> ValidatorContext:
    return ValidatorContext(design_type=design_type, **kw)


def test_pipeline_aggregates():
    pipeline = ValidatorPipeline([FlowGraphValidator()])
    nodes = [{"id": "s", "name": "开始", "type": "START_EVENT"}]
    result = pipeline.run({"nodes": nodes}, _ctx())
    assert not result.is_valid
    assert any(e.rule_id == "NODE_N005" for e in result.errors)


def test_pipeline_detect_loop():
    pipeline = ValidatorPipeline([])
    e1 = ValidationError("NODE_N003", "dup")
    e2 = ValidationError("NODE_N003", "dup")
    history = [frozenset({"NODE_N003"})]
    assert pipeline.detect_loop([e1, e2], history) is True
    assert pipeline.detect_loop([e1], [frozenset({"OTHER"})]) is False
    assert pipeline.detect_loop([], history) is False
