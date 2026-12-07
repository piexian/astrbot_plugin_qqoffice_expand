"""官方契约与补丁生命周期回归（N 实例版）；所有 HTTP/网关输入均为本地桩。

运行环境：bwrap 禁网沙箱，PYTHONPATH=/deps:/plugin（/deps 为本体 venv 只读依赖）。
"""

import asyncio
import importlib
import inspect
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.c2c import C2CAPI
from api.group import GroupAPI
from api.guild import GuildAPI
from core.builders import btn
from core.client import (generate_msg_seq, resolve_endpoint_key, execute_call,
                         upload_media_bound, material_upload_bound)
from core.errors import QQOfficeAPIError, QQOfficeGatewayError, QQOfficeNotSupported, from_http_response
from core.events import AdapterPatcher, EVENT_SPECS, EventBus, normalize_event, _PLUGIN_INTENT_BITS
from core.ratelimit import ENDPOINT_LIMITS, RateLimiter, _ProactiveQuota
from core.refstore import RefStore
from core.registry import collect_methods
from core.routing import BoundSource, RobotKey, RobotStates, RouteCore


class FakeMeta:
    def __init__(self, name, pid):
        self.name, self.id = name, pid


class FakeHttp:
    def __init__(self, appid, token=True):
        self.appid = appid
        self._token = object() if token else None
        self.requests = []
        self.response = {}
        self.status = 200

    async def request(self, route, **kwargs):
        self.requests.append((route.method, route.path, kwargs))
        if self.status >= 400:
            raise RuntimeError(f"ServerError: HTTP {self.status}")
        return self.response


class FakeApi:
    def __init__(self, http):
        self._http = http


class FakeClient:
    def __init__(self, appid, token=True):
        self.api = FakeApi(FakeHttp(appid, token))
        self.closed = False
        self.intents = 0

    def is_closed(self):
        return self.closed


class FakeAdapter:
    def __init__(self, pid, appid, mode="ws", sandbox=False):
        self.meta_obj = FakeMeta("qq_official_webhook" if mode == "webhook" else "qq_official", pid)
        self.config = {"id": pid, "appid": appid, "secret": "s", "is_sandbox": sandbox}
        self.appid = appid
        self.client = FakeClient(appid)
        self.client_self_id = f"uuid-{pid}"

    def meta(self):
        return self.meta_obj

    def get_client(self):
        return self.client


class FakeManager:
    def __init__(self):
        self._inst_map = {}


class RecordingSvc:
    """svc 桩：routes + refstore + config，HTTP 响应可编程。"""

    def __init__(self):
        self.manager = FakeManager()
        self.refstore = RefStore(None, ttl_days=0)
        self.config = {"retry_max": 0}
        self.states = RobotStates()
        self.routes = RouteCore(self.manager, self.states)
        self.logs = []

    def _log(self, level, message):
        self.logs.append((level, message))

    def add(self, pid, appid, mode="ws"):
        ad = FakeAdapter(pid, appid, mode)
        self.manager._inst_map[pid] = {"inst": ad, "client_id": ad.client_self_id}
        self.routes.refresh_all()
        return ad

    def http_of(self, pid):
        return self.manager._inst_map[pid]["inst"].client.api._http


class _View:
    """最小 BoundView 桩：call 直连 execute_call（与 main.BoundView 一致）。"""
    def __init__(self, svc, bound):
        self._svc, self._bound = svc, bound

    async def call(self, method, path, **kwargs):
        return await execute_call(self._svc, self._bound, method, path, **kwargs)


def view_for(svc, pid, mode="instance"):
    route = svc.routes.route_of(pid)
    return _View(svc, BoundSource.for_instance(pid, route.robot_key))


class RemoveMembersTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        svc = RecordingSvc()
        svc.add("g", "APP1")
        self.group = GroupAPI(view_for(svc, "g"))
        self.http = svc.http_of("g")

    def sent_requests(self):
        return [(method, path, kw["json"]) for method, path, kw in self.http.requests]

    async def test_sends_only_final_member_list(self):
        self.http.response = {"remove_members_result": "success"}
        full = [f"M{i}" for i in range(20)]
        options = {"add_to_member_blacklist": False, "member_openids": full}
        for kwargs, expected in (({}, ["M"]), ({"add_to_member_blacklist": False}, ["M"]),
                                 ({"extra": options}, full)):
            with self.subTest(kwargs=kwargs):
                self.http.requests.clear()
                result = await self.group.remove_members("G", ["M"], **kwargs)
                self.assertEqual(result, {"remove_members_result": "success"})
                self.assertEqual(self.sent_requests(), [
                    ("POST", "/v2/groups/G/batch_remove_members", {"member_openids": expected}),
                ])
        self.assertEqual(options, {"add_to_member_blacklist": False, "member_openids": full})

    async def test_invalid_targets_and_legacy_flags_send_nothing(self):
        for invalid in ([], ["M"] * 21, "M", [""], [" \t"], ["M", 3], None):
            for members, kwargs in ((invalid, {}), (["M"], {"extra": {"member_openids": invalid}})):
                with self.subTest(members=members, kwargs=kwargs), self.assertRaisesRegex(
                    QQOfficeNotSupported, "member_openids"
                ):
                    await self.group.remove_members("G", members, **kwargs)
        for kwargs in ({"add_to_member_blacklist": True}, {"extra": {"add_to_member_blacklist": True}},
                       {"add_to_member_blacklist": True, "extra": {"add_to_member_blacklist": False}}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(QQOfficeNotSupported, r"group\.set_blacklist"):
                await self.group.remove_members("G", ["M"], **kwargs)
        with self.assertRaisesRegex(QQOfficeNotSupported, "仅支持 member_openids"):
            await self.group.remove_members("G", ["M"], extra={"op": "add"})
        self.assertEqual(self.http.requests, [])

    async def test_permission_switches_from_response_and_sdk_text(self):
        from botpy.errors import ForbiddenError

        for code, switch in ((40103012, "群主"), (40103011, "WEB 管理端")):
            with self.subTest(code=code):
                self.http.response = {"code": code, "message": "操作权限已关闭"}
                with self.assertRaises(QQOfficeAPIError) as structured:
                    await self.group.remove_members("G", ["M"])
                text = f"permission denied: code={code}"
                with patch.object(self.http, "request", side_effect=ForbiddenError(text)):
                    with self.assertRaises(QQOfficeAPIError) as sdk_text:
                        await self.group.remove_members("G", ["M"])
                for error in (structured.exception, sdk_text.exception, from_http_response(403, text)):
                    self.assertEqual(error.code, code)
                    self.assertIn(switch, error.advice)
                    self.assertIn("移除群成员", error.advice)

    async def test_explicit_blacklist_and_decline_keep_their_contracts(self):
        self.http.response = {"fail_openids": ["M2"]}
        result = await self.group.set_blacklist("G", "add", ["M1", "M2"])
        self.assertEqual(result, {"fail_openids": ["M2"]})
        self.http.response = {}
        approval = {"op": "decline", "join_request_id": "R", "add_to_member_blacklist": True}
        self.assertEqual(await self.group.join_approve("G", "M3", **approval), {})
        self.assertEqual(self.sent_requests(), [
            ("POST", "/v2/groups/G/member_blacklist", {"op": "add", "member_openids": ["M1", "M2"]}),
            ("POST", "/v2/groups/G/approval_join_request/M3", approval),
        ])
        self.http.response = {"code": 11253, "message": "permission denied"}
        with self.assertRaises(QQOfficeAPIError) as denied:
            await self.group.set_blacklist("G", "add", ["M2"])
        self.assertEqual(denied.exception.code, 11253)
        self.assertIn("白名单", denied.exception.advice)


class ContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_calls_route_to_matching_http_identity(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        svc.add("b", "APP2", mode="webhook")
        a, b = view_for(svc, "a")._bound, view_for(svc, "b")._bound
        http_a, http_b = svc.http_of("a"), svc.http_of("b")
        http_a.response = {"id": "1"}
        http_b.response = {"id": "2"}
        self.assertEqual(await execute_call(svc, a, "GET", "/users/@me"), {"id": "1"})
        self.assertEqual(await execute_call(svc, b, "GET", "/users/@me"), {"id": "2"})
        self.assertEqual(http_a.requests[-1][1], "/users/@me")
        self.assertEqual(http_b.requests[-1][1], "/users/@me")

    async def test_group_pagination_and_partial_failure(self):
        svc = RecordingSvc()
        svc.add("g", "APP1")
        bound = view_for(svc, "g")
        http = svc.http_of("g")
        http.response = {"members": [{"member_openid": "M1"}], "next_cursor": "page2"}
        group = GroupAPI(bound)
        first = await group.members("G1")
        await group.members("G1", cursor=first["next_cursor"])
        self.assertEqual(http.requests[-1][1], "/v2/groups/G1/members")
        self.assertEqual(http.requests[-1][2]["params"], {"cursor": "page2"})
        http.response = {"fail_openids": ["M2"]}
        self.assertEqual(await group.set_blacklist("G1", "del", ["M2"]),
                         {"fail_openids": ["M2"]})
        await group.blacklist("G1", cursor="B2", limit=100)
        self.assertEqual(http.requests[-1][2]["params"], {"cursor": "B2", "limit": 100})
        state = svc.routes.state_for(svc.routes.route_of("g").robot_key)
        for key in ("group.members", "group.blacklist", "group.set_blacklist"):
            self.assertIn(key, state.rate._buckets)

    async def test_guild_array_responses_and_dm_routing(self):
        svc = RecordingSvc()
        svc.add("c", "APP1")
        bound = view_for(svc, "c")
        http = svc.http_of("c")
        guild = GuildAPI(bound)
        http.response = [{"id": "C1"}]
        self.assertEqual(await guild.channels("G1"), [{"id": "C1"}])
        await guild.dm_send("DM-G", "你好", msg_id="DM-M")
        self.assertEqual(http.requests[-1][1], "/dms/DM-G/messages")
        self.assertNotIn("msg_type", http.requests[-1][2]["json"])
        state = svc.routes.state_for(svc.routes.route_of("c").robot_key)
        self.assertFalse(state.rate.proactive._robot)

    async def test_stream_fragments_share_one_reply(self):
        svc = RecordingSvc()
        svc.add("u", "APP1")
        bound = view_for(svc, "u")
        http = svc.http_of("u")
        http.response = {"id": "STREAM", "remain_msg_len": 999}
        api = C2CAPI(bound)
        first = await api.stream_send("U", "a", msg_id="REQUEST")
        for index in range(1, 7):
            await api.stream_send("U", "b", msg_id="REQUEST",
                                  stream_msg_id=first["id"], index=index,
                                  input_state=10 if index == 6 else 1)
        state = svc.routes.state_for(svc.routes.route_of("u").robot_key)
        key = ("c2c", "U", "REQUEST")
        self.assertEqual(state.windows._records[key].count, 1)   # 预留 1 次，续片不扣
        self.assertTrue(all(req[1] == "/v2/users/U/stream_messages" for req in http.requests))
        seqs = {req[2]["json"]["msg_seq"] for req in http.requests}
        self.assertEqual(len(seqs), 1)   # 首片分配序号，续片未传时沿用
        self.assertFalse(state.rate.c2c_proactive._robot)
        self.assertEqual(state.rate._buckets["c2c.stream"].count, 50)

    async def test_stream_continuation_reuses_allocated_sequence(self):
        svc = RecordingSvc()
        svc.add("u", "APP1")
        http = svc.http_of("u")
        http.response = {"id": "STREAM"}
        api = C2CAPI(view_for(svc, "u"))
        await api.send("U", "先回复一条", msg_id="REQUEST")
        first = await api.stream_send("U", "a", msg_id="REQUEST")
        await api.stream_send("U", "b", msg_id="REQUEST", stream_msg_id=first["id"],
                              index=1, input_state=10)
        reply, head, tail = (req[2]["json"]["msg_seq"] for req in http.requests)
        self.assertEqual(head, reply + 1)
        self.assertEqual(tail, head)

    async def test_passive_window_reserve_degrade_and_isolation(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        svc.add("b", "APP2")
        http = svc.http_of("a")
        http.response = {"id": "ok"}
        group = GroupAPI(view_for(svc, "a"))
        for _ in range(5):
            await group.send("G1", "hi", msg_id="M1")
        # 第 6 次：窗口超限 → 自动降级主动消息（消耗配额，不带 msg_id）
        await group.send("G1", "hi again", msg_id="M1")
        req = http.requests[-1][2]["json"]
        self.assertNotIn("msg_id", req)
        self.assertNotIn("msg_seq", req)
        self.assertEqual([r[2]["json"]["msg_id"] for r in http.requests[:-1]], ["M1"] * 5)
        state_a = svc.routes.state_for(svc.routes.route_of("a").robot_key)
        self.assertEqual(len(state_a.rate.proactive._robot), 1)   # 降级后消耗主动配额
        self.assertEqual(len(svc.logs), 1)
        # 不同身份不共享窗口
        await GroupAPI(view_for(svc, "b")).send("G1", "hi", msg_id="M1")
        self.assertEqual(svc.http_of("b").requests[-1][2]["json"]["msg_id"], "M1")

    async def test_proactive_scene_and_daily_quotas(self):
        limiter = RateLimiter(certified_bot=True)
        self.assertEqual(limiter.c2c_proactive.robot_second, 10)
        self.assertIsNone(limiter.c2c_proactive.robot_minute)
        for i in range(10):
            await limiter.consume_proactive(str(i), scene="c2c")
        self.assertFalse(limiter.proactive._robot)
        await limiter.consume_proactive("0", scene="group")
        self.assertEqual(len(limiter.proactive._robot), 1)
        quota = _ProactiveQuota(certified=False, per_relation_day=2)
        with patch("core.ratelimit.time.time", return_value=86400 * 100 + 123):
            await quota.consume("U")
            await quota.consume("U")
            with self.assertRaises(QQOfficeAPIError):
                await quota.consume("U")
        with patch("core.ratelimit.time.time", return_value=86400 * 101):
            await quota.consume("U")
            self.assertEqual(quota._rel_day["U"], [86400 * 101 // 86400, 1])

    async def test_endpoint_dispatch_and_channel_limits(self):
        cases = [
            ("DELETE", "/v2/groups/G/messages/M", "group", "group.recall"),
            ("GET", "/v2/groups/G/members/M", "group", "group.member_info"),
            ("GET", "/v2/groups/G/member_blacklist", "group", "group.blacklist"),
            ("POST", "/v2/groups/G/member_blacklist", "group", "group.set_blacklist"),
            ("GET", "/v2/panels/P", None, "panels.get"),
            ("PUT", "/v2/panels/P/target", None, "panels.target"),
            ("GET", "/channels/C/messages", "guild", "default"),
        ]
        for method, path, scene, expected in cases:
            self.assertEqual(resolve_endpoint_key(method, path, scene), expected)
        self.assertEqual(ENDPOINT_LIMITS["group.member_info"], (30, 60.0))
        limiter = RateLimiter()
        await limiter.acquire("guild.send", target="C1")
        await limiter.acquire("guild.send", target="C2")
        self.assertEqual(len(limiter._buckets), 2)
        self.assertEqual(limiter._buckets[("guild.send", "C1")].count, 5)

    async def test_not_a_group_member_is_not_retried_as_rate_limit(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        bound = view_for(svc, "a")._bound
        http = svc.http_of("a")

        class Route:
            def __init__(self, method, path):
                self.method, self.path = method, path

        botpy = types.ModuleType("botpy")
        module = types.ModuleType("botpy.http")
        module.Route = Route
        botpy.http = module
        async def boom(route, **kwargs):
            raise RuntimeError("ServerError: code=40034101 message=not a member")
        http.request = boom
        svc.config["retry_max"] = 3
        with patch.dict(sys.modules, {"botpy": botpy, "botpy.http": module}):
            with self.assertRaises(QQOfficeAPIError) as caught:
                await GroupAPI(view_for(svc, "a")).send("G", "hi")
        self.assertEqual(caught.exception.code, 40034101)
        self.assertEqual(len(http.requests), 0)

    async def test_interaction_types_and_button_modal(self):
        bus = EventBus()
        acked = []
        async def ack(view, iid):
            acked.append(iid)
        bus.set_ack_caller(ack)
        for kind in (11, 12, 13, 14, 15, 16, 18, 19, 20):
            event = normalize_event("interaction_create", {"d": {"id": str(kind), "type": kind}})
            event.source = None   # 无来源时不自动应答（也不会崩）
            await bus.emit(event)
        await asyncio.gather(*bus._tasks)
        self.assertEqual(acked, [])   # 无来源不 ACK
        self.assertEqual(btn("删除", "delete", type=1, modal={"content": "确认删除？"})["action"]["modal"],
                         {"content": "确认删除？"})

    async def test_normalized_ids_and_default_intents(self):
        for name in ("group_member_add", "group_member_remove", "group_join_request"):
            self.assertEqual(normalize_event(name, {"group_openid": "G", "member_openid": "M"}).member_openid, "M")
        event = normalize_event("direct_message_delete", {"id": "EVENT", "d": {
            "message": {"id": "MESSAGE", "guild_id": "DM", "channel_id": "C", "author": {"id": "U"}},
            "op_user": {"id": "OP"}}})
        self.assertEqual((event.scene, event.guild_id, event.message_id, event.user_id, event.payload_id),
                         ("dm", "DM", "MESSAGE", "U", "EVENT"))
        self.assertIn("AUDIO_OR_LIVE_CHANNEL_MEMBER_ENTER", EVENT_SPECS)
        self.assertFalse(_PLUGIN_INTENT_BITS & ((1 << 12) | (1 << 25) | (1 << 30)))

    async def test_cached_webhook_raw_payload_and_unmount(self):
        tasks = []
        client = types.SimpleNamespace(_connection=None, intents=0, is_closed=lambda: False)
        def dispatch(name, obj):
            tasks.append(asyncio.create_task(getattr(client, "on_" + name)(obj)))

        class State:
            def __init__(self):
                self._dispatch = dispatch
                self.parsers = {name[6:]: method for name, method in inspect.getmembers(self, callable)
                                if name.startswith("parse_")}
            def parse_channel_create(self, payload):
                self._dispatch("channel_create", types.SimpleNamespace(id=payload["d"]["id"]))

        state = State()
        original = state.parsers["channel_create"]
        botpy = types.ModuleType("botpy")
        connection = types.ModuleType("botpy.connection")
        connection.ConnectionState = State
        botpy.connection = connection
        ad = FakeAdapter("WH", "APP1", mode="webhook")
        ad.client = client
        ad.webhook_helper = types.SimpleNamespace(
            _connection=types.SimpleNamespace(state=state))
        svc = RecordingSvc()
        svc.manager._inst_map["WH"] = {"inst": ad, "client_id": ad.client_self_id}
        svc.routes.refresh_all()   # 协调首次发现
        route = svc.routes.route_of("WH")
        bus = EventBus()
        received = []
        bus.on_any(received.append)
        patcher = AdapterPatcher(svc.routes, bus)
        received_sources = []
        with patch.dict(sys.modules, {"botpy": botpy, "botpy.connection": connection}):
            patcher.refresh()
            size = len(patcher._patches[id(route)].parser_patches)
            patcher.refresh()   # 稳定：无新 wrapper
            self.assertEqual(len(patcher._patches[id(route)].parser_patches), size)
            self.assertIn("group_member_add", state.parsers)
            state.parsers["channel_create"]({"id": "E-C1", "d": {"id": "C1", "guild_id": "G", "name": "x"}})
            state.parsers["group_member_add"]({"id": "E-M", "d": {"group_openid": "QG", "member_openid": "M"}})
            await asyncio.gather(*tasks)
            await asyncio.gather(*bus._tasks)
            channels = [e for e in received if e.type == "CHANNEL_CREATE"]
            self.assertEqual([(ev.guild_id, ev.channel_id, ev.payload_id) for ev in channels],
                             [("G", "C1", "E-C1")])
            self.assertIsNotNone(channels[0].source)
            self.assertEqual(channels[0].source.generation, route.generation)
            self.assertTrue(any(e.type == "GROUP_MEMBER_ADD" for e in received))
            await patcher.stop()
            self.assertIs(state.parsers["channel_create"], original)
            self.assertNotIn("group_member_add", state.parsers)
            self.assertNotIn("parse_group_member_add",
                             [n for n in dir(connection.ConnectionState) if n.startswith("parse_")]
                             ) if hasattr(connection.ConnectionState, "parse_group_member_add") else None

    async def test_empty_success_timeout_and_forbidden_are_distinct(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        bound = view_for(svc, "a")._bound
        http = svc.http_of("a")

        class Route:
            def __init__(self, method, path):
                self.method, self.path = method, path

        botpy = types.ModuleType("botpy")
        module = types.ModuleType("botpy.http")
        module.Route = Route
        botpy.http = module

        class ForbiddenError(RuntimeError):
            pass
        ForbiddenError.__module__ = "botpy.errors"

        async def handle(response):
            if response.status == 403:
                raise ForbiddenError(
                    'ServerError: code=11253 message="permission denied"'
                )
            return response.data

        module._handle_response = handle

        class ParsedHTTP(FakeHttp):
            async def request(self, route, **kwargs):
                if route.path == "/timeout":
                    await asyncio.sleep(0)
                    return None
                if route.path == "/forbidden":
                    # 模拟 SDK：_handle_response 读到 403 + 业务码后抛 RuntimeError 子类
                    await handle(types.SimpleNamespace(status=403, data=None))
                self.requests.append((route.method, route.path, kwargs))
                return {} if route.path == "/empty" else [{"id": "G"}]

        parsed = ParsedHTTP("APP1")
        old_api = svc.manager._inst_map["a"]["inst"].client.api
        svc.manager._inst_map["a"]["inst"].client.api = FakeApi(parsed)
        with patch.dict(sys.modules, {"botpy": botpy, "botpy.http": module}):
            results = await asyncio.gather(
                execute_call(svc, bound, "DELETE", "/empty"),
                execute_call(svc, bound, "GET", "/list"),
                execute_call(svc, bound, "GET", "/timeout"),
                return_exceptions=True)
        self.assertEqual(results[0], {})
        self.assertEqual(results[1], [{"id": "G"}])
        self.assertIsInstance(results[2], QQOfficeGatewayError)
        with patch.dict(sys.modules, {"botpy": botpy, "botpy.http": module}):
            with self.assertRaises(QQOfficeAPIError) as caught:
                await execute_call(svc, bound, "GET", "/forbidden")
        self.assertEqual(caught.exception.code, 11253)
        self.assertIn("白名单", caught.exception.advice)

    async def test_stale_generation_and_identity_rejected_mid_call(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        bound = view_for(svc, "a")._bound
        http = svc.http_of("a")
        http.response = {"id": "1"}
        await execute_call(svc, bound, "GET", "/users/@me")
        # 长期视图（无来源约束）跟随同身份重载
        ad2 = FakeAdapter("a", "APP1")
        svc.manager._inst_map["a"] = {"inst": ad2, "client_id": ad2.client_self_id}
        svc.routes.refresh_all()
        ad2.client.api._http.response = {"id": "1"}
        self.assertEqual(await execute_call(svc, bound, "GET", "/users/@me"), {"id": "1"})
        # 改绑 AppID 后旧视图拒绝
        ad3 = FakeAdapter("a", "APP9")
        svc.manager._inst_map["a"] = {"inst": ad3, "client_id": ad3.client_self_id}
        svc.routes.refresh_all()
        with self.assertRaises(Exception):
            await execute_call(svc, bound, "GET", "/users/@me")

    async def test_refstore_namespace_and_capacity(self):
        rs = RefStore(None, ttl_days=0, max_entries=50000)
        rs.record_inbound("APP1@production|group", "G1", "M1",
                          {"message_scene": {"ext": ["msg_idx=REFIDX_a"]}})
        rs.record_inbound("APP2@production|group", "G1", "M1",
                          {"message_scene": {"ext": ["msg_idx=REFIDX_b"]}})
        self.assertEqual(rs.get_inbound("APP1@production|group", "G1", "M1"), "REFIDX_a")
        self.assertEqual(rs.get_inbound("APP2@production|group", "G1", "M1"), "REFIDX_b")
        self.assertEqual(rs._file_cache_max, 512)   # 全插件上限，不乘以实例数


    async def test_direct_upload_carries_file_name(self):
        svc = RecordingSvc()
        svc.add("a", "APP1")
        http = svc.http_of("a")
        http.response = {"file_info": "FI1", "ttl": 60}
        bound = view_for(svc, "a")._bound
        png = b"\x89PNG\r\n\x1a\n" + b"d" * 64
        resp = await upload_media_bound(svc, bound, "group", "G1", png, 4, False)
        method, path, kwargs = http.requests[-1]
        self.assertEqual((method, path), ("POST", "/v2/groups/G1/files"))
        self.assertEqual(kwargs["json"]["file_name"], "file.bin")
        self.assertNotIn("url", kwargs["json"])
        self.assertEqual(resp["file_info"], "FI1")

    async def test_oversize_upload_falls_back_to_chunked(self):
        import hashlib as _h

        svc = RecordingSvc()
        svc.add("a", "APP1")
        http = svc.http_of("a")
        data = b"\0" * (5 * 1024 * 1024 + 1)
        http.response = {"upload_id": "U1", "block_size": "4194304",
                         "parts": [{"index": 0, "presigned_url": "https://cos/0",
                                    "block_size": "4194304"},
                                   {"index": 1, "presigned_url": "https://cos/1",
                                    "block_size": "1048577"}],
                         "file_info": "FCHUNK", "ttl": 90}
        bound = view_for(svc, "a")._bound
        with patch("core.media.presigned_put", new=AsyncMock(return_value="e")) as put:
            resp = await upload_media_bound(svc, bound, "c2c", "U9", data, 4, False)
        self.assertEqual(resp["file_info"], "FCHUNK")
        self.assertEqual(put.await_count, 2)
        self.assertEqual(len(put.await_args_list[1].args[1]), 1048577)
        prep = http.requests[0]
        self.assertEqual(prep[1], "/v2/users/U9/upload_prepare")
        self.assertEqual(prep[2]["json"]["file_name"], "file.bin")
        self.assertEqual(prep[2]["json"]["md5_10m"], _h.md5(data[:10002432]).hexdigest())
        part = http.requests[1]
        self.assertEqual(part[1], "/v2/users/U9/upload_part_finish")
        self.assertEqual(part[2]["json"]["md5"], _h.md5(data[:4194304]).hexdigest())
        merge = http.requests[-1]
        self.assertEqual(merge[1], "/v2/users/U9/files")
        self.assertEqual(merge[2]["json"],
                         {"upload_id": "U1", "file_type": 4, "file_name": "file.bin",
                          "srv_send_msg": False})
        calls_before = len(http.requests)
        again = await upload_media_bound(svc, bound, "c2c", "U9", data, 4, False)
        self.assertEqual(again, {"file_info": "FCHUNK", "cached": True})
        self.assertEqual(len(http.requests), calls_before)   # 命中缓存不再发请求

    async def test_material_upload_one_shot(self):
        import hashlib as _h
        import tempfile

        svc = RecordingSvc()
        svc.add("a", "APP1")
        http = svc.http_of("a")
        http.response = {"upload_id": "U9", "presigned_url": "https://cos/put",
                         "image_id": "IMG", "url": "qqbot-media://image/v1/tok",
                         "ttl": 7776000}
        bound = view_for(svc, "a")._bound
        png = b"\x89PNG\r\n\x1a\n" + b"m" * 32
        with tempfile.NamedTemporaryFile(suffix=".png") as tf:
            tf.write(png)
            tf.flush()
            with patch("core.media.presigned_put", new=AsyncMock(return_value="etag1")) as put:
                resp = await material_upload_bound(svc, bound, tf.name)
        self.assertEqual(resp["url"], "qqbot-media://image/v1/tok")
        m1, p1, kw1 = http.requests[0]
        self.assertEqual((m1, p1), ("POST", "/v2/media-images/prepare"))
        self.assertEqual(kw1["json"], {
            "file_name": tf.name.rsplit("/", 1)[-1], "file_size": len(png),
            "content_type": "image/png",
            "md5": _h.md5(png).hexdigest(), "sha1": _h.sha1(png).hexdigest()})
        put.assert_awaited_once_with("https://cos/put", png, "image/png")
        m2, p2, kw2 = http.requests[1]
        self.assertEqual((m2, p2), ("POST", "/v2/media-images/complete"))
        self.assertEqual(kw2["json"], {"upload_id": "U9", "md5": "etag1"})
        with self.assertRaises(QQOfficeAPIError):
            await material_upload_bound(svc, bound, "https://x/a.png")

    async def test_manage_material_contract(self):
        from api.manage import ManageAPI

        class _Rec:
            def __init__(self):
                self.calls = []

            async def call(self, method, path, **kw):
                self.calls.append((method, path))
                return {}

            async def material_upload(self, source):
                self.calls.append(("DELEGATE", source))
                return {}

        rec = _Rec()
        m = ManageAPI(rec)
        await m.material_prepare("k.png", 10, "image/png", "m" * 32, "s" * 40)
        await m.material_complete("U1", "m" * 32)
        await m.material_list(cursor="c1")
        await m.material_delete("IMG1")
        await m.material_upload(b"png")
        self.assertEqual([c[:2] for c in rec.calls], [
            ("POST", "/v2/media-images/prepare"),
            ("POST", "/v2/media-images/complete"),
            ("GET", "/v2/media-images"),
            ("DELETE", "/v2/media-images/IMG1/delete"),
            ("DELEGATE", b"png"),
        ])

    async def test_material_bytes_source_sniffs_type(self):
        import hashlib as _h

        svc = RecordingSvc()
        svc.add("a", "APP1")
        http = svc.http_of("a")
        http.response = {"upload_id": "U9", "presigned_url": "https://cos/put",
                         "image_id": "IMG", "url": "qqbot-media://image/v1/tok"}
        bound = view_for(svc, "a")._bound
        png = b"\x89PNG\r\n\x1a\n" + b"n" * 16
        with patch("core.media.presigned_put", new=AsyncMock(return_value="etag1")):
            await material_upload_bound(svc, bound, png)
        # bytes 来源无扩展名：魔数判定 image/png，文件名改规范名 image.png
        body = http.requests[0][2]["json"]
        self.assertEqual(body["content_type"], "image/png")
        self.assertEqual(body["file_name"], "image.png")
        self.assertEqual(body["md5"], _h.md5(png).hexdigest())

    async def test_error_advice_table_integrity(self):
        from core.errors import ERROR_ADVICE

        self.assertEqual(list(ERROR_ADVICE).count(40093002), 1)
        self.assertIn(630001, ERROR_ADVICE)
        for code in (40035001, 40035002, 40035003, 40035006,
                     40035007, 40035008, 40035009, 40035010):
            self.assertIn(code, ERROR_ADVICE)

    async def test_presigned_put_normalizes_transport_errors(self):
        import asyncio as _aio

        import aiohttp as _ah
        from core.media import presigned_put

        class _PutBoom:
            def __init__(self, exc):
                self._exc = exc

            async def __aenter__(self):
                raise self._exc

            async def __aexit__(self, *a):
                return False

        class _Session:
            exc = TimeoutError()

            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            def put(self, *a, **k):
                return _PutBoom(_Session.exc)

        with patch("aiohttp.ClientSession", new=_Session):
            with self.assertRaises(QQOfficeGatewayError) as cm:
                await presigned_put("https://cos/x", b"d")
            self.assertEqual(cm.exception.code, 504)
            _Session.exc = _ah.ClientError("reset")
            with self.assertRaises(QQOfficeGatewayError) as cm:
                await presigned_put("https://cos/x", b"d")
            self.assertEqual(cm.exception.code, 502)

if __name__ == "__main__":
    unittest.main(verbosity=2)
