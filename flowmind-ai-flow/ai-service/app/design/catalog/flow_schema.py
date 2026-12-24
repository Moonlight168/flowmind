"""流程模型能力表的消费入口：字段校验与提示词清单。"""

from typing import Any

from app.design.catalog.flow_nodes import EDGE_FIELDS, NODE_FIELDS, NODE_TYPES


def validate_node_fields(node: dict[str, Any]) -> list[str]:
    """返回节点上不被流程能力表识别的字段名。"""
    return [key for key in node if key not in NODE_FIELDS]


def validate_edge_fields(edge: dict[str, Any]) -> list[str]:
    """返回连线上不被流程能力表识别的字段名。"""
    return [key for key in edge if key not in EDGE_FIELDS]


def flow_fields_prompt() -> str:
    """生成注入流程设计提示词的节点 / 连线字段清单。"""
    node_types = "、".join(
        f"{key}（{spec['label']}）" for key, spec in NODE_TYPES.items()
    )
    node_fields = "、".join(NODE_FIELDS)
    edge_fields = "、".join(EDGE_FIELDS)
    return "\n".join(
        [
            "## 流程节点与连线字段清单（自动生成）",
            "",
            f"- 节点类型（type）：{node_types}",
            f"- 节点字段：{node_fields}",
            f"- 连线字段：{edge_fields}",
            "- 只允许输出清单中的字段；未知字段会被校验拒绝。",
        ]
    )
