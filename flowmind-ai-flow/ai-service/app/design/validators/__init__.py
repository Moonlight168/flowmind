"""
FlowMind 智能流程设计服务 - 校验器包

校验器按设计域分层：
- baseline.py：增量修改的基线保留（flow_model / form）
- category.py：流程分类设计（category_design）
- flow_basic.py：流程基本信息（flow_design + basic）
- flow/graph.py：流程图节点与连线（NODE_N* / EDGE_E*）
- flow/bpmn_xml.py：BPMN XML 物化与校验（BPMN_V*）
- form/field.py：表单字段与属性（FORM_FF*）
- form/vform3.py：VForm3 文档可生成性（VFORM_V*）
"""

from app.design.validators.base import (
    ValidationError,
    ValidationResult,
    ValidationSeverity,
    Validator,
    ValidatorContext,
)
from app.design.validators.baseline import BaselineValidator
from app.design.validators.category import CategoryValidator, resolve_category_code
from app.design.validators.flow.bpmn_xml import BPMNXMLValidator, build_category
from app.design.validators.flow.graph import FlowGraphValidator
from app.design.validators.flow_basic import FlowBasicValidator
from app.design.validators.form.field import FormFieldValidator
from app.design.validators.form.vform3 import VForm3Validator
from app.design.validators.pipeline import ValidatorPipeline

__all__ = [
    "BPMNXMLValidator",
    "BaselineValidator",
    "CategoryValidator",
    "FlowBasicValidator",
    "FlowGraphValidator",
    "FormFieldValidator",
    "VForm3Validator",
    "ValidationError",
    "ValidationResult",
    "ValidationSeverity",
    "Validator",
    "ValidatorContext",
    "ValidatorPipeline",
    "build_category",
    "resolve_category_code",
]
