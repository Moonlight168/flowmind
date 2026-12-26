"""
FlowMind 智能流程设计服务 - BPMN XML 校验器

两部分合一：
1. validate_bpmn_xml：对生成的 BPMN XML 做静态校验（规则 V001~V011）；
2. BPMNXMLValidator：把 nodes/edges 物化为 BPMN XML（缓存供 finalize 复用），
   再把 XML 校验结果映射为 BPMN_V* 规则；生成失败报 BPMN_V012。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from lxml import etree

from app.design.bpmn.generator import generate_bpmn_xml
from app.design.bpmn.merge import preserve_bpmn_metadata
from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)

BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
NSMAP = {"bpmn": BPMN_NS}
ACTIVITY_TAGS: set[str] = {
    f"{{{BPMN_NS}}}userTask",
    f"{{{BPMN_NS}}}exclusiveGateway",
    f"{{{BPMN_NS}}}parallelGateway",
    f"{{{BPMN_NS}}}intermediateThrowEvent",
    f"{{{BPMN_NS}}}subProcess",
}
STRUCTURAL_ERROR_RULES = {
    "V001",
    "V002",
    "V003",
    "V005",
    "V006",
    "V007",
    "V008",
    "V009",
}


@dataclass(frozen=True)
class _XmlIssue:
    rule_id: str
    message: str
    element_id: str | None = None


@dataclass
class _XmlResult:
    is_valid: bool
    errors: list[_XmlIssue] = field(default_factory=list)
    warnings: list[_XmlIssue] = field(default_factory=list)


def validate_bpmn_xml(xml_string: str) -> _XmlResult:
    """验证 BPMN XML 字符串的结构和连通性。"""
    errors: list[_XmlIssue] = []
    warnings: list[_XmlIssue] = []
    process = _try_parse_and_get_process(xml_string, errors)
    if process is None:
        return _XmlResult(is_valid=False, errors=errors, warnings=warnings)

    node_ids: list[str] = []
    nodes_by_id: dict[str, etree._Element] = {}
    for elem in process:
        eid = elem.get("id")
        if eid is not None and elem.tag != f"{{{BPMN_NS}}}sequenceFlow":
            node_ids.append(eid)
            nodes_by_id[eid] = elem

    start_events = process.findall("bpmn:startEvent", NSMAP)
    end_events = process.findall("bpmn:endEvent", NSMAP)
    if not start_events:
        errors.append(_XmlIssue("V002", "process 中缺少 startEvent 元素"))
    if not end_events:
        errors.append(_XmlIssue("V003", "process 中缺少 endEvent 元素"))
    _check_unique_ids(process, errors)
    sequence_flows = process.findall("bpmn:sequenceFlow", NSMAP)
    flows_from, flows_to = _check_flows(sequence_flows, nodes_by_id, errors)
    _check_exclusive_gateways(process, flows_from, flows_to, errors)
    has_structural = any(e.rule_id in STRUCTURAL_ERROR_RULES for e in errors)
    if not has_structural and start_events and end_events:
        _check_reachability(
            process, node_ids, nodes_by_id, start_events, end_events, warnings
        )
    return _XmlResult(is_valid=not errors, errors=errors, warnings=warnings)


def _check_unique_ids(process: etree._Element, errors: list[_XmlIssue]) -> None:
    seen: set[str] = set()
    for elem in process:
        eid = elem.get("id")
        if eid is None:
            continue
        if eid in seen:
            errors.append(_XmlIssue("V005", f"元素 ID 重复: '{eid}'", eid))
        seen.add(eid)


def _check_flows(
    sequence_flows: list[etree._Element],
    nodes_by_id: dict[str, etree._Element],
    errors: list[_XmlIssue],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    flows_from: dict[str, list[str]] = {}
    flows_to: dict[str, list[str]] = {}
    for flow in sequence_flows:
        flow_id = flow.get("id", "<unknown>")
        source, target = flow.get("sourceRef"), flow.get("targetRef")
        if source and source not in nodes_by_id:
            errors.append(
                _XmlIssue(
                    "V006",
                    f"sequenceFlow '{flow_id}' 的 sourceRef '{source}' 引用不存在的节点",
                    flow_id,
                )
            )
        if target and target not in nodes_by_id:
            errors.append(
                _XmlIssue(
                    "V007",
                    f"sequenceFlow '{flow_id}' 的 targetRef '{target}' 引用不存在的节点",
                    flow_id,
                )
            )
        if source:
            flows_from.setdefault(source, []).append(flow_id)
        if target:
            flows_to.setdefault(target, []).append(flow_id)
    return flows_from, flows_to


def _check_exclusive_gateways(
    process: etree._Element,
    flows_from: dict[str, list[str]],
    flows_to: dict[str, list[str]],
    errors: list[_XmlIssue],
) -> None:
    for gateway in process.findall("bpmn:exclusiveGateway", NSMAP):
        gateway_id = gateway.get("id", "<unknown>")
        out_flows = flows_from.get(gateway_id, [])
        in_flows = flows_to.get(gateway_id, [])
        default_flow = gateway.get("default")
        if len(out_flows) < 2 and not (len(in_flows) >= 2 and len(out_flows) == 1):
            errors.append(
                _XmlIssue(
                    "V008",
                    f"排他网关 '{gateway_id}' 出线数量不足（至少需要 2 条，当前 {len(out_flows)} 条）",
                    gateway_id,
                )
            )
        for flow_id in out_flows:
            if flow_id == default_flow:
                continue
            flow_elem = process.find(f"bpmn:sequenceFlow[@id='{flow_id}']", NSMAP)
            if (
                flow_elem is not None
                and flow_elem.find("bpmn:conditionExpression", NSMAP) is None
            ):
                errors.append(
                    _XmlIssue(
                        "V009",
                        f"排他网关 '{gateway_id}' 的出线 '{flow_id}' 缺少 conditionExpression",
                        flow_id,
                    )
                )


def _check_reachability(
    process: etree._Element,
    node_ids: list[str],
    nodes_by_id: dict[str, etree._Element],
    start_events: list[etree._Element],
    end_events: list[etree._Element],
    warnings: list[_XmlIssue],
) -> None:
    reachable_from_start = _find_reachable(process, start_events[0].get("id"))
    reachable_to_end = _find_reachable_reverse(process, end_events[0].get("id"))
    for eid in node_ids:
        if nodes_by_id[eid].tag not in ACTIVITY_TAGS:
            continue
        if eid not in reachable_from_start:
            warnings.append(
                _XmlIssue("V010", f"节点 '{eid}' 无法从 startEvent 到达", eid)
            )
        if eid not in reachable_to_end:
            warnings.append(_XmlIssue("V011", f"节点 '{eid}' 无法到达 endEvent", eid))


def _try_parse_and_get_process(
    xml_string: str, errors: list[_XmlIssue]
) -> etree._Element | None:
    if not xml_string or not xml_string.strip():
        errors.append(_XmlIssue("V001", "XML 字符串为空或仅包含空白字符"))
        return None
    try:
        root = etree.fromstring(xml_string.encode("utf-8"))
    except etree.XMLSyntaxError as exc:
        errors.append(_XmlIssue("V001", f"XML 解析失败: {exc}"))
        return None
    process = root.find("bpmn:process", NSMAP)
    if process is None and root.tag == f"{{{BPMN_NS}}}process":
        process = root
    if process is None:
        errors.append(_XmlIssue("V001", "XML 中未找到 <process> 元素"))
    return process


def _find_reachable(process: etree._Element, start_id: str) -> set[str]:
    adj: dict[str, list[str]] = {}
    for flow in process.findall("bpmn:sequenceFlow", NSMAP):
        src, tgt = flow.get("sourceRef"), flow.get("targetRef")
        if src and tgt:
            adj.setdefault(src, []).append(tgt)
    return _bfs([start_id], adj)


def _find_reachable_reverse(process: etree._Element, end_id: str) -> set[str]:
    rev_adj: dict[str, list[str]] = {}
    for flow in process.findall("bpmn:sequenceFlow", NSMAP):
        src, tgt = flow.get("sourceRef"), flow.get("targetRef")
        if src and tgt:
            rev_adj.setdefault(tgt, []).append(src)
    return _bfs([end_id], rev_adj)


def _bfs(starts: list[str], adj: dict[str, list[str]]) -> set[str]:
    visited: set[str] = set()
    queue: deque[str] = deque(starts)
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        for neighbor in adj.get(node, []):
            if neighbor not in visited:
                queue.append(neighbor)
    return visited


def build_category(output: dict, current_form_data: dict) -> dict:
    """统一构造 category（review 与 format 共用同一逻辑，避免 process id/name 不一致）。"""
    code = (
        output.get("code")
        or current_form_data.get("code")
        or current_form_data.get("category", "")
    )
    name = (
        output.get("flow_name")
        or current_form_data.get("flow_name")
        or current_form_data.get("modelName")
        or ""
    )
    return {"category_name": name, "code": code}


def materialize_bpmn(output: dict, current: dict, category: dict) -> str:
    """Use the current model key, falling back to the original process id."""
    process_key = current.get("modelKey") or current.get("flow_key") or ""
    generated = generate_bpmn_xml(
        {"nodes": output.get("nodes") or [], "edges": output.get("edges") or []},
        category,
        process_key,
    )
    original = current.get("bpmnXml") or current.get("bpmn_xml")
    if original:
        generated = preserve_bpmn_metadata(
            original, generated, keep_process_id=not process_key
        )
    return _align_boundary_nodes(generated, output.get("nodes") or [])


def _align_boundary_nodes(xml: str, nodes: list[dict]) -> str:
    """Keep form targets and boundary labels identical to the saved graph."""
    document = etree.fromstring(xml.encode("utf-8"))
    process = document.find("{*}process")
    if process is None:
        return xml
    replacements: dict[str, str] = {}
    for node_type, tag in (("START_EVENT", "startEvent"), ("END_EVENT", "endEvent")):
        node = next((node for node in nodes if node.get("type") == node_type), None)
        element = process.find(f"{{*}}{tag}")
        if node is None or element is None:
            continue
        previous_id, next_id = element.get("id"), node.get("id")
        if previous_id and next_id and previous_id != next_id:
            replacements[previous_id] = next_id
            element.set("id", next_id)
        if node.get("name"):
            element.set("name", node["name"])
    for element in document.iter():
        for attribute in ("sourceRef", "targetRef", "bpmnElement"):
            value = element.get(attribute)
            if value in replacements:
                element.set(attribute, replacements[value])
    return etree.tostring(document, encoding="utf-8", xml_declaration=True).decode()


class BPMNXMLValidator:
    def validate(self, output: dict, context: ValidatorContext) -> ValidationResult:
        if context.design_type != "flow_design" or context.mode == "basic":
            return ValidationResult.ok()
        category = build_category(output, context.current_form_data)
        try:
            bpmn_xml = materialize_bpmn(output, context.current_form_data, category)
            result = validate_bpmn_xml(bpmn_xml)
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            etree.XMLSyntaxError,
        ) as e:
            return ValidationResult.from_errors(
                [ValidationError("BPMN_V012", f"BPMN XML 生成失败: {e}")]
            )
        output["bpmn_xml"] = bpmn_xml
        output["_category"] = category
        errors = [
            ValidationError(f"BPMN_{e.rule_id}", e.message, element_id=e.element_id)
            for e in result.errors
        ]
        warnings = [
            ValidationError(
                f"BPMN_{e.rule_id}",
                e.message,
                severity=ValidationSeverity.WARNING,
                element_id=e.element_id,
            )
            for e in result.warnings
        ]
        return ValidationResult(is_valid=not errors, errors=errors, warnings=warnings)
