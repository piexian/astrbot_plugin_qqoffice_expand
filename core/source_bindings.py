"""实例身份与本次插件加载签发的事件引用。"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from secrets import token_urlsafe

from .errors import StaleSourceEvent
from .routing import BoundSource, RobotKey

ReplyTarget = tuple[str | None, str | None, str | None, str | None, str | None]


@dataclass(frozen=True, slots=True)
class BindingSource:
    """事件目标、窗口和引用索引只保存在提供方。"""

    bound: BoundSource
    target: ReplyTarget | None = None
    ref_id: str | None = None


class SourceBindings:
    """按到达顺序淘汰旧事件，失效的事件引用不能解析成主动引用。"""

    def __init__(self, limit: int = 8192):
        self._limit = limit
        self._events: OrderedDict[str, BindingSource] = OrderedDict()

    @staticmethod
    def instance_binding(bound: BoundSource) -> dict:
        return {"kind": "instance", "platform_id": bound.platform_id,
                "appid": bound.robot_key.appid, "environment": bound.robot_key.environment}

    def _event_binding(self, bound: BoundSource, source_id: str) -> dict:
        return {**self.instance_binding(bound), "kind": "event",
                "generation": bound.source_generation, "source_id": source_id}

    def issue(self, source: BindingSource) -> dict:
        if source.bound.source_generation is None or source.target is None:
            raise StaleSourceEvent("不能签发没有挂载代次或事件来源的引用")
        source_id = token_urlsafe(24)
        self._events[source_id] = source
        if len(self._events) > self._limit:
            self._events.popitem(last=False)
        return self._event_binding(source.bound, source_id)

    def resolve(self, binding: dict) -> BindingSource:
        if type(binding) is not dict:
            raise StaleSourceEvent("需要实例引用或已签发的事件引用")
        if binding.get("kind") == "instance":
            fields = ("platform_id", "appid", "environment")
            if (binding.keys() != {"kind", *fields}
                    or not all(type(binding[k]) is str and binding[k] for k in fields)):
                raise StaleSourceEvent("实例引用缺少身份或包含额外字段")
            key = RobotKey(binding["appid"], binding["environment"])
            return BindingSource(BoundSource.for_instance(binding["platform_id"], key))
        source_id = binding.get("source_id")
        if binding.get("kind") == "event" and type(source_id) is str:
            source = self._events.get(source_id)
            if (source is not None and type(binding.get("generation")) is int
                    and binding == self._event_binding(source.bound, source_id)):
                return source
        raise StaleSourceEvent("事件引用缺失、已失效或与签发内容不符")

    def clear(self) -> None:
        self._events.clear()
