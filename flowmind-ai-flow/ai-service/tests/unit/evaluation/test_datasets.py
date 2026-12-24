"""评测数据集与执行入口的回归测试。"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest

from app.core.auth_context import get_auth_token
from app.evaluation import datasets, runner
from scripts import run_evaluation, upload_dataset

if TYPE_CHECKING:
    from pathlib import Path


def _expect(status: str = "ready") -> dict[str, Any]:
    return {"status": status}


def test_resolve_dataset_specs_uses_four_fixed_design_windows() -> None:
    assert [spec.key for spec in datasets.resolve_dataset_specs("all")] == [
        "category",
        "basic",
        "form",
        "flow",
    ]
    basic = datasets.resolve_dataset_specs("basic")[0]
    assert basic.path.name == "basic_info_design.jsonl"
    assert basic.design_type == "flow_design"
    assert basic.mode == "basic"


def test_repository_datasets_cover_four_case_types_and_long_sessions() -> None:
    all_cases = {
        spec.key: datasets.load_cases(spec.path)
        for spec in datasets.resolve_dataset_specs("all")
    }

    assert {key: len(cases) for key, cases in all_cases.items()} == {
        "category": 4,
        "basic": 4,
        "form": 9,
        "flow": 7,
    }
    for key, cases in all_cases.items():
        long_sessions = [case for case in cases if case.case_type == "multi"]
        assert len(long_sessions) == 1, key
        assert len(long_sessions[0].turns) >= 10, key
        for case in cases:
            assert all(turn.expect.status for turn in case.turns), case.id

    form_types = {case.case_type for case in all_cases["form"]}
    assert {"single", "multi", "exception", "robustness"} <= form_types


def test_load_cases_rejects_duplicate_ids(tmp_path: Path) -> None:
    row = {
        "id": "form-create",
        "case_type": "single",
        "source": "curated",
        "turns": [{"user_input": "创建表单", "expect": _expect()}],
    }
    path = tmp_path / "form_design.jsonl"
    path.write_text(f"{json.dumps(row)}\n{json.dumps(row)}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="重复"):
        datasets.load_cases(path)


def test_load_cases_filters_by_case_type() -> None:
    spec = datasets.resolve_dataset_specs("form")[0]
    exceptions = datasets.load_cases(spec.path, case_type="exception")
    assert exceptions
    assert {case.case_type for case in exceptions} == {"exception"}


def test_sync_dataset_injects_design_window_context_and_expect() -> None:
    captured: dict[str, Any] = {}
    client = SimpleNamespace(
        create_dataset=lambda **kwargs: captured.update(dataset=kwargs),
        create_dataset_item=lambda **kwargs: (
            captured.setdefault("items", []).append(kwargs) or kwargs
        ),
        get_dataset=lambda name: SimpleNamespace(items=[]),
        api=SimpleNamespace(dataset_items=SimpleNamespace(delete=lambda item_id: None)),
    )
    spec = datasets.resolve_dataset_specs("form")[0]
    cases = [
        datasets.EvaluationCase.model_validate(
            {
                "id": "form-create",
                "case_type": "single",
                "source": "curated",
                "turns": [
                    {
                        "user_input": "创建表单",
                        "expect": {"status": "ready", "must_have": ["姓名"]},
                    }
                ],
            }
        )
    ]

    datasets.sync_dataset(client, spec, cases)

    item = captured["items"][0]
    assert captured["dataset"]["metadata"]["schema_version"] == 4
    assert item["metadata"]["case_type"] == "single"
    assert item["input"]["turns"][0]["design_type"] == "form_design"
    assert item["input"]["turns"][0]["mode"] == "design"
    assert item["input"]["turns"][0]["expect"]["must_have"] == ["姓名"]
    assert "expected_output" not in item


def test_workflow_task_reuses_latest_artifact_and_attaches_expect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    cleaned: list[str] = []

    def invoke(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        if len(calls) == 1:
            return {
                "status": "ready",
                "message": "ok",
                "form_data": {"version": 1},
            }
        return {
            "status": "needs_input",
            "message": "请补充名称",
            "form_data": None,
        }

    monkeypatch.setattr(runner, "invoke_design_workflow", invoke)
    monkeypatch.setattr(runner, "delete_design_thread", cleaned.append)
    spec = datasets.resolve_dataset_specs("basic")[0]
    task = runner.build_workflow_task("token", spec)
    item = SimpleNamespace(
        input={
            "turns": [
                {"user_input": "创建流程基本信息", "expect": _expect("ready")},
                {"user_input": "再改一下", "expect": _expect("needs_input")},
            ]
        },
        metadata={"case_id": "basic-long-session"},
    )

    result = task(item=item)

    assert result["status"] == "needs_input"
    assert len(result["turn_outputs"]) == 2
    assert result["turn_outputs"][0]["turn_index"] == 1
    assert result["turn_outputs"][0]["artifact_changed"] is True
    assert result["turn_outputs"][0]["expect"]["status"] == "ready"
    assert result["turn_outputs"][1]["artifact_changed"] is False
    assert calls[0]["design_type"] == "flow_design"
    assert calls[0]["mode"] == "basic"
    assert calls[1]["current_form_data"] == {"version": 1}
    assert cleaned == [calls[0]["thread_id"]]
    assert get_auth_token() is None


def test_load_dataset_items_filters_by_case_type() -> None:
    items = [
        SimpleNamespace(metadata={"case_id": "form-a", "case_type": "multi"}),
        SimpleNamespace(metadata={"case_id": "form-b", "case_type": "exception"}),
    ]
    client = SimpleNamespace(get_dataset=lambda name: SimpleNamespace(items=items))
    spec = datasets.resolve_dataset_specs("form")[0]

    result = runner.load_dataset_items(client, spec, case_type="exception")

    assert [item.metadata["case_id"] for item in result] == ["form-b"]


def test_cli_accepts_case_type_filter_for_single_dataset() -> None:
    upload_args = upload_dataset.parse_args(["basic"])
    run_args = run_evaluation.parse_args(
        ["flow", "--case-type", "exception", "--max-concurrency", "2"]
    )

    assert upload_args.dataset == "basic"
    assert run_args.dataset == "flow"
    assert run_args.case_type == "exception"
    assert not hasattr(run_args, "dataset_name")
    assert not hasattr(run_args, "run_name")


def test_cli_rejects_case_type_with_all() -> None:
    with pytest.raises(SystemExit):
        run_evaluation.parse_args(["all", "--case-type", "multi"])
