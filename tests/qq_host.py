"""从真实 botpy 网关或带签名的 Webhook 投递 QQ 事件，并在回环 HTTP 记录出站请求。"""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestServer
from botpy import BotWebSocket, Client, ConnectionSession, Intents
from httpx import ASGITransport, AsyncClient

import host_fixture  # noqa: F401  # 在导入平台模块前隔离宿主数据目录。
from loopback_http import LoopbackHTTP

from astrbot.core.platform.sources.qqofficial.qqofficial_platform_adapter import QQOfficialPlatformAdapter
from astrbot.core.platform.sources.qqofficial_webhook.qo_webhook_adapter import QQOfficialWebhookPlatformAdapter
from astrbot.core.platform.sources.qqofficial_webhook.qo_webhook_server import QQOfficialWebhook, _sign_qq_webhook_payload


class QQHost:
    def __init__(self, mode, appid, http, requests, *, native_buttons):
        self.native_events = asyncio.Queue()
        config = {"id": mode, "appid": appid, "secret": "offline-fixture",
                  "enable_group_c2c": True, "enable_guild_direct_message": True}
        cls = QQOfficialPlatformAdapter if mode == "ws" else QQOfficialWebhookPlatformAdapter
        self.inst = cls(config, {}, self.native_events)
        if not native_buttons:
            self.inst.client = Client(intents=Intents(interaction=True), bot_log=False)
        self.client = self.inst.client
        self.http = self.client.http = self.client.api._http = http
        self.received = requests
        self.request_received = asyncio.Event()
        self.gateway = None
        if mode == "ws":
            self.connection = ConnectionSession(1, None, self.client.ws_dispatch, api=self.client.api)
            self.client._connection = self.connection
            self.gateway = BotWebSocket({}, self.connection)
        else:
            helper = QQOfficialWebhook(config, self.native_events, self.client)
            helper.http, helper.api = http, self.client.api
            helper._setup_connection()
            self.inst.webhook_helper = helper
            self.connection = helper._connection
        self.manager = SimpleNamespace(_inst_map={mode: {"inst": self.inst}})
        self.tasks = []
        schedule = self.client._schedule_event

        def track(*args, **kwargs):
            task = schedule(*args, **kwargs)
            self.tasks.append(task)
            return task

        self.client._schedule_event = track

    async def deliver(self, name, data, payload_id, bus):
        body = json.dumps({"op": 0, "s": 1, "t": name, "id": payload_id, "d": data}).encode()
        if self.gateway is not None:
            await self.gateway.on_message(None, body)
        else:
            helper = self.inst.webhook_helper
            stamp = "1700000000"
            headers = {"Content-Type": "application/json", "X-Signature-Timestamp": stamp,
                       "X-Signature-Ed25519": _sign_qq_webhook_payload(helper.secret, stamp, body)}
            async with AsyncClient(transport=ASGITransport(app=helper.server.app), base_url="http://127.0.0.1") as client:
                response = await client.post("/astrbot-qo-webhook/callback", content=body, headers=headers)
            response.raise_for_status()
            assert response.json() == {"opcode": 12}, response.text
        await asyncio.gather(*self.tasks)
        self.tasks.clear()
        while bus._tasks:
            await asyncio.gather(*list(bus._tasks))
            await asyncio.sleep(0)

    async def emit(self, kind, iid, resolved, bus):
        await self.deliver("INTERACTION_CREATE", {
            "id": iid, "type": kind, "scene": "c2c", "user_openid": "U",
            "data": {"type": kind, "resolved": resolved},
        }, f"gateway-{iid}", bus)

    def requests(self):
        return [(method, path, body) for method, path, body, _ in self.received]


@asynccontextmanager
async def qq_host(mode, *, appid="test-app", native_buttons=True):
    received = []

    async def record(request):
        body = await request.json() if request.can_read_body else None
        received.append((request.method, request.path, body, request.headers["X-Union-Appid"]))
        host.request_received.set()
        if request.path in ("/array", "/guilds/guild/channels"):
            payload = [{"id": appid}]
        else:
            payload = {"id": appid}
        return web.Response(body=json.dumps(payload).encode(), content_type="application/json")

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", record)
    async with TestServer(app, host="127.0.0.1") as server:
        http = LoopbackHTTP(server, app_id=appid)
        try:
            host = QQHost(mode, appid, http, received, native_buttons=native_buttons)
            yield host
        finally:
            await http.close()
