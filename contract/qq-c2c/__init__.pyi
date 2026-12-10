from typing import Protocol

class QQC2CProtocol(Protocol):
    """使用 binding 指定的机器人调用单聊接口，续发任务用字符串 ID 标识。"""

    async def info(
        self, binding: dict, user_openid: str, *, extra: dict | None = None
    ) -> dict:
        """按用户 OpenID 查询机器人好友的基本资料。"""
        ...

    async def send(
        self,
        binding: dict,
        openid: str,
        content: str,
        *,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """发送单聊文本，使用群消息的 msg_id 私回时与群回复共用额度。"""
        ...

    async def stream_send(
        self,
        binding: dict,
        openid: str,
        content_raw: str,
        *,
        index: int = 0,
        input_state: int = 1,
        input_mode: str = "append",
        content_type: str = "markdown",
        stream_msg_id: str | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        is_wakeup: bool | None = None,
        extra: dict | None = None,
    ) -> dict:
        """发送一个单聊流式分片，后续分片使用首片返回的消息 ID。"""
        ...

    async def recall(
        self, binding: dict, openid: str, message_id: str, *, extra: dict | None = None
    ) -> dict:
        """按消息 ID 撤回单聊消息。"""
        ...

    async def upload(
        self,
        binding: dict,
        openid: str,
        source: str | list[str],
        file_type: int = 1,
        *,
        srv_send_msg: bool = False,
    ) -> dict:
        """上传单聊富媒体并返回文件信息，source 可传 URL、路径、base64 或其候选列表。"""
        ...

    async def input_notify(
        self,
        binding: dict,
        openid: str,
        *,
        seconds: int = 60,
        input_type: int = 1,
        msg_id: str | None = None,
        keepalive: bool = False,
        extra: dict | None = None,
        owner_plugin_id: str | None = None,
    ) -> dict | str:
        """单次发送返回输入状态响应；续发时用 owner_plugin_id 指定所属插件，返回任务 ID。"""
        ...

    async def wakeup(
        self, binding: dict, openid: str, content: str, *, extra: dict | None = None
    ) -> dict:
        """向用户发送主动互动召回消息。"""
        ...

    async def upload_prepare(
        self,
        binding: dict,
        openid: str,
        *,
        file_type: int,
        file_size: int | str,
        file_name: str,
        md5: str,
        sha1: str,
        md5_10m: str,
        extra: dict | None = None,
    ) -> dict:
        """申请分片上传，返回 upload_id 和各分片的预签名 URL。"""
        ...

    async def upload_part_finish(
        self,
        binding: dict,
        openid: str,
        upload_id: str,
        part_index: int,
        *,
        block_size: int | str,
        md5: str,
        extra: dict | None = None,
    ) -> dict:
        """在预签名 PUT 成功后，按实际字节数和 MD5 确认该分片。"""
        ...

    async def upload_complete(
        self,
        binding: dict,
        openid: str,
        upload_id: str,
        *,
        file_type: int = 1,
        file_name: str | None = None,
        srv_send_msg: bool = False,
        extra: dict | None = None,
    ) -> dict:
        """合并已确认的分片并返回 file_info；srv_send_msg 为真时同时发送消息。"""
        ...
