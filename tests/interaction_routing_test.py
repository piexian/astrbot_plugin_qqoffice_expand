"""用真实 AstrBot、botpy 和回环 HTTP 验证 WS、Webhook 互动分流。"""

import unittest
from unittest.mock import AsyncMock

from botpy import BotWebSocket, ConnectionSession

from host_fixture import initialize_main, make_context
from main_assembly_test import C, M as plugin
from qq_host import qq_host

from astrbot.api.message_components import ButtonInteraction


class InteractionRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, host, auto_ack=True):
        svc = plugin.Main(make_context(host.manager), {"interaction_auto_ack": auto_ack, "ref_ttl_days": 0})
        owner = await initialize_main(svc)
        self.addCleanup(svc.context.service._remove, owner)
        self.addAsyncCleanup(svc.terminate)
        return svc

    async def test_native_and_extension_deliveries(self):
        for mode in ("ws", "webhook"):
            for auto in (True, False):
                with self.subTest(mode=mode, auto_ack=auto):
                    host = await self.enterAsyncContext(qq_host(mode))
                    client, parsers = host.client, host.connection.parser
                    original, handler = parsers["interaction_create"], client.on_interaction_create
                    svc = await self.start(host, auto)
                    events = []
                    svc._instance(mode).on("INTERACTION_CREATE", events.append)
                    self.assertEqual(client.on_interaction_create, handler)
                    self.assertNotIn("on_interaction_create", vars(client))

                    await host.emit(11, "button", {"button_id": "checkin", "message_id": "panel"}, svc.event_bus)
                    native = host.native_events.get_nowait()
                    click = native.get_button_interaction()
                    self.assertIsInstance(click, ButtonInteraction)
                    self.assertEqual((click.action_id, click.interaction_id), ("checkin", "button"))
                    self.assertEqual(native.message_obj.message_id, "button")
                    with self.assertRaises(plugin.QQOfficeNotSupported):
                        await svc._view_for(native.get_extra("qqoffice_source")).send_rich(content="不能把互动 ID 当作 msg_id")
                    self.assertEqual(events, [])
                    expected = [("PUT", "/interactions/button", {"code": 0})]
                    self.assertEqual(host.requests(), expected)
                    self.assertEqual(svc.event_bus.auto_ack_total, 0)

                    menu = {"feature_id": "menu-help", "extension_data": ["keep", 12]}
                    await host.emit(12, "menu", menu, svc.event_bus)
                    self.assertEqual(len(events), 1)
                    ev = events[0]
                    self.assertEqual((ev.source.platform_id, ev.payload_id, ev.interaction_id),
                                     (mode, "gateway-menu", "menu"))
                    self.assertEqual(ev.raw["data"]["resolved"], menu)
                    self.assertEqual(svc.event_bus.auto_ack_total, int(auto))
                    if not auto:
                        self.assertEqual(host.requests(), expected)
                        await svc._view_for(ev._binding).manage.interaction_ack("menu", code=1)
                    expected.append(("PUT", "/interactions/menu", {"code": 0 if auto else 1}))
                    with self.assertRaises(C.qo_errors.QQOfficeDuplicateAck):
                        await svc._view_for(ev._binding).manage.interaction_ack("menu")

                    for kind, fields in ((13, {"feedback_opt": "LIKE"}), (18, {"authorize_data": {"scope": "c2c_push"}})):
                        await host.emit(kind, str(kind), fields, svc.event_bus)
                        self.assertEqual(events[-1].raw["data"]["resolved"], fields)
                    self.assertEqual([ev.raw["type"] for ev in events], [12, 13, 18])
                    self.assertTrue(host.native_events.empty())
                    self.assertEqual(host.requests(), expected)
                    await svc.terminate()
                    self.assertIs(parsers["interaction_create"], original)
                    self.assertEqual(client.on_interaction_create, handler)
                    self.assertFalse(hasattr(client, "on_qqoffice_interaction_create"))

    async def test_first_menu_on_a_late_connection(self):
        for mode in ("ws", "webhook"):
            with self.subTest(mode=mode):
                host = await self.enterAsyncContext(qq_host(mode))
                owner = host.client if mode == "ws" else host.inst.webhook_helper
                state_cls = type(host.connection.state)
                original_init = state_cls.__init__
                owner._connection = None
                svc = await self.start(host)
                events = []
                svc.event_bus.on_any(events.append)
                owner._connection = ConnectionSession(1, None, host.client.ws_dispatch, api=host.client.api)
                if mode == "ws":
                    host.gateway = BotWebSocket({}, owner._connection)
                await host.emit(12, "first", {"feature_id": "after-login"}, svc.event_bus)
                self.assertEqual([e.raw["data"]["resolved"] for e in events], [{"feature_id": "after-login"}])
                self.assertEqual(host.requests(), [("PUT", "/interactions/first", {"code": 0})])
                await svc.terminate()
                state = owner._connection.state
                self.assertEqual(state.parsers["interaction_create"], state.parse_interaction_create)
                self.assertIs(state_cls.__init__, original_init)

    async def test_third_party_hooks_survive_reload(self):
        host = await self.enterAsyncContext(qq_host("ws"))
        client, parsers = host.client, host.connection.parser
        native = client.on_interaction_create
        third_party_handler = AsyncMock(wraps=native)
        client.on_interaction_create = third_party_handler
        first = await self.start(host)
        previous = parsers["interaction_create"]

        def third_party_parser(packet):
            return previous(packet)

        parsers["interaction_create"] = third_party_parser
        first.refresh()
        self.assertIs(parsers["interaction_create"], third_party_parser)
        await first.terminate()
        self.assertIs(parsers["interaction_create"], third_party_parser)
        await host.emit(12, "unloaded", {"feature_id": "help"}, first.event_bus)
        self.assertEqual(host.requests(), [])
        third_party_handler.assert_awaited_once()
        third_party_handler.reset_mock()
        second = await self.start(host)
        events = []
        second.event_bus.on_any(events.append)
        await host.emit(11, "button", {"button_id": "checkin"}, second.event_bus)
        await host.emit(12, "menu", {"feature_id": "help"}, second.event_bus)
        third_party_handler.assert_awaited_once()
        self.assertEqual([e.interaction_id for e in events], ["menu"])
        self.assertEqual(host.requests(), [("PUT", "/interactions/button", {"code": 0}),
                                          ("PUT", "/interactions/menu", {"code": 0})])
        await second.terminate()
        self.assertIs(client.on_interaction_create, third_party_handler)
        self.assertIs(parsers["interaction_create"], third_party_parser)

    async def test_host_without_native_buttons_has_no_button_fallback(self):
        host = await self.enterAsyncContext(qq_host("ws", native_buttons=False))
        svc = await self.start(host)
        events = []
        svc.event_bus.on_any(events.append)
        await host.emit(11, "button", {"button_id": "checkin"}, svc.event_bus)
        self.assertFalse(hasattr(host.client, "on_interaction_create"))
        self.assertEqual((events, host.requests()), ([], []))
        await host.emit(12, "menu", {"feature_id": "help"}, svc.event_bus)
        self.assertEqual([e.interaction_id for e in events], ["menu"])
        self.assertEqual(host.requests(), [("PUT", "/interactions/menu", {"code": 0})])


if __name__ == "__main__":
    unittest.main(verbosity=2)
