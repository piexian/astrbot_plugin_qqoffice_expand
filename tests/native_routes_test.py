"""通过宿主服务句柄和回环 QQ API，验证真实入站来源、身份切换与 JSON 边界。"""

import asyncio
import json
import unittest
from datetime import datetime, timezone
from importlib import import_module

from host_fixture import PROVIDER, PROVIDER_ID, SERVICES
from native_plugin_fixture import CONSUMER, CONSUMER_ID, expect_transition, plugin_manager
from qq_host import qq_host

from astrbot.core.star.star_handler import EventType, star_handlers_registry


PNG_2X3 = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAIAAAADCAIAAAA2iEnW"
           "AAAAEElEQVR4nGP4z8AARAwoFABE0AX7pM/egAAAAABJRU5ErkJggg==")


def wire(value):
    return json.loads(json.dumps(value, allow_nan=False))


class NativeRoutesTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_boundaries(self):
        hosts = {mode: await self.enterAsyncContext(qq_host(mode, appid=f"app-{mode}"))
                 for mode in ("ws", "webhook")}
        self.instances = {mode: {"inst": host.inst} for mode, host in hosts.items()}
        pm, _ = await self.enterAsyncContext(plugin_manager(self.instances))
        self.assertEqual(await pm.load(), (True, None))
        metadata = pm.context.get_registered_star(PROVIDER)
        self.provider = metadata.star_cls
        self.errors = import_module(".core.errors", metadata.module.__package__)
        self.consumer = pm.context.get_registered_star(CONSUMER).star_cls
        await expect_transition(self.consumer, "ready")
        self.office, self.group, self.c2c, self.guild, self.manage = [
            await pm.context.service.require(PROVIDER_ID, name, timeout=0) for name in SERVICES
        ]
        self.assertIs(self.office, self.consumer.office)
        self.check_status(await self.office.get_status(), hosts)
        cap = await self.office.capabilities()
        self.assertEqual(set(cap["features"]), {"qq.instance", "qq.events", "qq.rich_message", "qq.group",
                                               "qq.c2c", "qq.guild", "qq.manage"})
        self.assertTrue({"group.info", "c2c.info", "guild.channels", "manage.me"} <= set(cap["methods"]))
        cap["features"].clear()
        self.assertTrue((await self.office.capabilities())["features"])
        self.assertTrue(all(not host.received for host in hosts.values()))
        await self.check_subscriptions(hosts)

        for mode, host in hosts.items():
            with self.subTest(mode=mode):
                binding = wire(await self.office.bind_instance(mode))
                self.assertEqual(binding, {"kind": "instance", "platform_id": mode,
                                           "appid": host.inst.appid, "environment": "production"})
                await self.check_calls(host, binding)
                await self.check_json_options(host, binding)
                await self.check_input_task(host, binding)
                await self.check_source_routing(host, mode, binding)

    def check_status(self, status, hosts):
        self.assertEqual(status, wire(status))
        self.assertEqual(set(status["instances"]), set(hosts))
        for mode, host in hosts.items():
            instance = status["instances"][mode]
            self.assertEqual(instance["appid"], host.inst.appid)
            self.assertIs(instance["transport_ready"], True)
            self.assertLessEqual(set(instance), {"platform_id", "adapter", "mode", "appid", "environment",
                                                 "generation", "transport_ready", "closing"})
        for key in ("token", "secret", "config"):
            self.assertNotIn(key, json.dumps(status))

    async def check_subscriptions(self, hosts):
        self.assertTrue(await self.office.unsubscribe(self.consumer.subscription))
        binding = await self.office.bind_instance("ws")
        subscriptions = await asyncio.gather(*(
            self.office.subscribe(CONSUMER_ID, "events", "INTERACTION_CREATE", wire(binding)) for _ in range(2)
        ))
        self.assertEqual(subscriptions[0], subscriptions[1])
        bus = self.provider.event_bus
        await hosts["webhook"].emit(12, "other-platform", {"feature_id": "menu"}, bus)
        await hosts["ws"].deliver("GROUP_ADD_ROBOT", {"group_openid": "G", "op_member_openid": "U"}, "join", bus)
        self.assertEqual(self.consumer.events, [])
        await hosts["ws"].emit(12, "scoped", {"feature_id": "menu"}, bus)
        self.assertEqual([e["interaction_id"] for e in self.consumer.events], ["scoped"])
        self.assertTrue(await self.office.unsubscribe(subscriptions[0]))
        self.consumer.subscription = await self.office.subscribe(CONSUMER_ID, "events")

    async def check_calls(self, host, binding):
        appid = host.inst.appid
        expected = {"id": appid}
        self.assertEqual(await self.group.info(binding, "G"), expected)
        self.assertEqual(await self.office.invoke(binding, "c2c.info", ["U"], {"extra": {"lang": "zh"}}), expected)
        self.assertEqual(await self.guild.channels(binding, "guild"), [expected])
        self.assertEqual(await self.manage.me(binding), expected)
        self.assertEqual(await self.office.call(binding, "GET", "/array"), [expected])
        self.assertEqual([(path, ident) for _, path, _, ident in host.received[-5:]], [
            (path, appid) for path in ("/v2/groups/G/info", "/v2/users/U/info", "/guilds/guild/channels",
                                       "/users/@me", "/array")])
        self.assertEqual(await self.office.md("# 标题"), {"markdown": {"content": "# 标题"}})
        self.assertEqual(await self.office.reference("REF"), {"message_reference": {"message_id": "REF"}})
        keyboard = {"id": "template"}
        await self.office.send_rich(binding, scene="c2c", target_openid="U", content="内容", extra={"keyboard": keyboard})
        await self.guild.send(binding, "C", extra={"keyboard": keyboard})
        await self.office.call(binding, "POST", "/channels/C/messages", {"json": {"keyboard": keyboard}})
        self.assertEqual([body["keyboard"] for _, _, body, _ in host.received[-3:]], [keyboard] * 3)
        with self.assertRaises(TypeError):
            await self.office.send_rich(binding, keyboard=keyboard)
        with self.assertRaises(TypeError):
            await self.guild.send(binding, "C", keyboard=keyboard)

        attempts = len(host.http.urls), len(host.received)
        with self.assertRaisesRegex(self.errors.QQOfficeNotSupported, "group.*c2c"):
            await self.office.upload_media(binding, scene="dm", openid="U", source=PNG_2X3)
        self.assertEqual((len(host.http.urls), len(host.received)), attempts)

    async def check_json_options(self, host, binding):
        field_values = {"_ctx": {"id": 4}, "_phase": False, "nested": [{"_ctx": None, "_phase": ["keep", 0]}]}
        await self.office.call(binding, "POST", "/json-payload", {"json": field_values})
        self.assertEqual(host.requests()[-1], ("POST", "/json-payload", field_values))
        await self.office.invoke(binding, "guild.send", ["C"], {"extra": {"custom": field_values}})
        self.assertEqual(host.requests()[-1], ("POST", "/channels/C/messages", {"custom": field_values}))

        template = await self.office.md(template_id="template", params={"_ctx": "a", "_phase": ["b", "c"]})
        expected = {"custom_template_id": "template", "params": [
            {"key": "_ctx", "values": ["a"]}, {"key": "_phase", "values": ["b", "c"]},
        ]}
        self.assertEqual(template, {"markdown": expected})
        await self.office.send_rich(binding, scene="group", target_openid="template-target", markdown=template)
        self.assertEqual(host.requests()[-1][2]["markdown"], expected)

        before = len(host.received)
        for key in ("_ctx", "_phase"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, key):
                    await self.office.call(binding, "POST", "/blocked", {key: None})
                with self.assertRaisesRegex(ValueError, key):
                    await self.office.invoke(binding, "manage.interaction_ack", ["blocked"], {key: None})
                with self.assertRaises((TypeError, ValueError)):
                    await self.manage.interaction_ack(binding, "blocked", **{key: None})
        for bad in (b"bytes", object(), (1,), {1: "integer key"}, float("nan"), float("inf")):
            with self.subTest(value=type(bad)), self.assertRaises((TypeError, ValueError)):
                await self.office.call(binding, "POST", "/blocked", {"json": {"value": [bad]}})
        with self.assertRaises(TypeError):
            await self.office.invoke(binding, "manage.me", {"not": "args"})
        url = "https://example.invalid/fixture.png"
        self.assertEqual(await self.office.md_image(url, source=PNG_2X3), f"![#2px #3px]({url})")
        self.assertEqual(len(host.received), before)

    async def check_input_task(self, host, binding):
        appid = host.inst.appid
        host.request_received.clear()
        task = await self.c2c.input_notify(binding, "T", seconds=12, keepalive=True, owner_plugin_id=CONSUMER_ID)
        self.assertIsInstance(task, str)
        try:
            await asyncio.wait_for(host.request_received.wait(), 3)
            method, path, body, ident = host.received[-1]
            self.assertEqual((method, path, ident), ("POST", "/v2/users/T/messages", appid))
            self.assertEqual((body["msg_type"], body["input_notify"]), (6, {"input_type": 1, "input_second": 12}))
            status = wire(await self.office.input_status(task))
            self.assertEqual((status["task_id"], status["state"]), (task, "running"))
        finally:
            self.assertTrue(await self.office.cancel_input(task))
        self.assertEqual((await self.office.input_status(task))["state"], "cancelled")
        self.assertFalse(await self.office.cancel_input(task))

    async def check_source_routing(self, host, mode, binding):
        bus = self.provider.event_bus
        group, msg = "G", f"message-{mode}"
        await host.deliver("GROUP_AT_MESSAGE_CREATE", {
            "id": msg, "group_openid": group, "content": "消息", "author": {"member_openid": "U"},
            "timestamp": datetime.now(timezone.utc).isoformat(), "message_scene": {"ext": ["msg_idx=REF_NATIVE"]},
        }, f"delivery-{mode}", bus)
        native = host.native_events.get_nowait()
        native_source = wire(native.get_extra("qqoffice_source"))
        self.assertEqual((native_source["kind"], native_source["platform_id"]), ("event", mode))
        self.assertEqual(await self.office.ref_from_event(native_source), "REF_NATIVE")
        await self.office.send_rich(native_source, content="回复原群")
        method, path, body, ident = host.received[-1]
        self.assertEqual((method, path, body["msg_id"], ident), ("POST", "/v2/groups/G/messages", msg, host.inst.appid))

        friend_msg = f"private-{mode}"
        private_payload = {"id": friend_msg, "content": "私聊", "author": {"user_openid": "friend"}}
        await host.deliver("C2C_MESSAGE_CREATE", private_payload, f"delivery-{friend_msg}", bus)
        friend = host.native_events.get_nowait()
        private_source = wire(friend.get_extra("qqoffice_source"))
        await self.office.send_rich(private_source, content="回复原用户")
        method, path, body, ident = host.received[-1]
        self.assertEqual((method, path, body["msg_id"], ident), ("POST", "/v2/users/friend/messages", friend_msg, host.inst.appid))

        count = len(self.consumer.events)
        iid = f"menu-{mode}"
        await host.emit(12, iid, {"feature_id": "menu", "extension_data": [0, False]}, bus)
        self.assertEqual(len(self.consumer.events), count + 1)
        event = self.consumer.events[-1]
        self.assertEqual(event, wire(event))
        self.assertEqual((event["type"], event["interaction_id"], event["payload_id"]),
                         ("INTERACTION_CREATE", iid, f"gateway-{iid}"))
        self.assertEqual(event["raw"]["data"]["resolved"]["extension_data"], [0, False])
        extension_source = wire(event["source"])
        self.assertEqual((extension_source["platform_id"], extension_source["generation"]),
                         (mode, native_source["generation"]))
        self.assertNotEqual(native_source, extension_source)
        self.assertEqual(await self.manage.me(extension_source), {"id": host.inst.appid})

        replacement = await self.enterAsyncContext(qq_host(mode, appid=host.inst.appid))
        self.instances[mode] = {"inst": replacement.inst}
        await self.platform_loaded()
        before = len(host.received)
        for stale in (native_source, private_source, extension_source):
            with self.assertRaises(self.errors.StaleSourceEvent):
                await self.office.call(stale, "GET", "/users/@me")
        await host.deliver("C2C_MESSAGE_CREATE", {**private_payload, "id": "late"}, "late-delivery", bus)
        self.assertIsNone(host.native_events.get_nowait().get_extra("qqoffice_source"))
        self.assertEqual(replacement.received, [])
        self.assertEqual(len(host.received), before)
        self.assertEqual(await self.group.info(binding, "G"), {"id": host.inst.appid})
        self.assertEqual(replacement.requests(), [("GET", "/v2/groups/G/info", None)])
        await replacement.emit(12, "new-generation", {"feature_id": "next"}, bus)
        self.assertNotEqual(self.consumer.events[-1]["source"]["generation"], extension_source["generation"])

        other = await self.enterAsyncContext(qq_host(mode, appid="different-app"))
        self.instances[mode] = {"inst": other.inst}
        with self.assertRaises(self.errors.InstanceIdentityChanged):
            await self.manage.me(binding)
        self.assertEqual(other.received, [])
        self.assertEqual(await self.manage.me(await self.office.bind_instance(mode)), {"id": "different-app"})
        self.assertEqual(other.received, [("GET", "/users/@me", None, "different-app")])
        changes = tuple(self.provider.routes._changes)
        self.assertTrue(changes)
        status = await self.office.get_status()
        status["instances"][mode]["appid"] = "modified-by-consumer"
        self.assertEqual((await self.office.get_status())["instances"][mode]["appid"], "different-app")
        await self.office.capabilities()
        self.assertEqual(tuple(self.provider.routes._changes), changes)
        self.assertEqual(len(other.received), 1)

    async def platform_loaded(self):
        handlers = star_handlers_registry.get_handlers_by_event_type(EventType.OnPlatformLoadedEvent)
        self.assertTrue(handlers)
        for handler in handlers:
            await handler.handler()


if __name__ == "__main__":
    unittest.main(verbosity=2)
