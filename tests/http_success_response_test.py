"""用本地 aiohttp 服务和真实 botpy BotHttp 验证扩展的公共响应解码。"""

import asyncio
import unittest
from collections import Counter
from contextvars import ContextVar
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from botpy import http as sdk

from api_contract_test import RecordingSvc, view_for
from core.errors import QQOfficeAPIError, QQOfficeGatewayError
from http_capture_test import generation


JSON = "application/json"
CHARSET = "application/json; charset=utf-8"


class LoopbackHTTP(sdk.BotHttp):
    def __init__(self, server):
        super().__init__(timeout=3)
        self.server = server
        self._session = ClientSession()
        self._token = SimpleNamespace(app_id="local", check_token=AsyncMock(), get_string=lambda: "local")

    async def request(self, route, **kwargs):
        local = SimpleNamespace(method=route.method, path=route.path, url=self.server.make_url(route.path))
        return await super().request(local, **kwargs)


class SuccessResponseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.responses = {}
        self.writes = Counter()
        self.release = asyncio.Event()
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self.respond)
        server = TestServer(app, host="127.0.0.1")
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.http = LoopbackHTTP(server)
        self.addAsyncCleanup(self.http.close)
        self.addCleanup(self.release.set)
        svc = RecordingSvc()
        svc.config["retry_max"] = 2
        svc.add("local", "APP").client.api._http = self.http
        self.view = view_for(svc, "local")

    async def respond(self, request):
        if request.method == "POST":
            self.writes[request.path] += 1
        headers = {"x-tps-trace-id": "loopback"}
        if request.path in ("/before-headers", "/partial-body"):
            response = web.StreamResponse(headers={**headers, "Content-Type": CHARSET})
            if request.path == "/partial-body":
                await response.prepare(request)
                await response.write(b'{"partial":')
            await self.release.wait()
            return response
        body, content_type, status = self.responses[request.path]
        return web.Response(status=status, body=body, headers={**headers, "Content-Type": content_type})

    async def test_objects_arrays_and_actual_empty_bodies(self):
        for content_type in (CHARSET, JSON):
            for body, status, expected in (
                (b'{"id":"M","ext_info":{"idx":1}}', 200, {"id": "M", "ext_info": {"idx": 1}}),
                (b'[{"code":11253}]', 200, [{"code": 11253}]),
                (b'{"code":true}', 200, {"code": True}), (b'[]', 202, []),
                (b'{"id":"new"}', 201, {"id": "new"}), (b'', 200, {}), (b'', 204, {}),
            ):
                with self.subTest(content_type=content_type, body=body, status=status):
                    self.responses["/result"] = body, content_type, status
                    self.assertEqual(await self.view.call("GET", "/result"), expected)

    async def test_business_code_without_message_is_not_success(self):
        for content_type in (CHARSET, JSON):
            with self.subTest(content_type=content_type):
                self.responses["/denied"] = b'{"code":11253}', content_type, 200
                with self.assertRaises(QQOfficeAPIError) as raised:
                    await self.view.call("POST", "/denied")
                self.assertEqual(raised.exception.code, 11253)
                self.assertEqual(raised.exception.raw, {"code": 11253})
        self.assertEqual(self.writes["/denied"], 2)

    async def test_invalid_or_scalar_writes_are_not_replayed(self):
        for content_type in (JSON, CHARSET, "text/html"):
            for body in (b'broken 11244', b'<html>429</html>', b' \r\n', b'null', b'7', b'false',
                         b'""', b'"{}"', b'"[1]"', b'\xff', b'{"n":NaN}', b'[Infinity]', b'\v{}\f'):
                with self.subTest(content_type=content_type, body=body):
                    self.responses["/write"] = body, content_type, 200
                    before = self.writes["/write"]
                    with self.assertRaises(QQOfficeGatewayError) as raised:
                        await self.view.call("POST", "/write")
                    self.assertEqual(raised.exception.trace_id, "loopback")
                    self.assertEqual(self.writes["/write"], before + 1)

    async def test_timeouts_and_unobserved_empty_results(self):
        self.http.timeout = 0.25
        for path, trace in (("/before-headers", None), ("/partial-body", "loopback")):
            with self.subTest(path=path):
                with self.assertRaises(QQOfficeGatewayError) as raised:
                    await self.view.call("POST", path)
                self.assertEqual((raised.exception.status, raised.exception.trace_id), (504, trace))
                self.assertEqual(self.writes[path], 1)
        for empty in (None, "", b""):
            with self.subTest(empty=empty), patch.object(self.http, "request", return_value=empty) as request:
                with self.assertRaises(QQOfficeGatewayError):
                    await self.view.call("POST", "/unobserved")
                request.assert_awaited_once()

    async def test_upgrade_while_status_only_observer_is_in_use(self):
        original = sdk._handle_response
        current = ContextVar("legacy_capture", default=None)

        async def legacy(response):
            result = await original(response)
            if (info := current.get()) is not None:
                info["status"] = response.status
            return result

        state = {"current": current, "users": 1, "installed": legacy, "previous": original}
        self.responses["/during-upgrade"] = b'["ok"]', CHARSET, 200
        with (patch.object(sdk, "_qqoffice_response_capture", state, create=True),
              patch.object(sdk, "_handle_response", legacy)):
            self.assertEqual(await self.view.call("GET", "/during-upgrade"), ["ok"])
            self.assertEqual(state["users"], 1)
            self.assertIs(sdk._handle_response, state["installed"])
            self.assertIs(state["previous"], original)
            self.assertEqual(await self.http.request(sdk.Route("GET", "/during-upgrade")), '["ok"]')

    async def test_overlapping_generation_keeps_native_sdk_result(self):
        self.responses.update({"/native": (b'{"native":true}', CHARSET, 200),
                               "/array": (b'[42]', CHARSET, 200), "/empty": (b'', JSON, 200)})
        original = sdk._handle_response
        with generation("other_capture").capture_response_status(sdk) as outer:
            native, array, empty = await asyncio.gather(
                self.http.request(sdk.Route("GET", "/native")),
                self.view.call("GET", "/array"), self.view.call("GET", "/empty"),
            )
            self.assertEqual((native, array, empty), ('{"native":true}', [42], {}))
            self.assertEqual(outer, {"status": 200})
        self.assertIs(sdk._handle_response, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
