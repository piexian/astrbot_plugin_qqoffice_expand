"""通过宿主自动重绑官机服务，并记录每次回调。"""

import asyncio

from astrbot.api.star import ServiceRequirement, Star, requires_services

from .service_protocol import Events


@requires_services([
    ServiceRequirement("office", "piexian/astrbot_plugin_qqoffice_expand", "qq-office"),
])
class Consumer(Star):
    async def initialize(self):
        self.events = []
        self.transitions = asyncio.Queue()
        self.context.service.provide((Events, self))
        self.context.service.attach(self)

    async def on_services_ready(self):
        self.subscription = await self.office.subscribe(self.plugin_id, "events")
        self.transitions.put_nowait("ready")

    async def on_services_lost(self):
        self.transitions.put_nowait("lost")

    async def on_event(self, event: dict) -> None:
        self.events.append(event)
