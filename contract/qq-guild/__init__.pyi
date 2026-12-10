from typing import Protocol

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
