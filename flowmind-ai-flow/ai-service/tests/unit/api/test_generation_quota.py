"""
验证 AI 并发和额度提示及租约释放。
"""

from unittest.mock import Mock

import pytest

from app.api import generation_quota


@pytest.mark.parametrize(
    ("result", "message"),
    [(-1, "当前账号同时只能运行一个 AI 任务"), (300, "今日 AI 生成额度已用完")],
)
def test_limit_rejects_before_running_model(
    monkeypatch: pytest.MonkeyPatch, result: int, message: str
) -> None:
    monkeypatch.setattr(generation_quota.settings.generation_quota, "concurrent", 2)
    monkeypatch.setattr(generation_quota.settings.generation_quota, "daily", 100)
    client = Mock()
    client.eval.return_value = result
    monkeypatch.setattr(generation_quota, "_client", lambda: client)

    stream = generation_quota.limited_events(42, iter(["model output"]))

    assert message in next(stream)
    assert list(stream) == []
    client.zrem.assert_not_called()


def test_closing_stream_releases_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(generation_quota.settings.generation_quota, "concurrent", 2)
    client = Mock()
    client.eval.return_value = -2
    monkeypatch.setattr(generation_quota, "_client", lambda: client)
    stream = generation_quota.limited_events(42, iter(["first", "second"]))

    assert next(stream) == "first"
    stream.close()

    args = client.eval.call_args.args
    client.zrem.assert_called_once_with(args[2], args[4])
