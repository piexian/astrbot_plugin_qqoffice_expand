"""原消息来源、群内与私回共享额度的离线回归。"""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from botpy.connection import ConnectionSession

from main_assembly_test import C, NS, R, adapter, native_view, service


def message(group="G", sender="U", msg_id="M", timestamp=None):
    raw = {"id": msg_id, "timestamp": timestamp or datetime.now(timezone.utc).isoformat()}
    if group:
        raw.update(group_openid=group, author={"member_openid": sender, "member_role": "owner"})
    else:
        raw["author"] = {"user_openid": sender}
    return raw


def native_event(inst, raw, received_at=None):
    sender = raw["author"]
    return NS(get_platform_id=lambda: inst.config["id"], bot=inst.client, platform=inst.meta(),
              message_obj=NS(group_id=raw.get("group_openid"), message_id=raw["id"],
                             raw_message=NS(raw_data=raw), timestamp=received_at,
                             sender=NS(user_id=sender.get("member_openid") or sender.get("user_openid"))))


class ReplySourcesTests(unittest.IsolatedAsyncioTestCase):
    async def test_original_time_survives_delayed_binding_duplicates_and_cleanup(self):
        for group in ("G", None):
            with self.subTest(group=group):
                original = datetime.fromisoformat("2026-01-01T08:00:00+08:00")
                elapsed = 59 * 60
                clock = NS(monotonic=lambda: elapsed, time=lambda: original.timestamp() + elapsed)
                with patch.object(R, "time", clock):
                    async with service(auto_degrade_proactive=False) as (svc, _, inst):
                        raw = message(group, timestamp=original.isoformat())
                        event = native_event(inst, raw, received_at=clock.time())
                        direct = svc._instance("A")
                        parser = inst.client._connection.state.parsers[
                            "group_at_message_create" if group else "c2c_message_create"
                        ]
                        parser({"id": "delivery", "d": raw})
                        await direct.c2c.send("U", "59 分钟", msg_id="M", msg_seq=30)
                        bound = native_view(svc, inst, event)
                        await bound.send_rich(content="同一条来源消息")
                        self.assertEqual([c[2]["json"]["msg_seq"] for c in inst.client.http.calls], [30, 31])

                        elapsed = 61 * 60
                        parser({"id": "redelivery", "d": raw})
                        svc._prune_idle_states()
                        with self.assertRaisesRegex(C.QQOfficeAPIError, "过期"):
                            await direct.c2c.send("U", "61 分钟", msg_id="M")
                        elapsed += 61 * 60
                        parser({"id": "late-redelivery", "d": raw})
                        svc._prune_idle_states()
                        with self.assertRaisesRegex(C.QQOfficeAPIError, "过期"):
                            await direct.c2c.send("U", "迟到的重投不能重新开窗", msg_id="M")
                        elapsed += 3601
                        windows = svc.routes.state_for(direct.robot_key).windows
                        svc._prune_idle_states()
                        self.assertEqual(windows.stats()["tracked_msg_ids"], 0)
                        self.assertIsNone(windows.source_for("c2c", "U", "M", None, group_private=True))
                        with self.assertRaisesRegex(C.QQOfficeAPIError, "过期"):
                            await bound.c2c.send("U", "清理前绑定的视图", msg_id="M")
                        with self.assertRaisesRegex(C.QQOfficeAPIError, "过期"):
                            await native_view(svc, inst, event).send_rich(content="清理后重新绑定")
                        with self.assertRaisesRegex(C.QQOfficeAPIError, "过期"):
                            await direct.c2c.send("U", "重新观察后仍过期", msg_id="M")
                        self.assertEqual(len(inst.client.http.calls), 2)

    async def test_limits_are_per_source_and_appid(self):
        groups = [{"appid": "bot-A", "group_openid": "G"}]
        async with service(developer_admin_groups=groups, certified_bot=True,
                           auto_degrade_proactive=False) as (svc, pm, inst):
            other = adapter("B", "bot-B")
            pm._inst_map["B"] = {"inst": other}
            svc.refresh()
            for bot, group, limit in ((inst, "G", 50), (inst, "H", 5), (other, "G", 5)):
                with self.subTest(appid=bot.appid, group=group):
                    bound = native_view(svc, bot, native_event(bot, message(group)))
                    calls = bot.client.http.calls
                    start = len(calls)
                    for i in range(limit):
                        if i % 2:
                            await bound.c2c.send("U", "私回", msg_id="M")
                        else:
                            await bound.send_rich(content="群内回复", msg_seq=100 if i == 0 else None)
                    with self.assertRaisesRegex(C.QQOfficeAPIError, f"{limit} 次"):
                        await bound.c2c.send("U", "超限", msg_id="M")
                    self.assertEqual([c[2]["json"]["msg_seq"] for c in calls[start:]],
                                     list(range(100, 100 + limit)))
                    self.assertTrue(all(c[2]["json"].get("msg_id") == "M" for c in calls[start:]))

            private = native_view(svc, inst, native_event(inst, message(group=None)))
            direct = svc._instance("A")
            with self.assertRaisesRegex(C.QQOfficeNotSupported, "多个来源"):
                await direct.c2c.send("U", "群或单聊同 ID", msg_id="M")
            for i in range(3):
                await private.send_rich(content="真正的单聊消息", msg_seq=200 if i == 0 else None)
            head = await direct.c2c.stream_send("U", "首片", msg_id="M")
            await direct.c2c.stream_send("U", "续片", stream_msg_id=head["id"], msg_id="M", index=1)
            self.assertEqual([c[2]["json"]["msg_seq"] for c in inst.client.http.calls[-5:]],
                             [200, 201, 202, 203, 203])
            with self.assertRaisesRegex(C.QQOfficeAPIError, "4 次"):
                await private.send_rich(content="第五次")

    async def test_only_messages_to_original_sender_can_use_group_source(self):
        async with service() as (svc, _, inst):
            bound = native_view(svc, inst, native_event(inst, message()))
            direct = svc._instance("A")
            for path, extra in (("/v2/users/OTHER/messages", {}), ("/v2/groups/OTHER/messages", {}),
                                ("/v2/groups/G/stream_messages", {}),
                                ("/v2/users/U/stream_messages", {}),
                                ("/v2/users/U/stream_messages", {"stream_msg_id": "S", "msg_seq": 1}),
                                ("/v2/users/U/files", {"srv_send_msg": True}), ("/channels/U/messages", {})):
                with self.subTest(path=path), self.assertRaises(C.QQOfficeNotSupported):
                    await direct.call("POST", path, json={"msg_id": "M", **extra})
            with self.assertRaises(C.QQOfficeNotSupported):
                await bound.call("POST", "/v2/users/OTHER/messages", target_openid="U", msg_id="M")
            with self.assertRaises(C.QQOfficeNotSupported):
                await direct.send_rich(scene="c2c", target_openid="OTHER", msg_id="M", media=b"image")
            native_view(svc, inst, native_event(inst, message(sender=None, msg_id="NO_AUTHOR")))
            with self.assertRaises(C.QQOfficeNotSupported):
                await direct.c2c.send("U", "作者不明", msg_id="NO_AUTHOR")
            with self.assertRaisesRegex(C.QQOfficeNotSupported, "字符串"):
                await direct.c2c.send("U", "无效来源键", extra={"msg_id": ["M"]})
            with self.assertRaisesRegex(C.QQOfficeNotSupported, "覆盖被动回复来源"):
                await bound.c2c.send("U", "不能变为主动私信", msg_id="M", extra={"msg_id": None})
            self.assertEqual(inst.client.http.calls, [])
            await direct.call("POST", "/v2/users/U/messages", json={"msg_id": "M", "content": "私回"})
            self.assertEqual(inst.client.http.calls[-1][2]["json"]["msg_id"], "M")
            for _ in range(4):
                await direct.c2c.send("U", "未知来源", msg_id="UNKNOWN")
            with self.assertRaisesRegex(C.QQOfficeAPIError, "不改发主动私信"):
                await direct.c2c.send("U", "未知来源超限", msg_id="UNKNOWN")
            self.assertEqual(len(inst.client.http.calls), 5)

    async def test_webhook_observes_before_native_dispatch_and_restores_parser(self):
        async with service(False) as (svc, pm, _):
            inst = adapter("WH", "bot")
            inst.meta = lambda: NS(id="WH", name="qq_official_webhook")
            inst.client._connection = None
            observed, dispatched = [], []

            def dispatch(name, obj):
                windows = svc.routes.state_for(robot_key).windows
                observed.append(windows.source_for("c2c", "U", obj.id, None, group_private=True))
                dispatched.append((name, obj.id, obj.author.member_openid))

            connection = ConnectionSession(1, None, dispatch, api=inst.client.api)
            original = connection.parser["group_at_message_create"]
            inst.webhook_helper = NS(_connection=connection)
            pm._inst_map["WH"] = {"inst": inst}
            svc.refresh()
            view = svc._instance("WH")
            robot_key = view.robot_key
            wrapped = connection.parser["group_at_message_create"]
            svc.refresh()
            self.assertIs(connection.parser["group_at_message_create"], wrapped)
            wrapped({"d": message()})
            await view.c2c.send("U", "私回", msg_id="M", msg_seq=0)
            await view.group.send("G", "群内", msg_id="M")
            self.assertEqual([c[2]["json"]["msg_seq"] for c in inst.client.http.calls], [0, 1])
            del pm._inst_map["WH"]
            svc.refresh()
            self.assertIs(connection.parser["group_at_message_create"], original)
            wrapped({"d": message(msg_id="LATE")})
            self.assertIsNotNone(observed[0])
            self.assertIsNone(observed[1])
            self.assertEqual(dispatched, [("group_at_message_create", "M", "U"),
                                          ("group_at_message_create", "LATE", "U")])

    async def test_expiry_during_rate_wait_releases_group_reservation(self):
        async with service() as (svc, _, inst):
            raw = message()
            now = datetime.fromisoformat(raw["timestamp"]).timestamp() + 59 * 60
            with patch.object(R, "time", NS(time=lambda: now, monotonic=lambda: now)):
                view = native_view(svc, inst, native_event(inst, raw))
                state = svc.routes.state_for(view.robot_key)

                async def expire(*args, **kwargs):
                    nonlocal now
                    now += 120

                with patch.object(state.rate, "acquire", expire):
                    with self.assertRaisesRegex(C.QQOfficeAPIError, "等待发送期间过期"):
                        await view.c2c.send("U", "限流等待", msg_id="M")
                self.assertEqual(state.windows._records["group", "G", "M"].count, 0)
                self.assertEqual(inst.client.http.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
