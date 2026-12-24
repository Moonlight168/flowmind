"""
FlowMind 智能流程设计服务 - BPMN XML 校验器

包装既有 validate_bpmn_xml，规则 ID 重映射 V→BPMN_V，新增 BPMN_V012（生成失败），
并把生成的 bpmn_xml 与统一后的 category 缓存进 design_output，供 format_node 复用。
"""

from lxml import etree

from app.design.bpmn_generator import generate_bpmn_xml
from app.design.bpmn_merge import preserve_bpmn_metadata
from app.design.bpmn_validator import validate_bpmn_xml
from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    ValidatorContext,
)


def build_category(output: dict, current_form_data: dict) -> dict:
    """统一构造 category（review 与 format 共用同一逻辑，避免 process id/name 不一致）"""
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
        except (ValueError, TypeError, KeyError, AttributeError, etree.XMLSyntaxError) as e:
            # 生成失败（如非法节点类型导致 XML 构造异常）或基线 XML 解析失败
            return ValidationResult.from_errors(
                [ValidationError("BPMN_V012", f"BPMN XML 生成失败: {e}")]
            )

        # 缓存供 format_node 复用，避免二次生成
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
