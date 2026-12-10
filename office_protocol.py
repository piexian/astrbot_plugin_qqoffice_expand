from typing import Protocol

from astrbot.api.star import service_contract


@service_contract("qq-office")
class QQOfficeProtocol(Protocol):
    """通过普通 JSON 数据调用绑定到 QQ 官方机器人实例的能力。"""

    async def get_status(self) -> dict:
        """返回各平台实例的身份、代次和传输状态，不返回令牌或配置。"""
        ...

    async def capabilities(self) -> dict:
        """返回支持的功能和可传给 invoke 的方法名。"""
        ...

    async def bind_instance(self, platform_id: str) -> dict:
        """按运行中的平台 ID 固定 AppID 和环境，返回同身份重载后仍可用的引用。"""
        ...

    async def invoke(self, binding: dict, name: str, args: list | None = None,
                     kwargs: dict | None = None) -> dict | list | str:
        """按注册名调用业务方法；返回原响应或输入状态任务 ID，业务异常原样抛出。"""
        ...

    async def call(self, binding: dict, method: str, path: str,
                   options: dict | None = None) -> dict | list:
        """发送 QQ API 请求并返回响应对象或数组；未知的顶层 options 字段会报错。"""
        ...

    async def send_rich(self, binding: dict, *, content: str | None = None,
                        markdown: dict | None = None, reference: dict | None = None,
                        media: str | dict | list | None = None, file_type: int = 1,
                        msg_id: str | None = None, event_id: str | None = None,
                        event_id_source: str | None = None, msg_seq: int | None = None,
                        extra: dict | None = None, on_mutex: str = "drop_reference",
                        scene: str | None = None, target_openid: str | None = None) -> dict:
        """向事件原目标或实例引用显式指定的目标发送富消息，返回发送响应。"""
        ...

    async def upload_media(self, binding: dict, scene: str, openid: str, source: str | list,
                           file_type: int = 1, srv_send_msg: bool = False) -> dict:
        """向 group 或 c2c 会话上传媒体并返回文件响应，其他场景抛出 QQOfficeNotSupported。"""
        ...

    async def material_upload(self, binding: dict, source: str | list) -> dict:
        """向绑定机器人上传本地图片或 base64 素材，返回素材接口响应。"""
        ...

    async def ref_from_event(self, binding: dict) -> str | None:
        """从有效事件引用读取 REFIDX；原消息没有引用索引时返回 None。"""
        ...

    async def md(self, content: str | None = None, *, template_id: str | None = None,
                 params: dict | list | None = None, extra: dict | None = None) -> dict:
        """用正文或模板参数构建 markdown 消息段，extra 为附加字段。"""
        ...

    async def reference(self, ref_id: str, *, extra: dict | None = None) -> dict:
        """用 REFIDX 和附加字段构建 message_reference 消息段。"""
        ...

    async def md_image(self, url: str, *, width: int | None = None,
                       height: int | None = None, source: str | None = None) -> str:
        """按显式尺寸、本地或 base64 图片的尺寸、默认 512 的顺序生成 Markdown；URL 不下载。"""
        ...

    async def subscribe(self, plugin_id: str, service_id: str, event_type: str | None = None,
                        binding: dict | None = None) -> str:
        """登记接收扩展事件的回调服务，可按事件或实例筛选，返回订阅 ID。"""
        ...

    async def unsubscribe(self, subscription_id: str) -> bool:
        """按订阅 ID 解除回调，返回是否移除了订阅。"""
        ...

    async def input_status(self, task_id: str) -> dict:
        """按任务 ID 查询持续发送输入状态的任务。"""
        ...

    async def cancel_input(self, task_id: str) -> bool:
        """按任务 ID 停止发送输入状态，返回是否取消了任务。"""
        ...
