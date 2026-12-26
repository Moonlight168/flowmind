"""
FlowMind 智能流程设计服务 - 对话 API

本模块提供通用聊天接口和会话历史管理。
"""

import json
from collections.abc import Iterator
from hashlib import sha256
from typing import Any
from urllib.parse import quote, unquote

import redis
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api._sse import stream_error_event, to_async_stream
from app.api.deps import require_auth
from app.api.generation_quota import generation_slot, limited_events
from app.core.auth import TokenUser
from app.core.exceptions import EXPECTED_RUNTIME_ERRORS
from app.domain.dto import ChatRequestDTO, ResponseVO
from app.graph.chat_graph import (
    chat_workflow,
    get_chat_workflow_state,
    invoke_chat_workflow,
    stream_chat_workflow,
)
from app.infra.logger import generate_trace_id, logger, set_trace_id

router = APIRouter(
    prefix="/chat",
    tags=["对话"],
)


def _chat_thread_id(user: TokenUser, conversation_id: str | None) -> str:
    """Map a public conversation id into a user-owned Redis namespace."""
    owner = sha256(str(user.user_id or user.user_key).encode()).hexdigest()[:16]
    public_id = conversation_id or user.user_key or "default"
    return f"chat:{owner}:{quote(public_id, safe='')}"


def _public_thread_id(user: TokenUser, thread_id: str) -> str | None:
    prefix = _chat_thread_id(user, "").rsplit(":", 1)[0] + ":"
    return unquote(thread_id[len(prefix) :]) if thread_id.startswith(prefix) else None


@router.post("", response_model=ResponseVO[dict[str, Any]])
def chat(
    payload: ChatRequestDTO,
    current_user: TokenUser = Depends(require_auth),
) -> ResponseVO[dict[str, Any]]:
    """通用聊天接口"""
    trace_id = generate_trace_id()
    set_trace_id(trace_id)

    public_thread_id = payload.thread_id or current_user.user_key or "default"
    thread_id = _chat_thread_id(current_user, public_thread_id)

    with generation_slot(current_user.user_id):
        result = invoke_chat_workflow(
            user_input=payload.user_input,
            thread_id=thread_id,
            trace_id=trace_id,
        )

    # 提取 chat_response
    chat_response = result.get("chat_response", "") if isinstance(result, dict) else ""

    return ResponseVO.success(
        {
            "response": chat_response,
            "thread_id": public_thread_id,
        },
        trace_id=trace_id,
    )


@router.post("/stream")
def chat_stream(
    payload: ChatRequestDTO,
    current_user: TokenUser = Depends(require_auth),
) -> StreamingResponse:
    """通用聊天流式接口（SSE：meta + delta + done）。"""
    trace_id = generate_trace_id()
    set_trace_id(trace_id)
    public_thread_id = payload.thread_id or current_user.user_key or "default"
    thread_id = _chat_thread_id(current_user, public_thread_id)

    def event_stream() -> Iterator[str]:
        meta = {"type": "meta", "thread_id": public_thread_id, "trace_id": trace_id}
        yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        try:
            for event in stream_chat_workflow(
                user_input=payload.user_input,
                thread_id=thread_id,
                trace_id=trace_id,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except EXPECTED_RUNTIME_ERRORS as exc:
            # 流式边界兜底（与设计端点一致）：白名单外的异常会穿透到桥接层
            # 造成流静默截断且服务端无日志，这里统一转为 error 事件。
            logger.error(f"[chat-stream] 流式调用失败: {exc}", exc_info=True)
            error = {"type": "error", "message": "AI 服务暂时异常，请稍后重试"}
            yield f"data: {json.dumps(error, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        to_async_stream(
            limited_events(current_user.user_id, event_stream()),
            on_error=lambda exc: stream_error_event(exc, trace_id),
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/state/{thread_id}", response_model=ResponseVO[dict[str, Any]])
async def get_chat_state(
    thread_id: str,
    current_user: TokenUser = Depends(require_auth),
) -> ResponseVO[dict[str, Any]]:
    """获取会话状态和消息历史"""
    state = get_chat_workflow_state(_chat_thread_id(current_user, thread_id))
    if state is None:
        return ResponseVO.error(404, "会话不存在或已过期")

    return ResponseVO.success({"messages": state.get("messages", [])})


@router.delete("/state/{thread_id}", response_model=ResponseVO[dict[str, Any]])
async def delete_chat_state(
    thread_id: str,
    current_user: TokenUser = Depends(require_auth),
) -> ResponseVO[dict[str, Any]]:
    """删除会话"""
    try:
        checkpointer = chat_workflow.checkpointer
        if hasattr(checkpointer, "delete_thread"):
            checkpointer.delete_thread(_chat_thread_id(current_user, thread_id))
        return ResponseVO.success({"thread_id": thread_id})
    except (redis.RedisError, OSError, ValueError, TypeError) as e:
        return ResponseVO.error(500, f"删除失败: {e!s}")


@router.post("/state/batch-delete", response_model=ResponseVO[dict[str, Any]])
async def batch_delete_chat_state(
    thread_ids: list[str],
    current_user: TokenUser = Depends(require_auth),
) -> ResponseVO[dict[str, Any]]:
    """批量删除会话"""
    try:
        checkpointer = chat_workflow.checkpointer
        deleted_count = 0
        for thread_id in thread_ids:
            if hasattr(checkpointer, "delete_thread"):
                checkpointer.delete_thread(_chat_thread_id(current_user, thread_id))
                deleted_count += 1
        return ResponseVO.success({"deleted_count": deleted_count})
    except (redis.RedisError, OSError, ValueError, TypeError) as e:
        return ResponseVO.error(500, f"批量删除失败: {e!s}")


@router.get("/history", response_model=ResponseVO[list[dict[str, Any]]])
def get_chat_history(
    current_user: TokenUser = Depends(require_auth),
) -> ResponseVO[list[dict[str, Any]]]:
    """获取会话历史列表（同步函数：内部为阻塞式 Redis 调用，由 FastAPI 线程池执行）"""
    try:
        checkpointer = chat_workflow.checkpointer
        if not hasattr(checkpointer, "list_threads"):
            return ResponseVO.success([])

        # 只取当前用户命名空间下的会话，避免被其他用户挤占、也避免跨用户越权可见
        prefix = _chat_thread_id(current_user, "").rsplit(":", 1)[0] + ":"
        threads = checkpointer.list_threads(limit=100, prefix=prefix)
        # list_threads 已返回 {thread_id, ns, preview, updated_at}
        result = [
            {
                "thread_id": public_id,
                "preview": t.get("preview", "新对话"),
                "updated_at": t.get("updated_at", None),
            }
            for t in threads
            if (public_id := _public_thread_id(current_user, t.get("thread_id", "")))
        ]
        return ResponseVO.success(result)
    except (redis.RedisError, OSError, ValueError, TypeError) as e:
        return ResponseVO.error(500, f"获取历史失败: {e!s}")
