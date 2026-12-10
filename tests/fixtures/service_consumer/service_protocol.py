"""消费方接收官机扩展事件的原生回调契约。"""

from typing import Protocol

from astrbot.api.star import service_contract


@service_contract("events")
class Events(Protocol):
    async def on_event(self, event: dict) -> None: ...
