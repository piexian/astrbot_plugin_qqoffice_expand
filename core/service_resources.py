"""原生插件服务拥有的事件订阅和输入状态任务。"""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
from collections import OrderedDict
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from astrbot.api.star import ServiceUnavailableError

from .errors import QQOfficeAPIError, QQOfficeGatewayError, RATE_LIMITED_CODES, TOKEN_EXPIRED_CODES

if TYPE_CHECKING:
    from ..main import BoundView, Main
    from .events import QQOfficeEvent

__all__ = ["ServiceResources"]

_INPUT_KEEPALIVE_INTERVAL = 50.0
_FINISHED_INPUT_LIMIT = 128
_SERVICE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_logger = logging.getLogger(__name__)


def _plugin_id(value: str | None, name: str) -> str:
    parts = value.split("/") if isinstance(value, str) else []
    if len(parts) != 2 or not all(
        p and p.isprintable() and p == p.strip() and p == p.lower() and ":" not in p
        for p in parts
    ):
        raise ValueError(f"{name} 必须是完整的小写 author/name")
    return value


class _SubscriptionKey(NamedTuple):
    plugin_id: str
    service_id: str
    event_type: str | None
    scope: tuple[str, str, str] | None


def _error_name(exc: BaseException) -> str:
    if isinstance(exc, (QQOfficeAPIError, QQOfficeGatewayError)):
        return f"{type(exc).__name__}:{exc.code}"
    return type(exc).__name__


@dataclass(slots=True)
class _InputTask:
    owner: str
    task: asyncio.Task[None] = field(init=False)
    sent: int = 0
    last_error: str | None = None

    def snapshot(self) -> dict:
        error = self.last_error
        if self.task.cancelled():
            state = "cancelled"
        elif self.task.done():
            exc = self.task.exception()
            state = "failed" if exc else "finished"
            if exc:
                error = _error_name(exc)
        else:
            state = "cancelling" if self.task.cancelling() else "running"
        return {"state": state, "sent": self.sent, "error": error}


