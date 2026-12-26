"""表单组件 / 属性能力表测试。"""

from pathlib import Path

import pytest

from app.design.catalog.form_policy import (
    FORM_CONFIG_FILLS,
    GENERATE,
    MANUAL,
    policy_of,
    summary,
)
from app.design.catalog.form_schema import (
    ai_options_prompt,
    build_options,
    filter_form_config,
    validate_ai_options,
    validate_form_config,
)
from app.design.catalog.vform3_widgets import (
    CONTAINER_TYPES,
    DISPLAY_TYPES,
    FIELD_TYPES,
    PANELS,
    WIDGETS,
)


def test_widget_catalog_shape():
    assert len(WIDGETS) == 28
    assert len(FIELD_TYPES) == 18
    assert len(CONTAINER_TYPES) == 6
    assert len(DISPLAY_TYPES) == 4
    for widget_type, spec in WIDGETS.items():
        assert spec["kind"] in {"field", "container", "display"}
        assert spec["icon"]
        assert spec["options"], widget_type
    assert "input" in FIELD_TYPES
    assert "grid" in CONTAINER_TYPES
    assert "static-text" in DISPLAY_TYPES


@pytest.mark.parametrize("widget_type", sorted(WIDGETS))
def test_build_options_fills_every_schema_key(widget_type: str):
    options = build_options(widget_type, {})
    assert list(options) == list(WIDGETS[widget_type]["options"])
    assert options == WIDGETS[widget_type]["options"]


def test_build_options_uses_ai_values_only_for_supported_keys():
    options = build_options(
        "input",
        {
            "name": "amount",
            "label": "金额",
            "required": True,
            "maxLength": 20,
            "customClass": "red-box",
            "labelTooltip": "提示",
        },
    )
    assert options["name"] == "amount"
    assert options["label"] == "金额"
    assert options["required"] is True
    assert options["maxLength"] is None
    assert options["customClass"] == ""
    assert options["labelTooltip"] is None


def test_common_validation_is_supported_but_advanced_is_not():
    options = build_options(
        "input",
        {
            "validation": [{"type": "required", "message": "必填"}],
            "requiredHint": "请填写金额",
        },
    )
    assert options["validation"] == [{"type": "required", "message": "必填"}]
    assert options["requiredHint"] == "请填写金额"
    number = build_options("number", {"precision": 3, "min": 1, "max": 5})
    assert number["precision"] == 0
    assert number["min"] == -100000000000
    assert number["max"] == 100000000000


def test_button_alias_is_supported():
    button = build_options("button", {"buttonType": "primary", "label": "提交"})
    assert button["type"] == "primary"


def test_policy_separates_supported_manual_and_derived():
    assert policy_of("input", "label") == GENERATE
    assert policy_of("input", "requiredHint") == GENERATE
    assert policy_of("input", "customClass") == MANUAL
    assert policy_of("input", "maxLength") == MANUAL
    assert policy_of("input", "labelTooltip") == MANUAL
    assert policy_of("input", "onChange") == MANUAL
    assert policy_of("grid-col", "span") == GENERATE
    assert policy_of("grid-col", "md") == "derived"
    assert policy_of("table-cell", "colspan") == GENERATE
    assert policy_of("input", "invented") == "unknown"
    assert set(PANELS) == {"common", "advanced", "event"}


def test_validate_ai_options_errors_and_manual_hints():
    errors, hints = validate_ai_options(
        "input",
        {"name": "amount", "nonsense": 1, "customClass": "x", "validation": []},
        "金额",
    )
    assert any("nonsense" in error for error in errors)
    assert not any("customClass" in error for error in errors)
    locations = {hint["prop"]: hint["where"] for hint in hints}
    assert locations["customClass"] == "常见属性 › 自定义 CSS 样式"


def test_validation_keys_on_widget_without_validation_are_ignored():
    errors, hints = validate_ai_options(
        "rich-editor",
        {"name": "remark", "validation": "required", "validationHint": "请填写"},
        "详细备注",
    )
    assert errors == []
    assert hints == []


def test_form_config_policy_and_filter():
    errors, hints = validate_form_config(
        {
            "labelWidth": 100,
            "functions": "function onLoad() {}",
            "cssCode": ".box{}",
            "customClass": "form-red",
            "onFormMounted": "alert(1)",
            "unknownKey": 1,
        }
    )
    assert any("unknownKey" in error for error in errors)
    hinted = {hint["prop"] for hint in hints}
    assert hinted == {"cssCode", "customClass", "onFormMounted"}
    filtered = filter_form_config(
        {
            "labelWidth": 100,
            "cssCode": ".box{color:green}",
            "customClass": "form-red",
            "onFormMounted": "alert(1)",
            "unknownKey": 1,
        }
    )
    assert filtered == {"labelWidth": 100}


def test_form_config_fill_list_matches_policy():
    assert "modelName" in FORM_CONFIG_FILLS
    assert "refName" in FORM_CONFIG_FILLS
    assert "rulesName" in FORM_CONFIG_FILLS
    assert "functions" in FORM_CONFIG_FILLS
    assert "cssCode" not in FORM_CONFIG_FILLS
    assert "customClass" not in FORM_CONFIG_FILLS


def test_ai_options_prompt_lists_supported_keys_only():
    prompt = ai_options_prompt()
    assert "- input：" in prompt
    input_line = next(
        line for line in prompt.splitlines() if line.startswith("- input：")
    )
    assert "label" in input_line and "placeholder" in input_line
    assert "requiredHint" in input_line and "validation" in input_line
    assert "customClass" not in input_line
    assert "onChange" not in input_line
    assert "maxLength" not in input_line
    assert "update_form_config" in prompt


def test_summary_counts_are_consistent():
    stats = summary()
    assert stats["widget_types"] == 28
    assert stats["option_keys"] == len(
        {k for spec in WIDGETS.values() for k in spec["options"]}
    )
    assert stats["policies"][GENERATE] > stats["policies"][MANUAL]


def test_widget_catalog_matches_vform3_build_snapshot():
    repo_root = Path(__file__).resolve().parents[5]
    bundle = repo_root / "flowmind-ui/node_modules/vform3-builds/dist/designer.umd.js"
    if not bundle.exists():
        pytest.skip("vform3-builds 未安装，跳过快照一致性检查")
    source = bundle.read_text(encoding="utf-8")
    for widget_type in WIDGETS:
        assert f'type:"{widget_type}"' in source
    for key in ("labelHidden", "labelWidth", "onChange"):
        assert key in source
