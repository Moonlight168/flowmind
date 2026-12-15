"""Seed the FlowMind demo through the existing workflow APIs on the demo host."""
import json
from getpass import getpass
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from xml.sax.saxutils import quoteattr

BASE = "http://127.0.0.1:18088/prod-api"
PAGE = {"pageNum": 1, "pageSize": 100}
SAMPLES = (
    ("demo_leave", "请假申请", "人事行政", "demo_hr", "年假两天，项目工作已完成交接。", False),
    ("demo_expense", "费用报销", "费用管理", "demo_finance", "客户拜访交通与住宿费用，共计 1280 元。", True),
    ("demo_purchase", "办公采购", "费用管理", "demo_finance", "申请采购两台办公显示器，预算 2600 元。", False),
)


class DemoClient:
    """Call the local gateway with an administrator session."""

    def __init__(self, password: str) -> None:
        self.token = ""
        self.token = self.call("/auth/login", "POST", {"username": "admin", "password": password})["data"]["access_token"]

    def call(self, path: str, method: str = "GET", body: dict | None = None, query: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        url = BASE + path + ("?" + urlencode(query) if query else "")
        request = Request(url, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
        with urlopen(request, timeout=25) as response:
            result = json.load(response)
        if result.get("code") != 200:
            raise RuntimeError(f"{path}: {result.get('msg', result.get('message', 'Request failed'))}")
        return result

    def rows(self, path: str, **filters: str) -> list[dict]:
        return self.call(path, query={**PAGE, **filters})["rows"] or []

    def matching_tasks(self, view: str, title: str) -> list[dict]:
        pathname = "/flowable/process/" + view
        found = []
        for number in range(1, 1001):
            rows = self.call(pathname, query={**PAGE, "pageNum": number})["rows"] or []
            found.extend(row for row in rows if process_title(row) == title)
            if len(rows) < PAGE["pageSize"]:
                return found
        raise RuntimeError(f"{pathname}: too many pages to verify existing samples")


def form_content() -> str:
    """Build a VForm3 template with a subject and reason."""
    widgets = []
    for kind, name, label in (("input", "subject", "申请标题"), ("textarea", "reason", "申请事由")):
        options = {"name": name, "label": label, "required": True, "defaultValue": "",
                   "placeholder": label, "rows": 3, "columnWidth": "200px"}
        widgets.append({"type": kind, "id": f"demo_{name}", "formItemFlag": True, "options": options})
    config = {"modelName": "formData", "refName": "vForm", "rulesName": "rules",
              "labelWidth": 92, "labelPosition": "right", "size": "", "layoutType": "PC"}
    return json.dumps({"widgetList": widgets, "formConfig": config}, ensure_ascii=False)


def bpmn(key: str, name: str, form_id: int, reviewer: int) -> str:
    nodes = (("begin", 50, 32), ("submit", 140, 100), ("approve", 302, 100), ("end", 465, 32))
    shapes = "".join(
        f'<bpmndi:BPMNShape id="{node}_di" bpmnElement="{node}">'
        f'<dc:Bounds x="{x}" y="{110-width//2}" width="{width}" height="{width}"/></bpmndi:BPMNShape>'
        for node, x, width in nodes
    )
    edges = "".join(
        f'<bpmndi:BPMNEdge id="line{i}_di" bpmnElement="line{i}">'
        f'<di:waypoint x="{left[1]+left[2]}" y="110"/><di:waypoint x="{right[1]}" y="110"/></bpmndi:BPMNEdge>'
        for i, (left, right) in enumerate(zip(nodes, nodes[1:]), 1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
 xmlns:flowable="http://flowable.org/bpmn" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
 xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
 targetNamespace="https://flowmind.example/demo">
 <process id={quoteattr(key)} name={quoteattr(name)} isExecutable="true">
  <startEvent id="begin" name="开始" flowable:formKey="key_{form_id}" flowable:initiator="initiator"/>
  <userTask id="submit" name="提交申请" flowable:assignee="${{initiator}}"/>
  <userTask id="approve" name="审批" flowable:assignee="{reviewer}"/>
  <endEvent id="end" name="结束"/>
  <sequenceFlow id="line1" sourceRef="begin" targetRef="submit"/>
  <sequenceFlow id="line2" sourceRef="submit" targetRef="approve"/>
  <sequenceFlow id="line3" sourceRef="approve" targetRef="end"/>
 </process>
 <bpmndi:BPMNDiagram id="demo_diagram"><bpmndi:BPMNPlane id="demo_plane" bpmnElement="{key}">
 {shapes}{edges}
 </bpmndi:BPMNPlane></bpmndi:BPMNDiagram>
</definitions>"""


def form_id(client: DemoClient, name: str) -> int:
    forms = client.rows("/flowable/form/list", formName=name)
    if not any(item["formName"] == name for item in forms):
        client.call("/flowable/form", "POST", {"formName": name, "content": form_content(), "remark": "演示数据"})
        forms = client.rows("/flowable/form/list", formName=name)
    return next(int(item["formId"]) for item in forms if item["formName"] == name)


def deploy(client: DemoClient, key: str, title: str, category_name: str, category: str, reviewer: int) -> dict:
    categories = client.call("/flowable/category/listAll")["data"]
    if not any(item["code"] == category for item in categories):
        client.call("/flowable/category", "POST", {"categoryName": category_name, "code": category, "remark": "演示数据"})
    models = client.rows("/flowable/model/list", modelKey=key)
    if not models:
        client.call("/flowable/model", "POST", {"modelName": title, "modelKey": key, "category": category, "description": "演示流程"})
        models = client.rows("/flowable/model/list", modelKey=key)
    definitions = client.rows("/flowable/deploy/list", processKey=key)
    if not any(item["processKey"] == key for item in definitions):
        model_id = models[0]["modelId"]
        template = form_id(client, title + "表单")
        client.call("/flowable/model/save", "POST", {"modelId": model_id, "bpmnXml": bpmn(key, title, template, reviewer)})
        client.call("/flowable/model/deploy", "POST", query={"modelId": model_id})
        definitions = client.rows("/flowable/deploy/list", processKey=key)
    return next(item for item in definitions if item["processKey"] == key)


def process_title(row: dict) -> str | None:
    return row.get("procDefName") or row.get("processName")


def populate(client: DemoClient, definition: dict, reason: str, finish: bool) -> None:
    title, definition_id = definition["processName"], definition["definitionId"]
    if not client.matching_tasks("ownList", title):
        data = {"subject": title + "示例", "reason": reason}
        client.call("/flowable/process/start/" + quote(definition_id, safe=""), "POST", data)
    if finish:
        tasks = client.matching_tasks("todoList", title)
        sample = next(iter(tasks), None)
        history = client.matching_tasks("finishedList", title)
        already_finished = any(row.get("taskName") == "审批" for row in history)
        if not already_finished and sample:
            client.call("/flowable/task/complete", "POST", {"taskId": sample["taskId"], "comment": "示例审批通过"})
    print(title + " 已部署，OA 示例记录已检查")


def main() -> None:
    client = DemoClient(getpass("演示站管理员密码: "))
    try:
        reviewer = int(client.call("/system/user/getInfo")["user"]["userId"])
        for key, label, category_name, category, reason, finish in SAMPLES:
            definition = deploy(client, key, f"【演示】{label}", category_name, category, reviewer)
            populate(client, definition, reason, finish)
    finally:
        client.call("/auth/logout", "DELETE")


if __name__ == "__main__":
    main()