class ServiceResources:
    """按消费者登记订阅和续发任务，在插件卸载时回收。"""

    def __init__(self, plugin: Main, view_for: Callable[[dict], BoundView],
                 describe_event: Callable[[QQOfficeEvent], dict]):
        self._plugin = plugin
        self._view_for = view_for
        self._describe_event = describe_event
        self._closed = False
        self._subscriptions: dict[str, tuple[_SubscriptionKey, Callable[[], None]]] = {}
        self._subscription_ids: dict[_SubscriptionKey, str] = {}
        self._inputs: dict[str, _InputTask] = {}
        self._finished: OrderedDict[str, dict] = OrderedDict()
        self._owner_drains: dict[str, asyncio.Future] = {}

    def _check_open(self, owner: str | None = None) -> None:
        if self._closed:
            raise RuntimeError("插件服务资源已关闭")
        if owner in self._owner_drains:
            raise RuntimeError("正在回收该插件的服务资源")

    async def subscribe(self, plugin_id: str, service_id: str, event_type: str | None = None,
                        binding: dict | None = None) -> str:
        """在 on_services_ready 或命令中登记已发布的 on_event 服务，重复登记返回同一 ID。"""
        self._check_open(_plugin_id(plugin_id, "plugin_id"))
        if not isinstance(service_id, str) or not _SERVICE_ID.fullmatch(service_id):
            raise ValueError("service_id 必须是小写连字符服务名")
        if event_type is not None:
            if not isinstance(event_type, str) or not event_type.strip():
                raise ValueError("event_type 必须是非空事件名或 None")
            event_type = event_type.strip().upper()

        service = await self._plugin.context.service.require(plugin_id, service_id, timeout=0)
        if not callable(getattr(service, "on_event", None)):
            raise ValueError(f"回调服务 {plugin_id}:{service_id} 未提供 on_event")

        view = self._view_for(binding) if binding is not None else None
        scope = None
        if view is not None:
            robot = view.robot_key
            scope = (view.platform_id, robot.appid, robot.environment)
        key = _SubscriptionKey(plugin_id, service_id, event_type, scope)
        if key in self._subscription_ids:
            return self._subscription_ids[key]
        subscription_id = secrets.token_urlsafe(24)

        async def deliver(event: QQOfficeEvent) -> None:
            if subscription_id not in self._subscriptions:
                return
            try:
                service = await self._plugin.context.service.require(plugin_id, service_id, timeout=0)
            except ServiceUnavailableError:
                await self.unsubscribe(subscription_id)
                return
            if subscription_id in self._subscriptions:
                await service.on_event(self._describe_event(event))

        if view is not None:
            off = view.on_any(deliver) if event_type is None else view.on(event_type, deliver)
        elif event_type is None:
            off = self._plugin.event_bus.on_any(deliver)
        else:
            off, first = self._plugin.event_bus.on(event_type, deliver)
            if first:
                try:
                    self._plugin.refresh()
                except Exception:
                    off()
                    raise
        self._subscriptions[subscription_id] = (key, off)
        self._subscription_ids[key] = subscription_id
        return subscription_id

    def _detach(self, subscription_id: str) -> bool:
        entry = self._subscriptions.pop(subscription_id, None)
        if entry is None:
            return False
        key, off = entry
        del self._subscription_ids[key]
        off()
        return True

    async def unsubscribe(self, subscription_id: str) -> bool:
        """撤销订阅，已经排队的旧投递也会跳过。"""
        if not self._detach(subscription_id):
            return False
        self._plugin.refresh()
        return True

    async def input_notify(self, view: BoundView, openid: str, *, seconds: int = 60,
                           input_type: int = 1, msg_id: str | None = None, keepalive: bool = False,
                           extra: dict | None = None, owner_plugin_id: str | None = None) -> dict | str:
        """单次发送返回官方响应；续发需要已启用并完成初始化的所有者，返回任务 ID。"""
        self._check_open()
        if not isinstance(keepalive, bool):
            raise ValueError("keepalive 必须是布尔值")
        options = dict(seconds=seconds, input_type=input_type, msg_id=msg_id, extra=extra)
        if not keepalive:
            return await view.c2c.input_notify(openid, **options)

        owner = _plugin_id(owner_plugin_id, "owner_plugin_id")
        self._check_open(owner)
        if not any(
            star.plugin_id == owner and star.activated and star.initialized and star.star_cls is not None
            for star in self._plugin.context.get_all_stars()
        ):
            raise ValueError(f"owner_plugin_id 不属于已启用并完成初始化的插件：{owner}")
        options["extra"] = deepcopy(extra)
        job = _InputTask(owner)
        task_id = secrets.token_urlsafe(24)
        job.task = asyncio.create_task(self._renew_input(job, view, openid, options))
        self._inputs[task_id] = job
        job.task.add_done_callback(lambda _: self._finish_input(task_id))
        return task_id

    async def _renew_input(self, job: _InputTask, view: BoundView, openid: str, options: dict) -> None:
        while True:
            try:
                await view.c2c.input_notify(openid, **options)
            except Exception as exc:
                # 临时传输和限流错误留到下一周期，路由失效或永久拒绝则结束任务。
                retryable = isinstance(exc, (OSError, QQOfficeGatewayError)) or (
                    isinstance(exc, QQOfficeAPIError)
                    and (exc.code in RATE_LIMITED_CODES or exc.code in TOKEN_EXPIRED_CODES or exc.code == 401)
                )
                if not retryable:
                    raise
                job.last_error = _error_name(exc)
                _logger.warning("输入状态续发等待下一周期：%s", job.last_error)
            else:
                job.sent += 1
                job.last_error = None
            await asyncio.sleep(_INPUT_KEEPALIVE_INTERVAL)

    def _finish_input(self, task_id: str) -> None:
        status = self._inputs.pop(task_id).snapshot()
        if status["state"] == "failed":
            _logger.warning("输入状态续发已停止：%s", status["error"])
        self._finished[task_id] = status
        if len(self._finished) > _FINISHED_INPUT_LIMIT:
            self._finished.popitem(last=False)

    async def input_status(self, task_id: str) -> dict:
        """查询活动任务或最近结束的任务，未知 ID 的状态为 not_found。"""
        job = self._inputs.get(task_id)
        status = job.snapshot() if job else self._finished.get(task_id, {"state": "not_found"})
        return {"task_id": task_id, **status}

    @staticmethod
    def _cancel(tasks: Iterable[asyncio.Task]) -> asyncio.Future:
        tasks = tuple(tasks)
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        return asyncio.gather(*tasks, return_exceptions=True)

    async def cancel_input(self, task_id: str) -> bool:
        """取消续发并等待退出，只有首次取消活动任务返回 True。"""
        job = self._inputs.get(task_id)
        if job is None or job.task.done():
            return False
        first = not job.task.cancelling()
        await asyncio.shield(self._cancel([job.task]))
        return first

    async def remove_owner(self, plugin_id: str) -> None:
        """撤销消费者的全部订阅，并等待其续发任务结束。"""
        drain = self._owner_drains.get(plugin_id)
        if drain is not None:
            await asyncio.shield(drain)
            return
        ids = [sid for sid, (key, _) in self._subscriptions.items() if key.plugin_id == plugin_id]
        for sid in ids:
            self._detach(sid)
        jobs = [job.task for job in self._inputs.values() if job.owner == plugin_id]
        if jobs:
            drain = self._owner_drains[plugin_id] = self._cancel(jobs)
            drain.add_done_callback(lambda _: self._owner_drains.pop(plugin_id))
        if ids:
            self._plugin.refresh()
        if drain is not None:
            await asyncio.shield(drain)

    async def close(self) -> None:
        """拒绝新资源，撤销全部订阅并等待所有续发任务结束。"""
        self._closed = True
        for sid in list(self._subscriptions):
            self._detach(sid)
        if self._inputs:
            await asyncio.shield(self._cancel(job.task for job in self._inputs.values()))
