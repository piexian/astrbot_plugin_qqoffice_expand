"""在 AstrBot 中发布 QQ 官方机器人的实例、事件和业务服务。"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Callable

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools
from astrbot.core.star.star import StarMetadata

from .api.c2c import C2CAPI
from .api.group import GroupAPI
from .api.guild import GuildAPI
from .api.manage import ManageAPI
from .core.auth import ADAPTER_NAMES
from .core.client import execute_call, send_rich_bound, upload_media_bound, material_upload_bound
from .core.domain_services import domain_registrations
from .core.errors import QQOfficeNotSupported, QQOfficeRoutingError, StaleSourceEvent
from .core.events import (
    EVENT_ID_SCOPES,
    MESSAGE_SCENES,
    AdapterPatcher,
    EventBus,
    QQOfficeEvent,
    observe_message,
)
from .core.plugin_service import QQOfficeServiceImpl, copy_json
from .core.ratelimit import RateLimiter
from .core.refstore import RefStore
from .core.registry import Registry, collect_methods
from .core.routing import (
    BoundSource,
    RobotKey,
    RobotState,
    RobotStates,
    RouteCore,
    RouteRecord,
)
from .core.service_resources import ServiceResources
from .core.source_bindings import BindingSource, ReplyTarget, SourceBindings
from .core.token_guard import TokenRefreshGuard
from .office_protocol import QQOfficeProtocol

PLUGIN_NAME = "astrbot_plugin_qqoffice_expand"


class Main(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context, config)
        self.config = dict(config) if config else {}

        self.registry = Registry()
        self.event_bus = EventBus(self.config, logger)
        self.refstore: RefStore | None = None
        self._coordinator: asyncio.Task | None = None
        self._terminating: asyncio.Event | None = None   # 进行中的卸载，完成或失败时置位
        self._closed = False
        self._resources = ServiceResources(self, self._view_for, self._describe_event)
        self._token_guard = TokenRefreshGuard()
        self._sources = SourceBindings()
        self.patcher: AdapterPatcher | None = None
        self.routes: RouteCore | None = None
        self.states: RobotStates | None = None

        # 目录保存未绑定函数，调用时使用当前视图自己的命名空间。
        self._build_namespaces()

    # ---------------- 生命周期 ----------------

    async def initialize(self) -> None:
        if self._closed or self._terminating is not None:
            raise RuntimeError("不能重新初始化已停止的 QQ 服务")
        try:
            await self._initialize()
            root = QQOfficeServiceImpl(self, self._resources)
            self.context.service.provide((QQOfficeProtocol, root), *domain_registrations(root.invoke))
        except BaseException:
            try:
                await self.terminate()
            except BaseException as exc:
                logger.error(f"[qqoffice_expand] 初始化失败后的清理异常: {exc!r}")
            raise

    async def _initialize(self) -> None:
        cfg = self.config
        try:
            data_dir = StarTools.get_data_dir(PLUGIN_NAME)
        except Exception:
            data_dir = None
        self.refstore = RefStore(
            data_dir, ttl_days=int(cfg.get("ref_ttl_days", 7) or 0),
            max_entries=int(cfg.get("ref_max_entries", 50000) or 50000),
        )
        # robot_key -> 认证主体限额覆盖（template_list 条目；同身份只读一份）。
        certified_map: dict[str, bool] = {}
        for entry in cfg.get("certified_bots") or []:
            if isinstance(entry, dict) and entry.get("appid"):
                certified_map[str(entry["appid"])] = bool(entry.get("certified", False))

        admin_groups: dict[str, set[str]] = {}
        for entry in cfg.get("developer_admin_groups") or []:
            if isinstance(entry, dict) and entry.get("appid") and entry.get("group_openid"):
                admin_groups.setdefault(str(entry["appid"]), set()).add(str(entry["group_openid"]))

        def _make_state(robot_key: RobotKey):
            certified = certified_map.get(
                robot_key.appid, bool(cfg.get("certified_bot", False))
            )
            return RobotState(robot_key, rate_limiter=RateLimiter(certified_bot=certified),
                              developer_admin_groups=frozenset(admin_groups.get(robot_key.appid, ())))

        self.states = RobotStates(factory=_make_state)
        self.routes = RouteCore(
            getattr(self.context, "platform_manager", None), self.states, logger
        )
        self.routes.bind_view_factory(lambda bound: BoundView(self, bound))
        self.patcher = AdapterPatcher(self.routes, self.event_bus, cfg, logger, native_source=self._native_source)
        self.patcher.set_inbound_recorder(self._record_inbound)
        self._token_guard.install()
        self.patcher.install_adapter_hooks()  # 构造期注入，必须先于平台实例化
        self.event_bus.set_ack_caller(self._ack_interaction)
        self.event_bus.bind_routes(self.routes)

        self.patcher.refresh()          # 已在运行的实例立即挂载（含热安装重载）
        self._coordinator = asyncio.create_task(self._coordinator_loop())
        logger.info(
            f"[qqoffice_expand] 路由实例 "
            f"{sorted(self.routes.routes)}，命名方法 {len(self.registry.names())} 个"
        )

    async def terminate(self) -> None:
        while not self._closed:
            if self._terminating is not None:
                # 被本次卸载等待的回调不能反过来等待卸载完成。
                if asyncio.current_task() in self.event_bus._tasks:
                    return
                await self._terminating.wait()
                continue   # 上一次清理失败或被取消：由本调用重试
            done = self._terminating = asyncio.Event()
            try:
                await self._terminate()
                self._closed = True
            finally:
                self._terminating = None
                done.set()

    async def _terminate(self) -> None:
        if self.routes is not None:
            self.routes.deactivate()   # 先拒绝新请求与在途核验，不触碰本体资源
        self._sources.clear()
        await self._resources.close()
        if self._coordinator is not None:
            self._coordinator.cancel()
            await asyncio.gather(self._coordinator, return_exceptions=True)
            self._coordinator = None
        if self.event_bus:
            await self.event_bus.stop()   # 取消并等待本插件拥有的事件/ACK 任务
        if self.patcher:
            await self.patcher.stop()  # 还原补丁、卸载构造期钩子、停用旧回调
        await self._token_guard.stop()
        if self.refstore:
            self.refstore.close()
        logger.info("[qqoffice_expand] 已卸载（补丁还原、任务取消、refstore 落盘）")

    # ---------------- 实例视图 / 来源绑定 ----------------

    def _instance(self, platform_id: str) -> BoundView:
        """从本体运行索引固定主动调用的机器人身份。"""
        route = self.routes.ensure_current_route(platform_id)
        return BoundView(self, BoundSource.for_instance(platform_id, route.robot_key))

    def _view_for(self, binding: dict) -> BoundView:
        source = self._sources.resolve(binding)
        self.routes.resolve_current(source.bound)
        return BoundView(self, source.bound, target=source.target, ref_id=source.ref_id)

    def _native_source(self, adapter, event: AstrMessageEvent) -> dict:
        route = self.routes.ensure_current_route(event.get_platform_id())
        if route.inst is not adapter or route.client is None or event.bot is not route.client:
            raise QQOfficeRoutingError("原生事件不属于平台当前的 QQ 客户端")
        return self._for_event(event, route)

    def _for_event(self, event, route: RouteRecord) -> dict:
        """在接收侧保存原消息的目标、被动窗口和 REFIDX，只签发一次引用。"""
        origin = self.routes.source_of(route)
        bound = BoundSource.from_event_source(origin)
        if isinstance(event, QQOfficeEvent):
            if event.source != origin or self.routes.resolve_current(bound) is not route:
                raise StaleSourceEvent("扩展事件的挂载来源已失效")
            target = _resolve_ext_event_target(event)
            message_scene = MESSAGE_SCENES.get(event.type)
            needs_reply_id = (message_scene is not None or event.type == "MESSAGE_CREATE"
                              or event.type in EVENT_ID_SCOPES.get(target[0], ()))
            raw = event.raw
            sender = event.user_openid or event.member_openid
            received_at = event.timestamp or event.received_at
        else:
            target = (*_resolve_event_target(event), None, None)
            message_scene = target[0]
            needs_reply_id = True
            message = event.message_obj
            raw = getattr(message, "raw_message", None)
            sender = getattr(getattr(message, "sender", None), "user_id", None)
            received_at = getattr(message, "timestamp", None)

        if message_scene in ("group", "c2c"):
            window = observe_message(
                self.routes.state_for(route.robot_key).windows, message_scene, raw,
                target=target[1], msg_id=target[2], sender=sender, received_at=received_at,
            )
            if window is not None:
                bound = replace(bound, reply_window=window)
                target = (window.scene, window.target, window.msg_id, *target[3:])

        scene, openid, msg_id, _, _ = target
        if needs_reply_id and not (msg_id or target[3]):
            target = (None, None, None, None, None)
        ref_id = None
        if scene and openid and msg_id:
            scope = f"{route.robot_key.prefix()}|{scene}"
            data = getattr(raw, "raw_data", raw)
            if isinstance(data, dict):
                ref_id = self.refstore.record_inbound(scope, openid, msg_id, data)
            if ref_id is None:
                ref_id = self.refstore.get_inbound(scope, openid, msg_id)
        return self._sources.issue(BindingSource(bound, target, ref_id))

    def _describe_event(self, event: QQOfficeEvent) -> dict:
        """只向消费方传递独立的 JSON 字段和已经签发的来源。"""
        self._view_for(event._binding)
        fields = ("type", "name", "raw", "payload_id", "scene", "user_openid", "group_openid",
                  "member_openid", "guild_id", "channel_id", "interaction_id", "timestamp",
                  "user_id", "message_id", "received_at", "is_interaction")
        return copy_json({**{key: getattr(event, key) for key in fields}, "source": event._binding})

    # ---------------- 协调任务 / 清理 ----------------

    COORDINATOR_INTERVAL = 15.0

    def refresh(self) -> None:
        """差异刷新：消费请求侧变化 + 全体扫描（钩子/巡检/订阅共用）。"""
        if self.patcher is None or self._closed or self._terminating is not None:
            return
        try:
            diff = self.routes.refresh_all()
        except Exception as exc:
            logger.error(f"[qqoffice_expand] 差异刷新失败: {exc!r}")
            return
        try:
            self.patcher.apply_diff(diff)
        except Exception as exc:
            logger.error(f"[qqoffice_expand] 补丁差异应用失败: {exc!r}")
        self._prune_idle_states()

    async def _coordinator_loop(self) -> None:
        try:
            while True:
                await asyncio.sleep(self.COORDINATOR_INTERVAL)
                self.refresh()
        except asyncio.CancelledError:
            raise

    @filter.on_platform_loaded()
    async def _on_platform_loaded(self) -> None:
        """本体钩子：平台实例化/重载后触发（无参调用）。只做差异刷新，
        不代表登录完成——传输就绪由请求时 token 判定。"""
        self.refresh()

    @filter.on_plugin_unloaded()
    async def _on_plugin_unloaded(self, star: StarMetadata) -> None:
        """在消费方卸载时撤销它的订阅和输入状态任务。"""
        await self._resources.remove_owner(star.plugin_id)

    def _prune_idle_states(self) -> None:
        """先有界清理过期记录，再判断空闲回收；未过期用量与在途预留保留。"""
        for state in list(self.states):
            state.windows.prune_expired(limit=128)
            state.acks.prune_expired(limit=128)
            state.rate.prune_idle(limit=64)
            if state.idle():
                self.states.discard(state.key)

    def _log(self, level: str, msg: str) -> None:
        getattr(logger, level)(f"[qqoffice_expand] {msg}")

    def _build_namespaces(self) -> None:
        self._ns_types = {
            "group": GroupAPI, "c2c": C2CAPI, "guild": GuildAPI, "manage": ManageAPI,
        }
        self._catalog: dict[str, tuple] = {}
        for prefix, cls in self._ns_types.items():
            ns = cls(None)
            for name, fn in collect_methods(ns).items():
                self._catalog[f"{prefix}.{name}"] = (cls, fn)
                self.registry.register_fn(f"{prefix}.{name}", fn)

    def _status(self) -> dict:
        instances = {}
        robots = {}
        if self.routes is not None:
            instances = {pid: r.snapshot() for pid, r in self.routes.routes.items()}
        if self.states is not None:
            robots = {k.prefix(): s.snapshot() for k, s in self.states.items()}
        return {
            "instances": instances,
            "robots": robots,
            "events": self.event_bus.status(),
            "patcher": self.patcher.status() if self.patcher else {},
            "refstore": self.refstore.snapshot() if self.refstore else {},
            "registry_methods": self.registry.names(),
        }

    # ---------------- 引用 / 入库 / ACK ----------------

    def _record_inbound(self, ev: QQOfficeEvent, route: RouteRecord) -> None:
        ev._binding = self._for_event(ev, route)

    async def _ack_interaction(self, view: "BoundView", interaction_id: str,
                               phase=None) -> dict:
        kwargs = {"_phase": phase} if phase is not None else {}
        return await view.manage.interaction_ack(interaction_id, **kwargs)

    def _format_status(self) -> str:
        st = self._status()
        lines = [f"运行实例 {len(st['instances'])} 个，机器人身份 {len(st['robots'])} 个"]
        for pid, r in st["instances"].items():
            lines.append(
                f"  {pid}: {r['adapter']}/{r['mode']} appid={r['appid']} "
                f"代次={r['generation']} 就绪={r['transport_ready']}"
            )
        for key, s in st["robots"].items():
            lines.append(
                f"  身份 {key}: 窗口 {s['windows']['tracked_msg_ids']}，"
                f"ACK {s['acks']['total']}，频控等待 {s['rate']['total_rate_wait_seconds']}s"
            )
        patcher = st["patcher"]
        for c in patcher.get("instances", []):
            lines.append(
                f"  挂载 {c['platform_id']}: connected={c['connected']} "
                f"on_xxx={c['on_mounted']} intents={[b for b in c['intents_applied']]}"
            )
        ev = st["events"]
        lines.append(f"全局订阅: {ev['subscribers'] or '{}'} on_any={ev['any_subscribers']}")
        lines.append(f"实例作用域订阅: {ev.get('scoped_subscribers') or '{}'}")
        lines.append(f"事件到达计数: {ev['counts'] or '{}'} 自动应答 {ev['auto_acked']} 次")
        lines.append(
            f"事件处理: 运行 {ev['active_handlers']}，等待 {ev['queued_handlers']}，"
            f"丢弃 {ev['dropped_handlers']}，超时 {ev['handler_timeouts']}；"
            f"ACK 在途 {ev['pending_acks']}，跳过 {ev['dropped_acks']}"
        )
        lines.append(f"命名方法 {len(st['registry_methods'])} 个")
        return "\n".join(lines)

    @filter.command("qqoffice_status")
    async def qqoffice_status(self, event: AstrMessageEvent):
        """查看 QQ 官方扩展能力的实例/挂载/订阅/频控状态。"""
        yield event.plain_result(self._format_status())


# ---------------- 绑定视图 ----------------


class BoundView:
    """在固定身份和事件来源上执行原有 QQ 业务方法。"""

    def __init__(self, svc: Main, bound: BoundSource, *, target: ReplyTarget | None = None,
                 ref_id: str | None = None):
        self._svc = svc
        self._bound = bound
        self.group = GroupAPI(self)
        self.c2c = C2CAPI(self)
        self.guild = GuildAPI(self)
        self.manage = ManageAPI(self)
        self._ns_map = {GroupAPI: self.group, C2CAPI: self.c2c,
                        GuildAPI: self.guild, ManageAPI: self.manage}
        self._reply_target = target
        self._event_ref = ref_id

    # -- 基本属性 --

    @property
    def platform_id(self) -> str:
        return self._bound.platform_id

    @property
    def robot_key(self) -> RobotKey:
        """当前绑定的机器人身份；视图未固定身份时惰性核验一次。"""
        self._ensure_identity()
        return self._bound.robot_key

    def prefix(self) -> str:
        return self.robot_key.prefix()

    def _ensure_identity(self) -> None:
        """身份已在视图创建时固定；此处仅做来源/代次/生命周期的轻量核验。"""
        self._svc.routes.resolve_current(self._bound)

    # -- 调用 --

    async def call(self, method: str, path: str, **kwargs):
        self._ensure_identity()
        return await execute_call(self._svc, self._bound, method, path, **kwargs)

    async def invoke(self, name: str, *args, **kwargs):
        """按注册名调用命名方法（如 view.invoke("group.recall", openid, mid)）。

        目录函数在视图自己的实际命名空间实例上调用（保留 helper/_scene），
        并发安全。
        """
        cls, fn = self._svc._catalog[name]
        ns = self._ns_map[cls]
        result = fn(ns, *args, **kwargs)
        if asyncio.iscoroutine(result):
            return await result
        return result

    def on(self, event_type: str, handler) -> Callable:
        """实例作用域订阅：只接收本视图身份实例的该事件（跟随同身份重载）。

        首个订阅触发一次挂载刷新（按需置位 intents）。"""
        self._ensure_identity()
        unsub, _ = self._svc.event_bus.on_scoped(
            self._bound.platform_id, self._bound.robot_key, event_type, handler
        )
        self._svc.refresh()
        return unsub

    def on_any(self, handler) -> Callable:
        self._ensure_identity()
        unsub = self._svc.event_bus.on_scoped_any(
            self._bound.platform_id, self._bound.robot_key, handler
        )
        self._svc.refresh()
        return unsub

    # -- 便捷发送 --

    async def send_rich(self, *, content: str | None = None,
                        markdown: dict | None = None,
                        reference: dict | None = None, media=None,
                        file_type: int = 1, msg_id: str | None = None,
                        event_id: str | None = None,
                        event_id_source: str | None = None,
                        msg_seq: int | None = None, extra: dict | None = None,
                        on_mutex: str = "drop_reference",
                        scene: str | None = None,
                        target_openid: str | None = None) -> dict:
        """用签发时的事件目标回复，或按主动引用显式指定目标发送。"""
        self._ensure_identity()
        if self._reply_target is not None:
            source_scene, source_target, mid, eid, _ = self._reply_target
            if not (source_scene and source_target):
                raise QQOfficeNotSupported("该事件没有可回复的目标")
            supplied = (scene, target_openid, msg_id, event_id, event_id_source)
            if any(value is not None and value != original
                   for value, original in zip(supplied, self._reply_target)):
                raise QQOfficeNotSupported("不能改写事件引用的目标或回复来源")
            for block in (extra, markdown, reference):
                if block and (block.get("msg_id", mid) != mid or block.get("event_id", eid) != eid):
                    raise QQOfficeNotSupported("消息段不能覆盖事件引用的回复来源")
            scene, target_openid, msg_id, event_id, event_id_source = self._reply_target
        return await send_rich_bound(
            self._svc, self._bound,
            scene=scene, target_openid=target_openid, content=content,
            markdown=markdown, reference=reference,
            media=media, file_type=file_type, msg_id=msg_id, event_id=event_id,
            event_id_source=event_id_source, msg_seq=msg_seq, extra=extra,
            on_mutex=on_mutex,
        )

    async def upload_media(self, scene: str, openid: str, source,
                           file_type: int = 1, srv_send_msg: bool = False) -> dict:
        self._ensure_identity()
        return await upload_media_bound(
            self._svc, self._bound, scene, openid, source, file_type, srv_send_msg
        )

    async def material_upload(self, source) -> dict:
        """素材图片一步上传（bot 级），返回 qqbot-media:// Markdown 引用。"""
        self._ensure_identity()
        return await material_upload_bound(self._svc, self._bound, source)


