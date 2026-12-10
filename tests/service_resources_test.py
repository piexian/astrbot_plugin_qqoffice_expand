"""用真实插件生命周期和回环 HTTP 检查订阅与输入状态任务的归属。"""

import asyncio
import unittest
from importlib import import_module
from unittest.mock import patch

from host_fixture import PROVIDER, PROVIDER_ID
from native_plugin_fixture import CONSUMER, CONSUMER_ID, expect_transition, plugin_manager
from qq_host import qq_host

from astrbot.api.star import ServiceUnavailableError


class ServiceResourcesTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_and_callback_lifecycle(self):
        host = await self.enterAsyncContext(qq_host("ws"))
        other = await self.enterAsyncContext(qq_host("ws", appid="replacement"))
        instances = host.manager._inst_map
        pm, _ = await self.enterAsyncContext(plugin_manager(instances))
        self.assertEqual(await pm.load(specified_dir_name=PROVIDER), (True, None))
        context = pm.context
        office = await context.service.require(PROVIDER_ID, "qq-office", timeout=0)
        c2c = await context.service.require(PROVIDER_ID, "qq-c2c", timeout=0)
        binding = await office.bind_instance("ws")
        metadata = context.get_registered_star(PROVIDER)
        provider = metadata.star_cls
        resources = provider._resources

        async def reject(owner):
            with self.assertRaisesRegex(ValueError, "owner_plugin_id"):
                await c2c.input_notify(binding, "rejected", keepalive=True, owner_plugin_id=owner)

        async def start(owner, target):
            host.request_received.clear()
            task_id = await c2c.input_notify(binding, target, keepalive=True, owner_plugin_id=owner)
            await asyncio.wait_for(host.request_received.wait(), 3)
            self.assertEqual(host.received[-1][1], f"/v2/users/{target}/messages")
            return task_id

        for owner in (None, "local/consumer-typo", CONSUMER_ID):
            await reject(owner)
        self.assertFalse(host.received)
        self.assertFalse(resources._inputs)
        with self.assertRaises(ServiceUnavailableError):
            await office.subscribe(CONSUMER_ID, "events")
        with self.assertRaisesRegex(ValueError, "on_event"):
            await office.subscribe(PROVIDER_ID, "qq-c2c")
        self.assertEqual(await c2c.input_notify(binding, "once", owner_plugin_id="local/typo"),
                         {"id": host.inst.appid})

        self.assertEqual(await pm.load(specified_dir_name=CONSUMER), (True, None))
        consumer_meta = context.get_registered_star(CONSUMER)
        consumer = consumer_meta.star_cls
        await expect_transition(consumer, "ready")
        self.assertEqual(await office.subscribe(CONSUMER_ID, "events"), consumer.subscription)
        manual = await start(CONSUMER_ID, "manual")
        owned = await start(CONSUMER_ID, "owner")
        provider_task = await start(PROVIDER_ID, "provider")

        async def terminate(_):
            self.assertTrue(consumer_meta.activated)
            self.assertFalse(consumer_meta.initialized)
            await reject(CONSUMER_ID)
            self.assertTrue(await office.cancel_input(manual))
            await host.emit(12, "during-unload", {"feature_id": "menu"}, provider.event_bus)
            self.assertFalse(consumer.events)
            self.assertFalse(await office.unsubscribe(consumer.subscription))

        with patch.object(type(consumer), "terminate", terminate):
            await pm.turn_off_plugin(CONSUMER)
        self.assertFalse(consumer_meta.activated)
        await reject(CONSUMER_ID)
        for task_id in (manual, owned):
            self.assertEqual((await office.input_status(task_id))["state"], "cancelled")
        self.assertEqual((await office.input_status(provider_task))["state"], "running")

        module = import_module(".core.service_resources", metadata.module.__package__)
        errors = import_module(".core.errors", metadata.module.__package__)
        with patch.object(module, "_INPUT_KEEPALIVE_INTERVAL", 0.02):
            switched = await start(PROVIDER_ID, "switch")
            runner = resources._inputs[switched].task
            instances["ws"] = {"inst": other.inst}
            with self.assertRaises(errors.InstanceIdentityChanged):
                await asyncio.wait_for(runner, 3)
        self.assertEqual((await office.input_status(switched))["state"], "failed")
        self.assertFalse(other.received)
        await pm.turn_off_plugin(PROVIDER)
        self.assertEqual((await resources.input_status(provider_task))["state"], "cancelled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
