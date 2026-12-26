"""校验失败提示文案测试：不向用户暴露“校验”等内部过程术语。"""

from app.design.error_messages import build_validation_error_message


def test_validation_error_message_uses_user_facing_wording():
    message = build_validation_error_message(["审批节点 '财务复核' 缺少办理人"])
    assert "审批节点「财务复核」还没有指定审批人" in message
    assert "生成的配置还需要调整" in message
    assert "未通过校验" not in message
