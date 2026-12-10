from typing import Protocol

class QQGroupProtocol(Protocol):
    """使用 binding 指定的机器人调用群聊接口，返回 QQ 的响应字典。"""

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
        """向群发送文本，可用 msg_id 或 event_id 指定回复来源。"""
        ...

    async def recall(
        self, binding: dict, openid: str, message_id: str, *, extra: dict | None = None
    ) -> dict:
        """按消息 ID 撤回群消息。"""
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
        """上传群富媒体并返回文件信息，source 可传 URL、路径、base64 或其候选列表。"""
        ...

    async def info(
        self, binding: dict, openid: str, *, extra: dict | None = None
    ) -> dict:
        """按群 OpenID 查询群资料。"""
        ...

    async def bot_state(
        self, binding: dict, openid: str, *, extra: dict | None = None
    ) -> dict:
        """查询机器人在指定群内的状态。"""
        ...

    async def set_mute(
        self,
        binding: dict,
        openid: str,
        members: list[dict],
        *,
        extra: dict | None = None,
    ) -> dict:
        """按 members 中的操作批量添加、更新或解除群成员禁言。"""
        ...

    async def mute_member(
        self, binding: dict, openid: str, member_openid: str, expire_at: str
    ) -> dict:
        """禁言指定群成员，直到 RFC 3339 格式的 expire_at。"""
        ...

    async def unmute_member(
        self, binding: dict, openid: str, member_openid: str
    ) -> dict:
        """解除指定群成员的禁言。"""
        ...

    async def get_mute(
        self, binding: dict, openid: str, *, extra: dict | None = None
    ) -> dict:
        """查询群禁言模式和成员禁言列表。"""
        ...

    async def members(
        self, binding: dict, openid: str, *, cursor: str = "", extra: dict | None = None
    ) -> dict:
        """按游标分页查询群成员，next_cursor 为空时已经到达末页。"""
        ...

    async def member_info(
        self,
        binding: dict,
        openid: str,
        member_openid: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """按成员 OpenID 查询其在指定群内的资料。"""
        ...

    async def remove_members(
        self,
        binding: dict,
        openid: str,
        member_openids: list[str],
        *,
        add_to_member_blacklist: bool = False,
        extra: dict | None = None,
    ) -> dict:
        """一次移除 1 至 20 名群成员，不支持同时拉黑。"""
        ...

    async def blacklist(
        self,
        binding: dict,
        openid: str,
        *,
        cursor: str = "",
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按游标分页查询群黑名单。"""
        ...

    async def set_blacklist(
        self,
        binding: dict,
        openid: str,
        op: str,
        member_openids: list[str],
        *,
        extra: dict | None = None,
    ) -> dict:
        """添加或移除黑名单成员，响应的 fail_openids 列出失败项。"""
        ...

    async def join_requests(
        self,
        binding: dict,
        openid: str,
        *,
        cursor: str = "",
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按游标分页查询入群申请。"""
        ...

    async def join_approve(
        self,
        binding: dict,
        openid: str,
        member_openid: str,
        *,
        op: str = "approve",
        join_request_id: str | None = None,
        reject_reason: str | None = None,
        add_to_member_blacklist: bool | None = None,
        extra: dict | None = None,
    ) -> dict:
        """批准或拒绝入群申请，拒绝时可指定原因和是否拉黑。"""
        ...

    async def strategy_list(
        self,
        binding: dict,
        *,
        cursor: str = "",
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按游标分页查询入群审批策略。"""
        ...

    async def strategy_create(
        self,
        binding: dict,
        *,
        group_openids: list[str] | None = None,
        group_ids: list | None = None,
        is_enable: str | None = None,
        expire_at: str | None = None,
        remark: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """创建入群审批策略，group_openids 和 group_ids 只能选一种。"""
        ...

    async def strategy_update(
        self,
        binding: dict,
        strategy_id: str,
        *,
        is_enable: str | None = None,
        expire_at: str | None = None,
        remark: str | None = None,
        group_action: dict | None = None,
        extra: dict | None = None,
    ) -> dict:
        """修改入群审批策略，可用 group_action 添加或移除适用群。"""
        ...

    async def strategy_delete(
        self, binding: dict, strategy_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除指定的入群审批策略。"""
        ...

    async def strategy_execute(
        self, binding: dict, strategy_id: str, *, extra: dict | None = None
    ) -> dict:
        """手动执行一次指定的入群审批策略。"""
        ...

    async def strategy_whitelist(
        self,
        binding: dict,
        strategy_id: str,
        op: str,
        whitelist_users: list[str],
        *,
        extra: dict | None = None,
    ) -> dict:
        """按 add 或 del 增删策略白名单中的 QQ 号。"""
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
