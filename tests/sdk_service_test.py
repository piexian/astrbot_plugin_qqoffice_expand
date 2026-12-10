"""用真实插件管理器验证强依赖、服务发布与撤销，以及消费方的自动重绑。"""

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from host_fixture import PROVIDER, PROVIDER_ID, SERVICES
from native_plugin_fixture import CONSUMER, CONSUMER_ID, expect_transition, plugin_manager, set_dependency
from qq_host import qq_host

from astrbot.api.star import ServiceUnavailableError
from astrbot.core.star.plugin_service import PluginServiceRegistry
from astrbot.core.star.star_manager import PluginDependencyError


class NativeLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_load_reload_disable_enable(self):
        host = await self.enterAsyncContext(qq_host("ws"))
        pm, version = await self.enterAsyncContext(plugin_manager(host.manager._inst_map))
        context = pm.context
        registry = context.service
        self.assertIsInstance(registry, PluginServiceRegistry)
        consumer_dir = Path(pm.plugin_store_path) / CONSUMER

        async def expect_missing_consumer(reason):
            loaded, error = await pm.load(specified_dir_name=CONSUMER)
            self.assertFalse(loaded)
            self.assertIn(reason, error)
            self.assertIn(CONSUMER, pm.failed_plugin_dict)
            self.assertIsNone(context.get_registered_star(CONSUMER))
            self.assertFalse(registry.probe(CONSUMER_ID, "events"))

        await expect_missing_consumer("is not loaded")
        with self.assertRaises(ServiceUnavailableError):
            await registry.require(PROVIDER_ID, "qq-office", timeout=0)
        waiting = asyncio.create_task(registry.require(PROVIDER_ID, "qq-office", timeout=5))
        await asyncio.sleep(0)
        self.assertFalse(waiting.done())
        self.assertEqual(await pm.load(specified_dir_name=PROVIDER), (True, None))
        first = await waiting
        metadata = context.get_registered_star(PROVIDER)
        self.assertEqual(metadata.plugin_id, PROVIDER_ID)
        self.assertEqual(set(metadata.services), set(SERVICES))
        for retired in ("get_service", "ready", "wait_ready"):
            self.assertFalse(hasattr(metadata.star_cls, retired), retired)
        handles = [await registry.require(PROVIDER_ID, name, timeout=0) for name in SERVICES]
        self.assertIs(handles[0], first)
        for private in ("config", "routes", "states", "event_bus", "registry", "client", "http", "token", "btn", "kb"):
            self.assertFalse(hasattr(first, private), private)
        binding = await first.bind_instance("ws")
        cached_calls = [(first.bind_instance, ("ws",)), (handles[1].info, (binding, "G")),
                        (handles[2].info, (binding, "U")), (handles[3].channels, (binding, "G")),
                        (handles[4].me, (binding,))]

        set_dependency(consumer_dir, f"!={version}")
        await expect_missing_consumer(f"but {version!r} is loaded")
        set_dependency(consumer_dir, f"=={version}")
        self.assertEqual(await pm.load(specified_dir_name=CONSUMER), (True, None))
        consumer = context.get_registered_star(CONSUMER).star_cls
        await expect_transition(consumer, "ready")
        self.assertIs(consumer.office, first)
        self.assertEqual(await first.subscribe(CONSUMER_ID, "events"), consumer.subscription)
        with self.assertRaisesRegex(PluginDependencyError, CONSUMER_ID):
            await pm.turn_off_plugin(PROVIDER)

        async def emit(iid):
            provider = context.get_registered_star(PROVIDER).star_cls
            await host.emit(12, iid, {"feature_id": "menu"}, provider.event_bus)

        await emit("before")
        self.assertEqual([e["interaction_id"] for e in consumer.events], ["before"])
        old_source = json.loads(json.dumps(consumer.events[0]["source"], allow_nan=False))
        entered, release = asyncio.Event(), asyncio.Event()
        terminate = metadata.star_cls.terminate

        async def hold_termination():
            entered.set()
            await release.wait()
            await terminate()

        with patch.object(metadata.star_cls, "terminate", hold_termination):
            reloading = asyncio.create_task(pm.reload(PROVIDER))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                for name in SERVICES:
                    self.assertFalse(registry.probe(PROVIDER_ID, name))
                with self.assertRaisesRegex(ServiceUnavailableError, "unloaded"):
                    await first.bind_instance("ws")
            finally:
                release.set()
                result = await reloading
        self.assertEqual(result, (True, None))
        await expect_transition(consumer, "lost")
        await expect_transition(consumer, "ready")
        second = await registry.require(PROVIDER_ID, "qq-office", timeout=0)
        self.assertIs(consumer.office, second)
        self.assertIsNot(second, first)
        before = len(host.received)
        for method, args in cached_calls:
            with self.subTest(method=method), self.assertRaisesRegex(ServiceUnavailableError, "unloaded"):
                await method(*args)
        self.assertEqual(len(host.received), before)
        routing_errors = context.get_registered_star(PROVIDER).module.QQOfficeRoutingError
        with self.assertRaises(routing_errors):
            await second.call(old_source, "GET", "/users/@me")
        self.assertEqual(len(host.received), before)
        await emit("after-provider-reload")
        self.assertEqual([e["interaction_id"] for e in consumer.events], ["before", "after-provider-reload"])

        old_subscription = consumer.subscription
        old_callback = (await registry.require(CONSUMER_ID, "events", timeout=0)).on_event
        self.assertEqual(await pm.reload(CONSUMER), (True, None))
        with self.assertRaisesRegex(ServiceUnavailableError, "unloaded"):
            await old_callback({})
        self.assertFalse(await second.unsubscribe(old_subscription))
        await expect_transition(consumer, "lost")
        current = context.get_registered_star(CONSUMER).star_cls
        self.assertIsNot(current, consumer)
        await expect_transition(current, "ready")
        await emit("after-consumer-reload")
        self.assertEqual([e["interaction_id"] for e in current.events], ["after-consumer-reload"])
        self.assertEqual(len(consumer.events), 2)
        self.assertTrue(await second.unsubscribe(current.subscription))
        self.assertFalse(await second.unsubscribe(current.subscription))
        await emit("unsubscribed")
        self.assertEqual(len(current.events), 1)

        await pm.turn_off_plugin(CONSUMER)
        await expect_transition(current, "lost")
        self.assertFalse(registry.probe(CONSUMER_ID, "events"))
        await pm.turn_off_plugin(PROVIDER)
        for service_id in SERVICES:
            self.assertFalse(registry.probe(PROVIDER_ID, service_id))
            with self.assertRaises(ServiceUnavailableError):
                await registry.require(PROVIDER_ID, service_id, timeout=0.01)
        with self.assertRaises(ServiceUnavailableError):
            await second.bind_instance("ws")
        await pm.turn_on_plugin(PROVIDER)
        await pm.turn_on_plugin(CONSUMER)
        active = context.get_registered_star(CONSUMER).star_cls
        await expect_transition(active, "ready")
        self.assertIsNot(active.office, second)
        await emit("enabled")
        self.assertEqual([e["interaction_id"] for e in active.events], ["enabled"])
        self.assertEqual(len(current.events), 1)

        # 在临时副本的 initialize 中登记真实回调后抛错，宿主不得发布该句柄。
        main = consumer_dir / "main.py"
        source = main.read_text(encoding="utf-8")
        marker = "        self.context.service.attach(self)"
        self.assertEqual(source.count(marker), 1)
        main.write_text(source.replace(marker, marker + '\n        raise RuntimeError("fixture initialization failed")'),
                        encoding="utf-8")
        success, error = await pm.reload(CONSUMER)
        self.assertFalse(success)
        self.assertIn("fixture initialization failed", error)
        await expect_transition(active, "lost")
        self.assertFalse(registry.probe(CONSUMER_ID, "events"))
        self.assertTrue(registry.probe(PROVIDER_ID, "qq-office"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
