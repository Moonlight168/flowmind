"""把校验器的内部错误文案转换为用户可读、可行动的中文提示。

校验器面向模型重试，文案里含有数组字段名、options.name、form_key 等开发术语；
校验最终失败时直接透出会让用户一头雾水，这里按常见规则翻译成业务描述。
"""

import re

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"^审批节点 '([^']+)' 缺少办理人"),
        "审批节点「{0}」还没有指定审批人",
    ),
    (
        re.compile(r"^节点 '([^']+)' 的 form_key '[^']+' 不在可用表单列表中"),
        "节点「{0}」绑定的表单不存在，请重新指定表单",
    ),
    (
        re.compile(r"^节点 '([^']+)' 包含不支持的字段"),
        "节点「{0}」包含系统不支持的配置",
    ),
    (
        re.compile(r"^节点类型不在白名单内: '([^']+)'"),
        "流程中包含不支持的节点类型「{0}」",
    ),
    (
        re.compile(r"^网关 '([^']+)' 不是有效分支或汇聚"),
        "网关「{0}」的分支连线不完整",
    ),
    (
        re.compile(r"^排他网关 '([^']+)' 的出边缺少 condition"),
        "排他网关「{0}」的分支缺少流转条件",
    ),
    (
        re.compile(r"^节点 id 重复: '([^']+)'"),
        "节点标识「{0}」重复",
    ),
    (
        re.compile(r"^字段绑定名重复: '([^']+)'"),
        "表单字段标识「{0}」重复",
    ),
    (
        re.compile(r"^字段绑定名不符合 \[a-z\]\[a-z0-9_\]\* 规范: '([^']+)'"),
        "表单字段标识「{0}」不符合命名规范（需小写字母开头，只含字母、数字、下划线）",
    ),
    (
        re.compile(r"^字段 '([^']+)' 的 label 长度应为 1-30"),
        "表单字段「{0}」的标题不能为空且不超过 30 个字",
    ),
    (
        re.compile(r"^字段 '([^']+)' 的 required 与 disabled 不能同时"),
        "表单字段「{0}」不能同时设为必填和禁用",
    ),
    (
        re.compile(r"^(.+) 组件 '([^']+)' 的 optionItems 不能为空"),
        "「{1}」选项组件的可选项不能为空",
    ),
    (
        re.compile(r"^分类编码 '.+' 已存在"),
        "分类编码已存在，请换一个",
    ),
    (
        re.compile(r"^分类名称长度"),
        "分类名称不能为空且不超过 30 个字",
    ),
    (
        re.compile(r"^分类编码不符合"),
        "分类编码需小写字母开头，只含小写字母、数字和下划线",
    ),
    (
        re.compile(r"^节点 '([^']+)' 引用了不存在的角色"),
        "节点「{0}」引用了系统中不存在的角色",
    ),
    (
        re.compile(r"^字段 '([^']+)' 需要上传文件"),
        "字段「{0}」需要使用文件上传组件",
    ),
)

_EXACT_MESSAGES: dict[str, str] = {
    "nodes 数组为空": "没有生成任何流程节点",
    "widgetList 数组为空": "没有生成任何表单字段",
    "当前系统还没有表单，请先创建表单后再生成流程": "系统里还没有表单，请先创建表单",
    "开始节点缺少 form_key，请调用 search_forms 选择表单": "开始节点还没有绑定申请表单",
    "生成结果反复未通过校验，请调整需求后重试": "生成的配置多次未通过检查，请调整需求后重试",
}


def friendly_validation_error(message: str) -> str:
    """把单条校验错误转成用户可读的一句话。"""
    text = str(message or "").strip()
    if not text:
        return ""
    if text in _EXACT_MESSAGES:
        return _EXACT_MESSAGES[text]
    for pattern, template in _PATTERNS:
        match = pattern.search(text)
        if match:
            return template.format(*match.groups())
    return (
        text.replace("'", "「", 1).replace("'", "」", 1)
        if text.count("'") == 2
        else text
    )


def build_validation_error_message(
    errors: list[str], fallback: str = "生成的配置还需要调整，请修改需求后重试"
) -> str:
    """把一次失败的校验错误列表汇总为面向用户的提示。"""
    reasons: list[str] = []
    for error in errors or []:
        friendly = friendly_validation_error(error)
        if friendly and friendly not in reasons:
            reasons.append(friendly)
        if len(reasons) >= 3:
            break
    if not reasons:
        return fallback
    return f"生成的配置还需要调整：{'；'.join(reasons)}。请修改需求后重试"
