"""绑定实例用户资料查询：真实 botpy URL、HTTP 响应和机器人级限流。"""

import asyncio
import json
import unittest
from collections import Counter

from aiohttp import web
from aiohttp.test_utils import TestServer
from botpy.http import Route

from http_success_response_test import LoopbackHTTP
from main_assembly_test import C, NS, adapter, service


class UserInfoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.received = []
        self.profile = {"username": "好友", "avatar": "https://example.invalid/avatar",
                        "allow_proactive_msg": False, "future": {"x": 0}}
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self.respond)
        self.server = await self.enterAsyncContext(TestServer(app, host="127.0.0.1"))
        self.svc, self.manager, _ = await self.enterAsyncContext(service(False, retry_max=2))

    def bind(self, pid, appid, *, sandbox=False):
        inst = adapter(pid, appid)
        if sandbox:
            inst.config["is_sandbox"] = True
            inst.meta = lambda: NS(name="qq_official_webhook", id=pid)
        http = LoopbackHTTP(self.server, app_id=appid, token=f"local-{pid}", is_sandbox=sandbox)
        self.addAsyncCleanup(http.close)
        inst.client.http = inst.client.api._http = http
        self.manager._inst_map[pid] = {"inst": inst}
        return self.svc.get_service().instance(pid), http

    async def respond(self, request):
        self.received.append((request.method, request.path, dict(request.query), await request.read(),
                              request.headers["X-Union-Appid"], request.headers["Authorization"]))
        if request.path == "/v2/users/stranger/info":
            return web.Response(status=403, body=b'{"code":40184001}', headers={"Content-Type": "application/json"})
        return web.Response(body=json.dumps(self.profile).encode(),
                            headers={"Content-Type": "application/json; charset=utf-8"})

    async def test_registered_lookup_preserves_payload_and_query(self):
        qq, http = self.bind("A", "app-A")
        self.assertIn("c2c.info", self.svc.registry.names())
        uid = "User-._~9"
        path = f"/v2/users/{uid}/info"
        params = {"lang": "zh CN", "note": "a&b=c", "user_openid": "not-the-target"}
        result = await qq.invoke("c2c.info", user_openid=uid, extra=params)
        self.assertEqual(result, self.profile)
        self.assertIs(result["allow_proactive_msg"], False)
        self.assertNotIn("union_openid", result)
        self.profile.update(username="新昵称", union_openid="union-A")
        self.assertEqual(await qq.c2c.info(uid), self.profile)
        self.assertEqual(http.urls, ["https://api.bot.qq.com" + path] * 2)
        self.assertEqual(self.received, [("GET", path, query, b"", "app-A", "local-A") for query in (params, {})])

    async def test_only_real_profile_get_uses_new_production_host(self):
        old, sandbox = Route.DOMAIN, Route.SANDBOX_DOMAIN
        qq, http = self.bind("A", "app-A")
        sq, sand_http = self.bind("S", "app-A", sandbox=True)
        path = "/v2/users/U/info"
        await qq.call("GET", path + "?lang=zh", scene="group")
        await qq.call("GET", "/v2/groups/G/info", endpoint_key="c2c.info")
        await qq.call("POST", path, scene="c2c", endpoint_key="c2c.info")
        await qq.call("GET", "/v2/users/U/nested/info", scene="c2c")
        await qq.c2c.send("U", "hello")
        await sq.c2c.info("U")
        await sq.group.info("G")
        self.assertEqual(http.urls, [f"https://api.bot.qq.com{path}?lang=zh", f"https://{old}/v2/groups/G/info",
                                     f"https://{old}{path}", f"https://{old}/v2/users/U/nested/info",
                                     f"https://{old}/v2/users/U/messages"])
        self.assertEqual(sand_http.urls, [f"https://{sandbox}{path}", f"https://{sandbox}/v2/groups/G/info"])
        self.assertEqual((Route.DOMAIN, Route.SANDBOX_DOMAIN), (old, sandbox))
        self.assertEqual(len(self.svc.routes.state_for(qq.robot_key).rate._buckets["c2c.info"].events), 1)

    async def test_rejects_unsafe_single_segments_before_request(self):
        qq, http = self.bind("A", "app-A")
        for uid in (None, 17, "", " ", ".", "..", "../other", "a/b", "a?query=yes", "a#frag",
                    "a%2Fb", "%2e%2e", "a\\b", "bad\n", "{other}"):
            with self.subTest(uid=uid):
                with self.assertRaisesRegex(C.QQOfficeNotSupported, "user_openid"):
                    await qq.c2c.info(uid)
                with self.assertRaisesRegex(C.QQOfficeNotSupported, "user_openid"):
                    await qq.call("GET", "/v2/users/{uid}/info", path_params={"uid": uid})
        self.assertEqual(http.urls, [])
        self.assertEqual(self.received, [])

    async def test_not_a_friend_code_only_is_not_empty_success(self):
        qq, http = self.bind("A", "app-A")
        with self.assertRaises(C.QQOfficeAPIError) as raised:
            await qq.c2c.info("stranger")
        self.assertEqual(raised.exception.code, 40184001)
        self.assertIn("无好友关系", raised.exception.advice)
        self.assertEqual(raised.exception.raw, {"code": 40184001})
        self.assertIsInstance(raised.exception.__cause__, KeyError)
        self.assertEqual(http.urls, ["https://api.bot.qq.com/v2/users/stranger/info"])

    async def test_named_and_raw_calls_share_one_robot_bucket(self):
        a, _ = self.bind("A", "shared")
        b, _ = self.bind("B", "shared")
        other, _ = self.bind("other", "other-app")
        sandbox, _ = self.bind("sandbox", "shared", sandbox=True)
        await asyncio.gather(*(a.c2c.info(f"U{i}") if i % 2 else b.call("GET", f"/v2/users/U{i}/info")
                               for i in range(10)))
        await asyncio.gather(b.call("GET", "/v2/users/eleventh/info", endpoint_key="default"),
                             a.call("GET", "/v2/groups/G/info"), other.c2c.info("U"), sandbox.c2c.info("U"))
        rate = self.svc.routes.state_for(a.robot_key).rate
        self.assertIs(rate, self.svc.routes.state_for(b.robot_key).rate)
        user, group = rate._buckets["c2c.info"], rate._buckets["group.info"]
        self.assertEqual((user.count, user.window, group.count, group.window), (10, 1, 30, 60))
        self.assertGreater(rate.total_waits, 0)
        for view in (other, sandbox):
            isolated = self.svc.routes.state_for(view.robot_key).rate
            self.assertIsNot(isolated, rate)
            self.assertEqual(isolated.total_waits, 0)
        self.assertEqual(Counter(row[-1] for row in self.received),
                         {"local-A": 6, "local-B": 6, "local-other": 1, "local-sandbox": 1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
