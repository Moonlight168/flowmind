"""流程模型字段的 AI 填写策略。

流程模型没有表单那套"高级属性 / 事件属性"面板，FlowNode / FlowEdge 上的
字段都是流程引擎或审批业务需要的配置，统一允许 AI 生成；其中监听器类名、
表达式、扩展属性等没有后端可验证依据时，仍由提示词约束"保持为空、不得编造"。
"""

from app.design.catalog.flow_nodes import EDGE_FIELDS, NODE_FIELDS

GENERATE = "generate"
UNKNOWN = "unknown"


def node_field_policy(key: str) -> str:
    return GENERATE if key in NODE_FIELDS else UNKNOWN


def edge_field_policy(key: str) -> str:
    return GENERATE if key in EDGE_FIELDS else UNKNOWN


def generate_node_fields() -> tuple[str, ...]:
    return tuple(NODE_FIELDS)


def generate_edge_fields() -> tuple[str, ...]:
    return tuple(EDGE_FIELDS)
