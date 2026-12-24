"""
FlowMind 智能流程设计服务 - AI 生产链路集成测试

覆盖从 invoke_design_workflow 入口到最终 design_output 的完整链路：
prepare（基线标准化）→ design（压缩 + LLM）→ review（校验 + 死循环检测）→ format（组装）

mock 点：
- run_react_agent：LLM 输出（可控，避免真实 API 调用）
- checkpointer / redis lock：用 MemorySaver + fake redis（无外部依赖）
- 后端 HTTP service：返回空列表（校验器降级为不查存在性/唯一性）
"""

import importlib
import json
from copy import deepcopy
from threading import Event
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver
from lxml import etree

from app.api import design as design_api
from app.design.intent import Intent

# 用 importlib 获取真实模块（避免模块名与变量名冲突导致拿到编译图对象）
react_agent_node = importlib.import_module("app.graph.nodes.generate")
review_node = importlib.import_module("app.graph.nodes.review")
dw = importlib.import_module("app.graph.design_graph")

invoke_design_workflow = dw.invoke_design_workflow
stream_design_workflow = dw.stream_design_workflow


class _FakeRedis:
    """替代 redis lock 的假客户端"""

    def set(self, *args, **kwargs) -> bool:
        return True

    def eval(self, *args, **kwargs) -> int:
        return 1


class _FakeBackendService:
    """替代后端 HTTP service，返回空列表（校验器降级）"""

    def __init__(self, auth_token=None):
        pass

    def search_forms(self, *args, **kwargs):
        return [{"formId": "form1", "content": '{"widgetList":[]}'}]

    def search_categories(self, *args, **kwargs):
        return [{"categoryName": "报销", "code": "expense"}]

    def search_flow_models(self, *args, **kwargs):
        return []

    def search_roles(self, *args, **kwargs):
        return [{"roleId": 1, "roleName": "部门经理"}]


@pytest.fixture
def chain(monkeypatch):
    """准备完整链路：MemorySaver checkpoint + fake redis lock + 空后端"""
    mem = MemorySaver()
    monkeypatch.setattr(dw, "checkpointer", mem)
    monkeypatch.setattr(dw, "design_workflow", dw.create_design_workflow())
    monkeypatch.setattr(dw, "_get_redis_client", lambda: _FakeRedis())
    monkeypatch.setattr(review_node, "FormClient", _FakeBackendService)
    monkeypatch.setattr(review_node, "CategoryClient", _FakeBackendService)
    monkeypatch.setattr(review_node, "RoleClient", _FakeBackendService)
    return dw


def _mock_llm(monkeypatch, results):
    """mock run_react_agent + discriminate_intent（意图恒为 design）"""
    queue = list(results)

    def _run(**kwargs):
        if not queue:
            return {"intent": "clarification", "message": "无更多 mock 结果"}
        return queue.pop(0)

    monkeypatch.setattr(react_agent_node, "run_react_agent", _run)
    monkeypatch.setattr(
        react_agent_node, "discriminate_intent", lambda *a, **kw: Intent(kind="design")
    )


def _raise_model_unavailable(**kwargs: object) -> dict:
    raise httpx.ConnectError("unavailable")


_FLOW_GRAPH = {
    "nodes": [
        {
            "id": "startEvent",
            "name": "开始",
            "type": "START_EVENT",
            "form_key": "form1",
        },
        {
            "id": "node_approve",
            "name": "部门经理审批",
            "type": "USER_TASK",
            "candidate_groups": ["ROLE1"],
            "text": "部门经理",
        },
        {"id": "endEvent", "name": "结束", "type": "END_EVENT"},
    ],
    "edges": [
        {"source": "start", "target": "node_approve"},
        {"source": "node_approve", "target": "end"},
    ],
}
_FLOW_RESULT = {"operations": [{"op": "replace_graph", **_FLOW_GRAPH}]}