def _resolve_ext_event_target(ev: QQOfficeEvent) -> ReplyTarget:
    """取扩展事件的原目标和消息 ID，仅为允许的事件类型附上 event_id。"""
    scene = ev.scene or ("group" if ev.group_openid else "c2c" if ev.user_openid else None)
    openid = ev.group_openid or ev.user_openid
    if scene in ("guild", "dm") or (ev.guild_id and not openid):
        is_dm = (ev.scene or "").startswith("DIRECT") or "DIRECT_MESSAGE" in ev.type
        target = ev.guild_id if is_dm else ev.channel_id
        msg_id = str(ev.message_id) if ev.message_id else None
        return ("dm" if is_dm else "guild"), target, msg_id, None, None
    if not (scene and openid):
        return None, None, None, None, None
    msg_id = str(ev.message_id) if ev.message_id else None
    event_id = None
    event_id_source = None
    if ev.type in EVENT_ID_SCOPES.get(scene, set()) and ev.payload_id:
        event_id = str(ev.payload_id)
        event_id_source = ev.type
    return scene, str(openid), msg_id, event_id, event_id_source


def _resolve_event_target(event) -> tuple[str | None, str | None, str | None]:
    """(scene, openid, msg_id)；非 QQ 官方平台返回 (None, None, None)。"""
    mo = getattr(event, "message_obj", None)
    platform = getattr(getattr(event, "platform", None), "name", "") or ""
    if platform and platform not in ADAPTER_NAMES:
        return None, None, None
    if getattr(event, "is_button_interaction", lambda: False)():
        # 本体按钮的 message_id 是互动 ID，不能据此推断被动回复。
        return None, None, None
    raw = getattr(mo, "raw_message", None)
    guild_id = raw.get("guild_id") if isinstance(raw, dict) else getattr(raw, "guild_id", None)
    channel_id = raw.get("channel_id") if isinstance(raw, dict) else getattr(raw, "channel_id", None)
    if guild_id:
        # AstrBot 将频道文字消息记为群消息、频道私信记为好友消息，需先看原始来源。
        scene, target = ("guild", channel_id) if getattr(mo, "group_id", None) else ("dm", guild_id)
        return scene, str(target) if target else None, getattr(mo, "message_id", None)
    group_id = getattr(mo, "group_id", None)
    if group_id:
        return "group", str(group_id), getattr(mo, "message_id", None)
    user_id = getattr(getattr(mo, "sender", None), "user_id", None)
    if user_id:
        return "c2c", str(user_id), getattr(mo, "message_id", None)
    return None, None, None
