"""FlowMind 流程模型能力表：9 种节点类型与节点 / 连线字段清单。

字段与 app/domain/design_models.py 的 FlowNode / FlowEdge 保持一致，
由单元测试约束两边不能漂移。
"""

from typing import Any

NODE_TYPES: dict[str, dict[str, Any]] = {
    "START_EVENT": {
        "label": "开始事件",
        "description": "流程入口，必须有且仅有一个，并绑定开始表单 form_key",
    },
    "END_EVENT": {
        "label": "结束事件",
        "description": "流程出口，至少一个，可多个",
    },
    "USER_TASK": {
        "label": "用户任务",
        "description": "审批 / 办理节点，必须配置办理人，可按需绑定表单",
    },
    "EXCLUSIVE_GATEWAY": {
        "label": "排他网关",
        "description": "互斥分支，非默认出边必须带 condition，最多一条默认分支",
    },
    "PARALLEL_GATEWAY": {
        "label": "并行网关",
        "description": "并行分支 / 汇聚，出边不得带条件",
    },
    "INCLUSIVE_GATEWAY": {
        "label": "包容网关",
        "description": "包容分支 / 汇聚，可带条件",
    },
    "COMPLEX_GATEWAY": {
        "label": "复杂网关",
        "description": "复杂条件分支 / 汇聚",
    },
    "EVENT_GATEWAY": {
        "label": "事件网关",
        "description": "基于事件的分支 / 汇聚",
    },
    "INTERMEDIATE_THROW_EVENT": {
        "label": "中间抛出事件",
        "description": "流程中间抛出的信号 / 消息事件",
    },
}

NODE_FIELDS: dict[str, dict[str, Any]] = {
    "type": {"label": "节点类型", "value_type": "enum", "required": True},
    "id": {"label": "节点 ID", "value_type": "string", "required": True},
    "name": {"label": "节点名称", "value_type": "string", "required": True},
    "form_key": {"label": "绑定表单", "value_type": "string", "required": False},
    "assignee": {"label": "办理人", "value_type": "string", "required": False},
    "candidate_groups": {
        "label": "候选角色",
        "value_type": "list[string]",
        "required": False,
    },
    "candidate_users": {
        "label": "候选用户",
        "value_type": "list[string]",
        "required": False,
    },
    "text": {"label": "审批意见 / 文本", "value_type": "string", "required": False},
    "data_type": {
        "label": "办理人类型",
        "value_type": "enum",
        "required": False,
    },
    "priority": {"label": "优先级", "value_type": "int|string", "required": False},
    "due_date": {"label": "到期时间", "value_type": "string", "required": False},
    "multi_instance": {
        "label": "多实例配置",
        "value_type": "object",
        "required": False,
    },
    "task_listeners": {
        "label": "任务监听器",
        "value_type": "list[object]",
        "required": False,
    },
    "execution_listeners": {
        "label": "执行监听器",
        "value_type": "list[object]",
        "required": False,
    },
    "extension_properties": {
        "label": "扩展属性",
        "value_type": "object",
        "required": False,
    },
}

EDGE_FIELDS: dict[str, dict[str, Any]] = {
    "id": {"label": "连线 ID", "value_type": "string", "required": False},
    "name": {"label": "连线名称", "value_type": "string", "required": False},
    "source": {"label": "起点节点 ID", "value_type": "string", "required": True},
    "target": {"label": "终点节点 ID", "value_type": "string", "required": True},
    "condition": {
        "label": "分支条件",
        "value_type": "condition|string",
        "required": False,
    },
    "is_default": {"label": "是否默认分支", "value_type": "boolean", "required": False},
}

GATEWAY_TYPES: frozenset[str] = frozenset(
    {
        "EXCLUSIVE_GATEWAY",
        "PARALLEL_GATEWAY",
        "INCLUSIVE_GATEWAY",
        "COMPLEX_GATEWAY",
        "EVENT_GATEWAY",
    }
)
