"""用本地 aiohttp 服务和真实 botpy BotHttp 验证扩展的公共响应解码。"""

import asyncio
import json
import unittest
from collections import Counter
from contextlib import nullcontext
from contextvars import ContextVar
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from botpy import http as sdk
from yarl import URL

from api_contract_test import RecordingSvc, view_for
from api.group import GroupAPI
from core.errors import QQOfficeAPIError, QQOfficeGatewayError
from http_capture_test import generation


JSON = "application/json"
CHARSET = "application/json; charset=utf-8"


class LoopbackHTTP(sdk.BotHttp):
    def __init__(self, server, *, app_id="local", token="local", is_sandbox=False):
        super().__init__(timeout=3, is_sandbox=is_sandbox)
        self._session = ClientSession()
        self._token = SimpleNamespace(app_id=app_id, check_token=AsyncMock(), get_string=lambda: token)
        self.urls = []
        send = self._session.request

        def send_to_loopback(method, url, **kwargs):
            self.urls.append(str(url))
            return send(method, server.make_url(URL(url).relative()), **kwargs)

        self._session.request = send_to_loopback


class SuccessResponseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.responses = {}
        self.requests = Counter()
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
        self.requests[request.method, request.path] += 1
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
        self.assertEqual(self.requests["POST", "/denied"], 2)

    async def assert_recall_failure(self, status, content_type, body, expected_error, *, sdk_only=False):
        path = "/v2/groups/G/messages/M"
        self.responses[path] = body, content_type, status
        self.requests.clear()
        capture = (patch("core.client.capture_response_status", lambda _: nullcontext({}))
                   if sdk_only else nullcontext())
        with capture, self.assertRaises(expected_error) as raised:
            await GroupAPI(self.view).recall("G", "M")
        self.assertEqual(self.requests, {("DELETE", path): 1})
        return raised.exception

    async def test_group_recall_preserves_terminal_codes(self):
        for code, actor in ((40064009, "其他成员"), (40064010, "本机器人")):
            code_only = json.dumps({"code": code}).encode()
            sdk_message = json.dumps({"message": f"request id 11244; bizCode={code}"}).encode()
            cases = (
                (403, JSON, json.dumps({"code": code, "message": "rejected"}).encode(), False),
                (400, JSON, code_only, False), (403, CHARSET, code_only, False),
                (200, JSON, code_only, False),
                (429, JSON, code_only, False),
                (403, "text/plain", str(code).encode(), False),
                (400, "text/plain", f"recall failed: code={code}".encode(), False),
                (500, "text/plain", f"recall failed: code={code}".encode(), False),
                (500, JSON, sdk_message, True),
                (500, "text/plain", str(code).encode(), True),
            )
            for status, content_type, body, sdk_only in cases:
                with self.subTest(code=code, status=status, body=body, sdk_only=sdk_only):
                    error = await self.assert_recall_failure(status, content_type, body, QQOfficeAPIError,
                                                             sdk_only=sdk_only)
                    self.assertEqual(error.code, code)
                    self.assertIn(actor, error.advice)
                    if code == 40064010:
                        self.assertIn("不能重复", error.advice)
                    if status >= 400 and content_type == JSON and body == code_only:
                        self.assertIsInstance(error.__cause__, KeyError)
                        self.assertEqual(error.raw, {"code": code})
                    if sdk_only:
                        self.assertIsInstance(error.raw, sdk.ServerError)

    async def test_group_recall_does_not_replay_unknown_writes(self):
        for status, content_type, body in (
            (429, "text/plain", b"11244"), (502, "text/plain", b"429"),
            (502, "text/plain", b"proxy mentions HTTP 429 and token code=11244"),
            (502, "text/plain", b"upstream ticket 40064009"),
            (503, JSON, b'{"message":"upstream mentions token 11244"}'),
            (502, JSON, b'{"message":"proxy diagnostic: token code=11244"}'),
            (403, "text/html", b"<html>code=40064010</html>"),
        ):
            with self.subTest(status=status, body=body):
                error = await self.assert_recall_failure(status, content_type, body, QQOfficeGatewayError)
                self.assertEqual((error.status, error.trace_id), (status, "loopback"))
        await self.assert_recall_failure(500, JSON, b'{"message":"upstream token 11244, HTTP 429"}',
                                         QQOfficeGatewayError, sdk_only=True)
        await self.assert_recall_failure(500, "text/html", b"<html>code=40064010" + b" " * 2048 + b"</html>",
                                         QQOfficeGatewayError, sdk_only=True)
        await self.assert_recall_failure(401, JSON, b'{"trace":"11244"}', KeyError)

    async def test_invalid_or_scalar_writes_are_not_replayed(self):
        for content_type in (JSON, CHARSET, "text/html"):
            for body in (b'broken 11244', b'<html>429</html>', b' \r\n', b'null', b'7', b'false',
                         b'""', b'"{}"', b'"[1]"', b'\xff', b'{"n":NaN}', b'[Infinity]', b'\v{}\f'):
                with self.subTest(content_type=content_type, body=body):
                    self.responses["/write"] = body, content_type, 200
                    before = self.requests["POST", "/write"]
                    with self.assertRaises(QQOfficeGatewayError) as raised:
                        await self.view.call("POST", "/write")
                    self.assertEqual(raised.exception.trace_id, "loopback")
                    self.assertEqual(self.requests["POST", "/write"], before + 1)

    async def test_timeouts_and_unobserved_empty_results(self):
        self.http.timeout = 0.25
        for path, trace in (("/before-headers", None), ("/partial-body", "loopback")):
            with self.subTest(path=path):
                with self.assertRaises(QQOfficeGatewayError) as raised:
                    await self.view.call("POST", path)
                self.assertEqual((raised.exception.status, raised.exception.trace_id), (504, trace))
                self.assertEqual(self.requests["POST", path], 1)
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
