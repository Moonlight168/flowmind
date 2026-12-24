"""
FlowMind AI 生成额度和并发租约，按已认证的用户跨实例计数。
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from uuid import uuid4

import redis
from fastapi import HTTPException

from app.config.settings import settings
from app.infra.logger import logger

_LEASE_SECONDS = 900
_WINDOW_SECONDS = 86400
_ACQUIRE = """
local now = tonumber(redis.call('TIME')[1])
local capacity = tonumber(ARGV[2])
local quota = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if capacity > 0 and redis.call('ZCARD', KEYS[1]) >= capacity then
    return -1
end
if quota > 0 and tonumber(redis.call('GET', KEYS[2]) or '0') >= quota then
    return redis.call('TTL', KEYS[2])
end
if quota > 0 and redis.call('INCR', KEYS[2]) == 1 then
    redis.call('EXPIRE', KEYS[2], tonumber(ARGV[5]))
end
if capacity > 0 then
    local lease = tonumber(ARGV[4])
    redis.call('ZADD', KEYS[1], now + lease, ARGV[1])
    redis.call('EXPIRE', KEYS[1], lease)
end
return -2
"""


@lru_cache(maxsize=1)
def _client() -> redis.Redis:
    config = settings.redis
    return redis.Redis(
        host=config.host,
        port=config.port,
        db=config.db,
        password=config.password,
        socket_timeout=2,
        socket_connect_timeout=2,
    )


@contextmanager
def generation_slot(user_id: int) -> Iterator[None]:
    """占用一次生成额度，直到模型实际结束或流迭代器关闭。"""
    concurrency = settings.generation_quota.concurrent
    daily = settings.generation_quota.daily
    if not concurrency and not daily:
        yield
        return
    active = f"flowmind:ai:{{{user_id}}}:active"
    usage = f"flowmind:ai:{{{user_id}}}:usage"
    lease = uuid4().hex
    _reserve(active, usage, lease, concurrency, daily)
    try:
        yield
    finally:
        if concurrency:
            try:
                _client().zrem(active, lease)
            except redis.RedisError:
                logger.warning("AI 生成租约释放失败，将自动过期")


def _reserve(active: str, usage: str, lease: str, concurrent: int, daily: int) -> None:
    try:
        result = int(
            _client().eval(
                _ACQUIRE,
                2,
                active,
                usage,
                lease,
                concurrent,
                daily,
                _LEASE_SECONDS,
                _WINDOW_SECONDS,
            )
        )
    except redis.RedisError as exc:
        raise HTTPException(503, "暂时无法检查 AI 额度，请稍后重试") from exc
    if result == -1:
        raise HTTPException(
            429, "当前账号同时只能运行一个 AI 任务，请等待当前生成完成后再试"
        )
    if result >= 0:
        raise HTTPException(
            429, "今日 AI 生成额度已用完", headers={"Retry-After": str(result)}
        )


def limited_events(user_id: int, source: Iterator[str]) -> Iterator[str]:
    """同步生成器持有租约，断开客户端时不会提前释放仍在运行的调用。"""
    try:
        with generation_slot(user_id):
            yield from source
    except HTTPException as exc:
        retry_after = (exc.headers or {}).get("Retry-After")
        event = {
            "type": "error",
            "message": exc.detail,
            "retryable": retry_after is None,
        }
        if retry_after is not None:
            event["retry_after_seconds"] = int(retry_after)
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
