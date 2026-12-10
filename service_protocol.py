"""QQ 官方扩展的 AstrBot 插件间服务契约。"""

from typing import Protocol

from astrbot.api.star import service_contract

from .office_protocol import QQOfficeProtocol

__all__ = [
    "QQC2CProtocol",
    "QQGroupProtocol",
    "QQGuildProtocol",
    "QQManageProtocol",
    "QQOfficeProtocol",
]


@service_contract("qq-group")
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


@service_contract("qq-c2c")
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


@service_contract("qq-guild")
class QQGuildProtocol(Protocol):
    """使用 binding 指定的机器人操作频道和频道私信，保留 QQ 的字典或列表响应。"""

    async def send(
        self,
        binding: dict,
        channel_id: str,
        *,
        content: str | None = None,
        embed: dict | None = None,
        ark: dict | None = None,
        markdown: dict | None = None,
        message_reference: dict | None = None,
        msg_id: str | None = None,
        event_id: str | None = None,
        msg_seq: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """向子频道发送消息，可指定文本、富消息字段或被动回复来源。"""
        ...

    async def guild_info(
        self, binding: dict, guild_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询指定频道的资料。"""
        ...

    async def channel_info(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询指定子频道的资料。"""
        ...

    async def channels(
        self, binding: dict, guild_id: str, *, extra: dict | None = None
    ) -> list:
        """返回频道下的子频道列表。"""
        ...

    async def guilds(
        self,
        binding: dict,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int = 100,
        extra: dict | None = None,
    ) -> list:
        """分页返回机器人加入的频道列表。"""
        ...

    async def channel_create(
        self,
        binding: dict,
        guild_id: str,
        name: str,
        type: int,
        *,
        extra: dict | None = None,
    ) -> dict:
        """在指定频道中按名称和类型创建子频道。"""
        ...

    async def channel_update(
        self, binding: dict, channel_id: str, *, extra: dict
    ) -> dict:
        """用 extra 指定要修改的子频道字段。"""
        ...

    async def channel_delete(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除指定子频道。"""
        ...

    async def online_nums(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询音视频或直播子频道的在线人数。"""
        ...

    async def members(
        self,
        binding: dict,
        guild_id: str,
        *,
        after: str = "0",
        limit: int = 1,
        extra: dict | None = None,
    ) -> list:
        """返回一页频道成员，after 取上页末尾的用户 ID。"""
        ...

    async def member_info(
        self, binding: dict, guild_id: str, user_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询指定用户在频道内的成员资料。"""
        ...

    async def member_remove(
        self,
        binding: dict,
        guild_id: str,
        user_id: str,
        *,
        add_blacklist: bool = False,
        delete_history_msg_days: int = 0,
        extra: dict | None = None,
    ) -> dict:
        """移除频道成员，可同时拉黑或删除指定天数的历史消息。"""
        ...

    async def roles(
        self, binding: dict, guild_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询频道的身份组及其信息。"""
        ...

    async def role_create(
        self,
        binding: dict,
        guild_id: str,
        *,
        name: str | None = None,
        color: int | None = None,
        hoist: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按名称、颜色或独立展示设置创建频道身份组。"""
        ...

    async def role_update(
        self, binding: dict, guild_id: str, role_id: str, *, extra: dict
    ) -> dict:
        """用 extra 修改频道身份组的名称、颜色或独立展示设置。"""
        ...

    async def role_delete(
        self, binding: dict, guild_id: str, role_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除指定的频道身份组。"""
        ...

    async def role_members(
        self,
        binding: dict,
        guild_id: str,
        role_id: str,
        *,
        start_index: str = "0",
        limit: int = 1,
        extra: dict | None = None,
    ) -> dict:
        """分页查询身份组成员，响应含 data 和下一页位置 next。"""
        ...

    async def member_role_add(
        self,
        binding: dict,
        guild_id: str,
        user_id: str,
        role_id: str,
        *,
        channel_id: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """给频道成员添加身份组；子频道管理员身份组还需要 channel_id。"""
        ...

    async def member_role_remove(
        self,
        binding: dict,
        guild_id: str,
        user_id: str,
        role_id: str,
        *,
        channel_id: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """移除频道成员的指定身份组。"""
        ...

    async def member_permissions(
        self, binding: dict, channel_id: str, user_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询成员在指定子频道的权限位图。"""
        ...

    async def set_member_permissions(
        self,
        binding: dict,
        channel_id: str,
        user_id: str,
        *,
        add: str = "0",
        remove: str = "0",
        extra: dict | None = None,
    ) -> dict:
        """按 add 和 remove 位图修改成员在子频道的权限。"""
        ...

    async def role_permissions(
        self, binding: dict, channel_id: str, role_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询身份组在指定子频道的权限位图。"""
        ...

    async def set_role_permissions(
        self,
        binding: dict,
        channel_id: str,
        role_id: str,
        *,
        add: str = "0",
        remove: str = "0",
        extra: dict | None = None,
    ) -> dict:
        """按 add 和 remove 位图修改身份组在子频道的权限。"""
        ...

    async def mute(
        self,
        binding: dict,
        guild_id: str,
        *,
        mute_seconds: str | None = None,
        mute_end_timestamp: str | None = None,
        user_ids: list[str] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """设置或解除频道禁言；省略 user_ids 时对全员生效。"""
        ...

    async def mute_member(
        self,
        binding: dict,
        guild_id: str,
        user_id: str,
        *,
        mute_seconds: str | None = None,
        mute_end_timestamp: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """设置指定频道成员的禁言时长或结束时间。"""
        ...

    async def message_setting(
        self, binding: dict, guild_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询频道的主动消息推送设置。"""
        ...

    async def recall(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        *,
        hidetip: bool = False,
        extra: dict | None = None,
    ) -> dict:
        """撤回子频道消息，hidetip 为真时隐藏撤回提示。"""
        ...

    async def dm_create(
        self,
        binding: dict,
        recipient_id: str,
        source_guild_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """为指定频道成员创建私信会话，返回用于发送私信的 guild_id。"""
        ...

    async def dm_send(
        self,
        binding: dict,
        guild_id: str,
        content: str | None = None,
        *,
        msg_id: str | None = None,
        event_id: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """向频道私信会话发送消息，guild_id 使用私信会话 ID。"""
        ...

    async def dm_recall(
        self,
        binding: dict,
        guild_id: str,
        message_id: str,
        *,
        hidetip: bool = False,
        extra: dict | None = None,
    ) -> dict:
        """撤回机器人自己发送的频道私信。"""
        ...

    async def announce_create(
        self,
        binding: dict,
        guild_id: str,
        *,
        message_id: str | None = None,
        channel_id: str | None = None,
        announces_type: int | None = None,
        recommend_channels: list[dict] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """设置频道消息公告或推荐子频道公告。"""
        ...

    async def announce_delete(
        self,
        binding: dict,
        guild_id: str,
        message_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """删除指定消息公告；message_id 为 all 时删除推荐子频道公告。"""
        ...

    async def pins(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询子频道的精华消息。"""
        ...

    async def pin_add(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """将指定消息添加到子频道的精华消息中。"""
        ...

    async def pin_remove(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """移除精华消息；message_id 为 all 时清空。"""
        ...

    async def schedules(
        self,
        binding: dict,
        channel_id: str,
        *,
        since: int | None = None,
        extra: dict | None = None,
    ) -> list:
        """返回日程列表，since 是毫秒时间戳，省略时查询当天。"""
        ...

    async def schedule_info(
        self,
        binding: dict,
        channel_id: str,
        schedule_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """查询子频道中的指定日程。"""
        ...

    async def schedule_create(
        self,
        binding: dict,
        channel_id: str,
        schedule: dict,
        *,
        extra: dict | None = None,
    ) -> dict:
        """根据 schedule 创建子频道日程，时间戳使用毫秒字符串。"""
        ...

    async def schedule_update(
        self,
        binding: dict,
        channel_id: str,
        schedule_id: str,
        schedule: dict,
        *,
        extra: dict | None = None,
    ) -> dict:
        """根据 schedule 修改子频道中的指定日程。"""
        ...

    async def schedule_delete(
        self,
        binding: dict,
        channel_id: str,
        schedule_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """删除子频道中的指定日程。"""
        ...

    async def reaction_add(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        emoji_type: int,
        emoji_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """给消息添加指定类型和 ID 的表情表态。"""
        ...

    async def reaction_remove(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        emoji_type: int,
        emoji_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """撤销机器人对消息的指定表情表态。"""
        ...

    async def reaction_users(
        self,
        binding: dict,
        channel_id: str,
        message_id: str,
        emoji_type: int,
        emoji_id: str,
        *,
        cookie: str | None = None,
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """分页查询用指定表情表态的用户，cookie 用于获取下一页。"""
        ...

    async def audio_control(
        self,
        binding: dict,
        channel_id: str,
        status: int,
        *,
        audio_url: str | None = None,
        text: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        """控制子频道音频的开始、暂停、继续或停止。"""
        ...

    async def mic_on(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """让机器人在语音子频道上麦。"""
        ...

    async def mic_off(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """让机器人在语音子频道下麦。"""
        ...

    async def threads(
        self, binding: dict, channel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询论坛子频道的主题列表，保留响应中的分页信息。"""
        ...

    async def thread_info(
        self,
        binding: dict,
        channel_id: str,
        thread_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """查询论坛子频道中指定主题的详情。"""
        ...

    async def thread_create(
        self,
        binding: dict,
        channel_id: str,
        title: str,
        content: str,
        format: int = 1,
        *,
        extra: dict | None = None,
    ) -> dict:
        """按指定内容格式创建论坛主题。"""
        ...

    async def thread_delete(
        self,
        binding: dict,
        channel_id: str,
        thread_id: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """删除指定论坛主题。"""
        ...

    async def api_permissions(
        self, binding: dict, guild_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询机器人在指定频道的接口权限。"""
        ...

    async def api_permission_demand(
        self,
        binding: dict,
        guild_id: str,
        channel_id: str,
        path: str,
        method: str,
        desc: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """向指定子频道发送接口授权链接，请频道管理员授权。"""
        ...


@service_contract("qq-manage")
class QQManageProtocol(Protocol):
    """使用 binding 指定的机器人管理菜单、指令面板、互动应答和图片素材。"""

    async def me(self, binding: dict, *, extra: dict | None = None) -> dict:
        """查询绑定机器人的资料，保留分享链接等原始字段。"""
        ...

    async def interaction_ack(
        self,
        binding: dict,
        interaction_id: str,
        code: int = 0,
        *,
        extra: dict | None = None,
    ) -> dict:
        """按 code 应答互动回调，同一 interaction_id 只能应答一次。"""
        ...

    async def menu_get(self, binding: dict, *, extra: dict | None = None) -> dict:
        """查询机器人的自定义菜单。"""
        ...

    async def menu_put(
        self, binding: dict, items: list[dict], *, extra: dict | None = None
    ) -> dict:
        """用 items 全量替换机器人的自定义菜单。"""
        ...

    async def panel_list(
        self,
        binding: dict,
        scope: str,
        *,
        cursor: str = "",
        limit: int | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按场景和游标分页查询指令面板。"""
        ...

    async def panel_create(
        self,
        binding: dict,
        scope: str,
        panel: dict,
        *,
        target_type: str | None = None,
        user_openids: list[str] | None = None,
        group_openids: list[str] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """为指定场景创建指令面板，可指定关联用户或群。"""
        ...

    async def panel_get(
        self, binding: dict, panel_id: str, *, extra: dict | None = None
    ) -> dict:
        """查询指令面板的内容及关联对象。"""
        ...

    async def panel_update(
        self, binding: dict, panel_id: str, panel: dict, *, extra: dict | None = None
    ) -> dict:
        """覆盖指令面板的内容与备注，保留已有的关联对象。"""
        ...

    async def panel_delete(
        self, binding: dict, panel_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除指定的指令面板。"""
        ...

    async def panel_target(
        self,
        binding: dict,
        panel_id: str,
        op: str,
        *,
        user_openids: list[str] | None = None,
        group_openids: list[str] | None = None,
        extra: dict | None = None,
    ) -> dict:
        """按 add 或 del 增删指令面板关联的用户或群。"""
        ...

    async def material_prepare(
        self,
        binding: dict,
        file_name: str,
        file_size: int,
        content_type: str,
        md5: str,
        sha1: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        """申请上传素材图片，返回 upload_id 和预签名 PUT URL。"""
        ...

    async def material_complete(
        self, binding: dict, upload_id: str, md5: str, *, extra: dict | None = None
    ) -> dict:
        """确认素材上传完成，返回 image_id 和素材引用。"""
        ...

    async def material_list(
        self, binding: dict, *, cursor: str = "", extra: dict | None = None
    ) -> dict:
        """按上传时间倒序分页查询仍有效的素材图片。"""
        ...

    async def material_delete(
        self, binding: dict, image_id: str, *, extra: dict | None = None
    ) -> dict:
        """删除素材图片并释放配额，不影响已经发送的消息。"""
        ...

    async def material_upload(self, binding: dict, source: str | list[str]) -> dict:
        """用本地图片路径、base64 或其候选列表上传素材，返回图片 ID 和引用。"""
        ...