def test_leave_demo_repeatedly_fills_missing_bindings(
    chain, monkeypatch: pytest.MonkeyPatch, client, auth_headers: dict[str, str]
) -> None:
    variants = ({}, {"assignee": " "}, {"candidate_groups": ["unavailable"]})
    results = []
    for assignment in variants:
        result = deepcopy(_FLOW_RESULT)
        result["operations"][0]["nodes"][0].pop("form_key")
        task = result["operations"][0]["nodes"][1]
        task.pop("candidate_groups")
        task.update({"name": "主管审批", **assignment})
        results.append(result)
    _mock_llm(monkeypatch, results)
    monkeypatch.setattr(design_api, "limited_events", lambda _user, events: events)
    monkeypatch.setattr(
        _FakeBackendService,
        "search_forms",
        lambda self, *_: [{"formId": 42, "formName": "【演示】请假申请表单"}],
    )

    for index in range(len(variants)):
        response = client.post(
            "/design/flow",
            json={
                "user_input": "创建员工请假审批演示流程",
                "thread_id": f"demo_{index}",
                "leave_demo": True,
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        phases = [event["phase"] for event in events if event["type"] == "progress"]
        assert phases == ["prepare", "design", "review", "format"]
        done = events[-1]
        assert (done["type"], done["status"]) == ("done", "ready")
        data = done["form_data"]
        task = next(node for node in data["nodes"] if node["type"] == "USER_TASK")
        assert (task["assignee"], task["candidate_groups"]) == (
            auth_headers["user_id"],
            [],
        )
        xml = etree.fromstring(data["bpmn_xml"].encode())
        task_element = xml.find(".//{*}userTask")
        start_element = xml.find(".//{*}startEvent")
        assert start_element is not None
        assert start_element.get("{http://flowable.org/bpmn}formKey") == "key_42"
        assert task_element is not None
        assert (
            task_element.get("{http://flowable.org/bpmn}assignee")
            == auth_headers["user_id"]
        )
        assert len(xml.findall(".//{*}sequenceFlow")) == 2


def test_stream_design_workflow(chain, monkeypatch):
    """流式：进度事件序列（prepare→design→review→format）+ done 事件带完整结果"""
    _mock_llm(monkeypatch, [_FLOW_RESULT])
    events = list(
        stream_design_workflow(
            "flow_design",
            "设计请假审批流程",
            thread_id="test-stream-1",
            current_form_data={"modelName": "请假审批", "code": "leave"},
            mode="design",
        )
    )
    assert events[-1]["type"] == "done"
    assert events[-1]["intent"] == "success"
    assert events[-1]["form_data"]["bpmn_xml"]
    phases = [e.get("phase") for e in events if e["type"] == "progress"]
    assert phases == ["prepare", "design", "review", "format"]


def test_design_progress_is_sent_while_model_is_pending(chain, monkeypatch) -> None:
    release_model = Event()
    _mock_llm(monkeypatch, [_FLOW_RESULT])

    def wait_for_progress(**kwargs: object) -> dict:
        assert release_model.wait(4), "设计进度在模型调用结束前应已到达"
        return _FLOW_RESULT

    monkeypatch.setattr(react_agent_node, "run_react_agent", wait_for_progress)
    events = stream_design_workflow("flow_design", "设计请假审批流程", "progress-check")
    try:
        assert next(events)["phase"] == "prepare"
        assert next(events)["phase"] == "design"
    finally:
        release_model.set()

    assert list(events)[-1]["status"] == "ready"


def test_flow_design_full_chain(chain, monkeypatch):
    """flow_design 完整链路：design → review → format → 含 bpmn_xml"""
    _mock_llm(monkeypatch, [_FLOW_RESULT])
    result = invoke_design_workflow(
        "flow_design",
        "设计一个请假审批流程",
        thread_id="test-flow-1",
        current_form_data={
            "modelName": "请假审批",
            "code": "leave",
            "modelKey": "leave_qa",
        },
        mode="design",
    )
    assert result["intent"] == "success"
    form_data = result["form_data"]
    assert form_data["bpmn_xml"], "应生成 BPMN XML"
    assert len(form_data["nodes"]) == 3
    assert form_data["modelName"] == "请假审批"  # 前端基本信息保留
    assert "bpmn2:process" in form_data["bpmn_xml"]
    xml = etree.fromstring(form_data["bpmn_xml"].encode())
    assert xml.find(".//{*}startEvent").get("id") == "startEvent"
    assert xml.find(".//{*}endEvent").get("id") == "endEvent"
    shapes = {shape.get("bpmnElement") for shape in xml.findall(".//{*}BPMNShape")}
    assert shapes == {"startEvent", "node_approve", "endEvent"}


def test_missing_approver_returns_actionable_clarification(chain, monkeypatch) -> None:
    missing = deepcopy(_FLOW_RESULT)
    missing["operations"][0]["nodes"][1].pop("candidate_groups")
    _mock_llm(monkeypatch, [missing])
    events = list(
        stream_design_workflow(
            "flow_design",
            "设计请假审批流程",
            "needs-approver",
            current_form_data={},
            mode="design",
        )
    )
    result = events[-1]
    assert result["status"] == "needs_input"
    assert result["target"] == "node_approve"
    assert "由谁审批" in result["message"]
    assert result["choices"] == ["由流程发起人审批", "由部门经理角色审批"]


def test_model_failure_returns_safe_error(
    chain: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """模型不可用时，生产链路返回可识别的安全错误。"""
    monkeypatch.setattr(
        react_agent_node,
        "discriminate_intent",
        lambda *args, **kwargs: Intent(kind="design"),
    )
    monkeypatch.setattr(
        react_agent_node,
        "run_react_agent",
        _raise_model_unavailable,
    )
    result = invoke_design_workflow(
        "flow_design", "设计请假审批流程", thread_id="test-eval-fallback"
    )
    assert result["error_type"] == "internal"
    assert result["status"] == "error"
    assert result["message"]


def test_flow_design_basic(chain, monkeypatch):
    """flow_design basic 模式：只生成基本信息，不生成 BPMN"""
    _mock_llm(
        monkeypatch,
        [
            {
                "operations": [
                    {
                        "op": "update_flow_metadata",
                        "changes": {
                            "flow_name": "报销审批",
                            "code": "expense",
                            "description": "报销流程",
                        },
                    }
                ]
            }
        ],
    )
    result = invoke_design_workflow(
        "flow_design",
        "设计报销流程基本信息",
        thread_id="test-flow-basic-1",
        current_form_data={},
        mode="basic",
    )
    assert result["intent"] == "success"
    assert "bpmn_xml" not in result["form_data"] or not result["form_data"].get(
        "bpmn_xml"
    )


def test_form_design_full_chain(chain, monkeypatch):
    """form_design 完整链路：design → review → format（transform_to_vform3）"""
    form_result = {
        "operations": [
            {
                "op": "replace_form",
                "form_name": "请假申请单",
                "widgetList": [
                    {
                        "type": "input",
                        "formItemFlag": True,
                        "options": {"name": "reason", "label": "请假事由"},
                    },
                    {
                        "type": "date",
                        "formItemFlag": True,
                        "options": {"name": "start_date", "label": "开始日期"},
                    },
                ],
                "formConfig": {"modelName": "leaveForm", "labelWidth": 100},
            }
        ]
    }
    _mock_llm(monkeypatch, [form_result])
    result = invoke_design_workflow(
        "form_design",
        "设计请假表单",
        thread_id="test-form-1",
        current_form_data={},
        mode="design",
    )
    assert result["intent"] == "success"
    form_data = result["form_data"]
    assert form_data["form_name"] == "请假申请单"
    assert len(form_data["widgetList"]) == 2
    # transform_to_vform3 补全了完整 options（如 columnWidth）
    assert all("options" in w for w in form_data["widgetList"])


def test_category_design_full_chain(chain, monkeypatch):
    """category_design 完整链路：design → review → format"""
    _mock_llm(
        monkeypatch,
        [
            {
                "operations": [
                    {
                        "op": "update_category",
                        "changes": {
                            "category_name": "请假审批",
                            "code": "leave_approval",
                            "remark": "请假类流程",
                        },
                    }
                ]
            }
        ],
    )
    result = invoke_design_workflow(
        "category_design",
        "创建请假审批分类",
        thread_id="test-cat-1",
        current_form_data={},
        mode="design",
    )
    assert result["intent"] == "success"
    assert result["form_data"]["category_name"] == "请假审批"
    assert result["form_data"]["code"] == "leave_approval"


def test_review_rejects_invalid_then_retry(chain, monkeypatch):
    """非法输出（孤立节点/坏连线）→ review 失败 → 重跑 design → 通过"""
    invalid = {
        "nodes": [
            {
                "id": "startEvent",
                "name": "开始",
                "type": "START_EVENT",
                "form_key": "form1",
            },
            {
                "id": "node_approve",
                "name": "审批",
                "type": "USER_TASK",
                "candidate_groups": ["ROLE1"],
            },
            {
                "id": "orphan",
                "name": "孤立审批",
                "type": "USER_TASK",
                "candidate_groups": ["ROLE1"],
            },
            {"id": "endEvent", "name": "结束", "type": "END_EVENT"},
        ],
        "edges": [
            {"source": "start", "target": "node_approve"},
            {"source": "node_approve", "target": "end"},
            {"source": "missing", "target": "end"},
            {"source": "orphan", "target": "orphan"},
        ],
    }
    _mock_llm(
        monkeypatch,
        [
            {"operations": [{"op": "replace_graph", **invalid}]},
            _FLOW_RESULT,
        ],
    )
    result = invoke_design_workflow(
        "flow_design",
        "设计请假审批流程",
        thread_id="test-retry-1",
        current_form_data={"modelName": "请假审批", "code": "leave"},
        mode="design",
    )
    # 第一次非法被 review 拦截，重试后通过
    assert result["intent"] == "success"
    assert result["form_data"]["bpmn_xml"]


def test_review_dead_loop(chain, monkeypatch):
    """连续相同错误会安全失败，且不返回未通过校验的草稿。"""
    invalid = {
        "nodes": [
            {
                "id": "startEvent",
                "name": "开始",
                "type": "START_EVENT",
                "form_key": "form1",
            },
            {
                "id": "node_approve",
                "name": "审批",
                "type": "USER_TASK",
                "candidate_groups": ["ROLE1"],
            },
            {
                "id": "orphan",
                "name": "孤立审批",
                "type": "USER_TASK",
                "candidate_groups": ["ROLE1"],
            },
            {"id": "endEvent", "name": "结束", "type": "END_EVENT"},
        ],
        "edges": [
            {"source": "start", "target": "node_approve"},
            {"source": "node_approve", "target": "end"},
            {"source": "missing", "target": "end"},
            {"source": "orphan", "target": "orphan"},
        ],
    }
    # 始终返回相同非法结果，触发死循环检测
    invalid_result = {"operations": [{"op": "replace_graph", **invalid}]}
    _mock_llm(monkeypatch, [invalid_result] * 4)
    result = invoke_design_workflow(
        "flow_design",
        "设计请假审批流程",
        thread_id="test-loop-1",
        current_form_data={"modelName": "请假审批", "code": "leave"},
        mode="design",
    )
    assert result["status"] == "error"
    assert result["form_data"] is None
    assert result["validation"]["dead_loop"] is True
