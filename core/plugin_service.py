"""qq-office 服务的 JSON 边界和业务分发。"""

from __future__ import annotations

import base64
import math
from functools import wraps

from ..office_protocol import QQOfficeProtocol
from . import builders
from .errors import QQOfficeAPIError, QQOfficeNotSupported
from .media import image_size, image_size_from, to_uploadable

_FEATURES = ("qq.instance", "qq.events", "qq.rich_message", "qq.group", "qq.c2c",
             "qq.guild", "qq.manage")
_INSTANCE_FIELDS = ("platform_id", "adapter", "mode", "appid", "environment",
                    "generation", "transport_ready", "closing")
_CALL_OPTIONS = {"path_params", "params", "json", "scene", "target_openid", "endpoint_key",
                 "msg_id", "event_id", "msg_seq"}


def copy_json(value):
    """复制普通 JSON 值，隔离调用方和提供方的可变容器。"""
    try:
        return _copy_json(value)
    except RecursionError as exc:
        raise ValueError("JSON 容器不能循环或嵌套过深") from exc


def _copy_json(value):
    kind = type(value)
    if value is None or kind is str or kind is bool or kind is int:
        return value
    if kind is float:
        if not math.isfinite(value):
            raise ValueError("JSON 数值必须有限")
        return value
    if kind is list:
        return [_copy_json(item) for item in value]
    if kind is dict:
        result = {}
        for key, item in value.items():
            if type(key) is not str:
                raise TypeError("JSON 对象的键必须是字符串")
            result[key] = _copy_json(item)
        return result
    raise TypeError(f"服务仅接受普通 JSON 数据，收到 {kind.__name__}")


def _json_method(method):
    @wraps(method)
    async def checked(self, *args, **kwargs):
        args = [copy_json(arg) for arg in args]
        kwargs = copy_json(kwargs)
        return copy_json(await method(self, *args, **kwargs))

    return checked


def _options(value: dict | None) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise TypeError("选项必须是 JSON 对象")
    return value


async def _image_dimensions(source: str) -> tuple[int, int]:
    try:
        upload = to_uploadable(source)
    except QQOfficeAPIError as error:
        # 媒体归一优先将短字符串识别为路径，小图片也可能是无前缀的 base64。
        try:
            data = base64.b64decode(source, validate=True)
        except ValueError:
            raise error from None
        return image_size(data)
    return await image_size_from(upload)


class QQOfficeServiceImpl(QQOfficeProtocol):
    """将公共服务调用交给当前实例的路由和资源管理器。"""

    def __init__(self, plugin, resources):
        self._plugin = plugin
        self._resources = resources

    @_json_method
    async def get_status(self) -> dict:
        instances = {}
        for pid, route in self._plugin.routes.routes.items():
            snapshot = route.snapshot()
            instances[pid] = {key: snapshot[key] for key in _INSTANCE_FIELDS}
        return {"instances": instances}

    @_json_method
    async def capabilities(self) -> dict:
        return {"features": list(_FEATURES), "methods": self._plugin.registry.names()}

    @_json_method
    async def bind_instance(self, platform_id: str) -> dict:
        if not isinstance(platform_id, str) or not platform_id:
            raise ValueError("platform_id 必须是非空字符串")
        view = self._plugin._instance(platform_id)
        return self._plugin._sources.instance_binding(view._bound)

    @_json_method
    async def invoke(self, binding: dict, name: str, args: list | None = None,
                     kwargs: dict | None = None) -> dict | list | str:
        if args is not None and not isinstance(args, list):
            raise TypeError("args 必须是 JSON 数组")
        args = [] if args is None else args
        kwargs = _options(kwargs)
        if reserved := kwargs.keys() & {"_ctx", "_phase"}:
            raise ValueError(f"不能指定内部参数: {', '.join(sorted(reserved))}")
        view = self._plugin._view_for(binding)
        if name == "c2c.input_notify":
            return await self._resources.input_notify(view, *args, **kwargs)
        return await view.invoke(name, *args, **kwargs)

    @_json_method
    async def call(self, binding: dict, method: str, path: str,
                   options: dict | None = None) -> dict | list:
        options = _options(options)
        if unknown := options.keys() - _CALL_OPTIONS:
            raise ValueError(f"未知 call 选项: {', '.join(sorted(unknown))}")
        return await self._plugin._view_for(binding).call(method, path, **options)

    @_json_method
    async def send_rich(self, binding: dict, *, content: str | None = None,
                        markdown: dict | None = None, reference: dict | None = None,
                        media: str | dict | list | None = None, file_type: int = 1,
                        msg_id: str | None = None, event_id: str | None = None,
                        event_id_source: str | None = None, msg_seq: int | None = None,
                        extra: dict | None = None, on_mutex: str = "drop_reference",
                        scene: str | None = None, target_openid: str | None = None) -> dict:
        view = self._plugin._view_for(binding)
        return await view.send_rich(
            content=content, markdown=markdown, reference=reference, media=media,
            file_type=file_type, msg_id=msg_id, event_id=event_id, event_id_source=event_id_source,
            msg_seq=msg_seq, extra=extra, on_mutex=on_mutex, scene=scene, target_openid=target_openid,
        )

    @_json_method
    async def upload_media(self, binding: dict, scene: str, openid: str, source: str | list,
                           file_type: int = 1, srv_send_msg: bool = False) -> dict:
        if scene not in ("group", "c2c"):
            raise QQOfficeNotSupported("upload_media 仅支持 group 和 c2c 场景")
        return await self._plugin._view_for(binding).upload_media(
            scene, openid, source, file_type, srv_send_msg,
        )

    @_json_method
    async def material_upload(self, binding: dict, source: str | list) -> dict:
        return await self._plugin._view_for(binding).material_upload(source)

    @_json_method
    async def ref_from_event(self, binding: dict) -> str | None:
        view = self._plugin._view_for(binding)
        if view._bound.source_generation is None:
            raise QQOfficeNotSupported("ref_from_event 需要事件引用")
        return view._event_ref

    @_json_method
    async def md(self, content: str | None = None, *, template_id: str | None = None,
                 params: dict | list | None = None, extra: dict | None = None) -> dict:
        return builders.md(content, template_id=template_id, params=params, **_options(extra))

    @_json_method
    async def reference(self, ref_id: str, *, extra: dict | None = None) -> dict:
        return builders.reference(ref_id, **_options(extra))

    @_json_method
    async def md_image(self, url: str, *, width: int | None = None,
                       height: int | None = None, source: str | None = None) -> str:
        if source is not None and (width is None or height is None):
            if not isinstance(source, str):
                raise TypeError("图片来源必须是字符串")
            w, h = await _image_dimensions(source)
            width = w if width is None else width
            height = h if height is None else height
        return builders.md_image(url, width=width, height=height)

    @_json_method
    async def subscribe(self, plugin_id: str, service_id: str, event_type: str | None = None,
                        binding: dict | None = None) -> str:
        return await self._resources.subscribe(plugin_id, service_id, event_type=event_type, binding=binding)

    @_json_method
    async def unsubscribe(self, subscription_id: str) -> bool:
        return await self._resources.unsubscribe(subscription_id)

    @_json_method
    async def input_status(self, task_id: str) -> dict:
        return await self._resources.input_status(task_id)

    @_json_method
    async def cancel_input(self, task_id: str) -> bool:
        return await self._resources.cancel_input(task_id)
