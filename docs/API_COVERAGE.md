# QQ 官方接口覆盖与调用约定

2026-12-07 对照 QQ v2 文档核对了群回复、成员移除、消息撤回、好友资料及富消息规则。扩展复用宿主的 `qq-botpy 1.2.1` HTTP 客户端。

插件提供其他插件可调用的命名接口和可卸载的适配器补丁。AstrBot 已有普通消息收发、富媒体上传、频道当前事件回复等能力；这些高层流程继续由 AstrBot 负责。SDK 已提供部分频道接口，本插件将它们统一到现有鉴权、错误处理和能力注册入口。

## 通用约定

- `视图.call()` 和命名方法保留 JSON 对象与数组（包括 `application/json; charset=utf-8`），顶层正整数 `code` 即使没有 `message` 也按业务错误处理。确认收到的空 2xx 正文返回 `{}`；超时、非空非法 JSON、标量和 HTML 均报错，结果未知的写请求不自动重发。
- `extra` 用于补充官方字段；GET 合并进查询参数，写接口合并进 JSON。频道撤回的 `extra` 合并进查询参数；`menu_put` 的 `extra` 沿用原约定合并进 `menu`。
- 不自动遍历所有分页、不自动拆分批量管理请求，也不把部分失败转换成全成功。调用方决定操作范围并检查返回结果。
- 所有公开方法自动注册为 `group.*`、`c2c.*`、`guild.*`、`manage.*`，可在绑定视图上用 `qq.invoke()` 调用。
- 方法目录只构建一次；调用前以绑定视图（配置实例 ID + 机器人身份 + 运行代次）解析到本体适配器当前的 botpy HTTP，实例缺失/身份改绑/传输未就绪时明确报错（见 README 多实例语义）。自建 HTTP 兜底已移除：请求一律经由本体适配器。
- 扩展事件视图的自动回复字段：msg_id 取消息 id（含频道消息）；event_id 仅在事件类型属于官方允许集合（GROUP_ADD_ROBOT/GROUP_MSG_RECEIVE/INTERACTION_CREATE/C2C_MSG_RECEIVE/FRIEND_ADD）时推断，并按同一 EVENT_ID_SCOPES 校验；其余事件不伪造 event_id，也不跳过主动消息配额。引用查询按事件来源核验，过期事件不返回新机器人命名空间的引用。
- 文档明确给出频率的接口使用对应限流。未注明频率的旧频道管理接口使用默认桶，仍由服务端权限和频控规则裁决。

## 私聊与群聊

| 能力 | 插件入口 | 契约与官方来源 |
| --- | --- | --- |
| 普通与富消息 | `c2c.send`、`group.send`、`qq.send_rich` | [C2C](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_messages.post.html)、[群聊](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_messages.post.html)：保留现有封装，支持 Markdown 和引用；原始字段可通过 `call` 或 `extra` 传入 |
| 单聊用户资料 | `qq.c2c.info(user_openid, *, extra=None)` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_info.get.html)：仅可查询当前机器人好友，每个机器人 10 QPS；无好友关系抛 `QQOfficeAPIError`（`40184001`）。原样返回 `username`、`avatar`、`allow_proactive_msg`（可为 `false`）、绑定第三方应用时的 `union_openid` 及其他字段 |
| 单聊撤回 | `c2c.recall` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_messages_message_id.delete.html)：10 QPS，2 分钟内 |
| 群撤回 | `group.recall` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_messages_message_id.delete.html)：10 QPS，2 分钟内；群管理员可撤普通成员消息。`40064009` 表示其他成员已撤回，`40064010` 表示本机器人已撤回、不能重复操作；两者均抛出业务错误，不重试 |
| 输入状态、互动召回 | `c2c.input_notify`、`c2c.wakeup` | 复用单聊发送接口；输入状态最长 60 秒，keepalive 句柄由调用方取消 |
| 独立流式分片 | `c2c.stream_send` | [stream_messages](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_stream_messages.post.html)：50 QPS，`index` 从 0 递增，结束片 `input_state=10`；首片响应 `id` 用作续片 `stream_msg_id` |
| 普通上传 | `c2c.upload`、`group.upload` | [单聊 files](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_files.post.html)、[群聊 files](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_files.post.html)：50 QPS；本地直传自动带 `file_name`（二进制直传必填），超过 5MB 自动改走分片链路 |
| 素材图片 | `manage.material_prepare`、`manage.material_complete`、`manage.material_list`、`manage.material_delete`、`manage.material_upload` | [素材管理](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/material-management.html)：图片 ≤10MB（png/jpeg/gif/webp），单机器人 100 张、90 天滑动过期；`material_upload` 一步返回 Markdown 可用的 `qqbot-media://` 引用 |
| 分片上传控制 | 两个命名空间都有 `upload_prepare`、`upload_part_finish`、`upload_complete` | [单聊预上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_id_upload_prepare.post.html)、[单聊分片确认](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_id_upload_part_finish.post.html)、[群预上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_id_upload_prepare.post.html)、[群分片确认](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_id_upload_part_finish.post.html)：准备和确认 10 QPS，合并走 files |

按[消息收发概述](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/overview.html)，群与 C2C 都从原消息起算 60 分钟，分别为 5 次和 4 次。开发者是群主或管理员的群可按 AppID 配置 50 次。用群 `msg_id` 私回仅限 `POST /v2/users/{原发送者}/messages`，与群内回复共用额度和序号，好友关系由 QQ 校验，失败不改发主动私信。

AstrBot 基线已有 `send_streaming(generator)`，使用 `/messages` 上的旧 `stream` 字段。`c2c.stream_send` 补充新的 `/stream_messages` 协议，不替换 AstrBot 的生成器调度，也不据此认定旧协议失效。同一流的续片不重复消耗本插件的普通被动回复次数；`msg_seq` 不传时首片按回复键分配，续片自动沿用首片序号；显式传入时由调用方保持一致。首片被动窗口失效时直接报错，由调用方决定是否显式开启主动流，避免首片与续片使用不同的引用参数。

分片控制接口供需要控制上传流程的插件使用：计算校验值 → `upload_prepare` → 按返回的 `parts` 向预签名 URL 执行 PUT → 每片 `upload_part_finish` → `upload_complete`。大小字段按官方要求发送字符串，`md5_10m` 取前 **10002432 字节**。预签名 PUT、并发和重试由调用方依据 `upload_config` 管理；普通发送仍可使用 AstrBot 的现有完整分片上传流程。`c2c.upload`/`group.upload` 遇到超过 5MB 的本地文件时自动走同一条分片链路（含 `file_name`），调用方无需自行分流。

素材图片用于 Markdown 消息：`url = (await qq.manage.material_upload("kline.png"))["url"]`，随后在 markdown content 中以 `![说明 #宽px #高px](url)` 引用；与公网图片 URL 可混用。

主动配额按场景分开：[官方规则](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/overview.html)中群聊认证主体 60/分钟、未认证 30/分钟；C2C 认证主体 10/秒、未认证 5/秒且 30/分钟。两种场景各有单关系 20/分钟、1000/天限制。频道不套用这些 QQ 私聊/群聊配额，文字子频道的 5/秒限制按子频道计数；频道可配置主动额度及私信每日额度由服务端裁决。

### 图文卡片与群提醒

群聊和单聊都支持 `msg_type=8` 的图文卡片。`title` 为 1–50 个字符，`description` 为 1–200 个字符；跳转地址和图片地址均须使用 HTTPS，分别不超过 1024 个字符。

```python
card = {
    "type": "tuwen",
    "content": {
        "title": "活动安排",
        "description": "查看本周活动时间和报名方式",
        "url": "https://example.com/events",
        "pic_url": "https://example.com/events.png",
    },
}
await service.for_event(event).send_rich(extra={"msg_type": 8, "card": card})
```

群文本和 Markdown 可使用 `<qqbot-at-everyone />` 提醒全体成员。机器人本身必须是群管理员，每个群每个自然日限发一次；这与开发者管理群的 50 次被动回复额度是两条不同的规则。见[群聊文本交互](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/text-chain.html)。

## 群管理

| 能力 | 插件入口 | 契约与官方来源 |
| --- | --- | --- |
| 群信息、机器人状态 | `group.info`、`group.bot_state` | [群信息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_info.get.html)、[群内状态](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_bot_state.get.html)，各 30 QPM |
| 申请列表、审批 | `group.join_requests`、`group.join_approve` | [申请列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_join_request_list.get.html) 30 QPM，`limit` 默认 20、最大 50；[审批](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_approval_join_request_member_openid.post.html) 60 QPM，回传对应 `join_request_id`，拒绝时可附理由和拉黑 |
| 禁言 | `group.get_mute`、`set_mute`、`mute_member`、`unmute_member` | [查询](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_restrict_chat_setting.get.html) 30 QPM；[设置](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_restrict_chat_setting.post.html) 60 QPM；时间为 RFC3339，最长 30 天 |
| 自动审批策略 | `strategy_list/create/update/delete/execute/whitelist` | [策略列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy.get.html)及其相邻五个接口均已封装；[更新策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id.patch.html)使用 `group_action`；[执行策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id_execute.post.html)为异步操作，返回成功不代表扫描完成 |
| 成员列表 | `group.members` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_members.get.html)：60 QPM；仅 cursor 分页，每页最多 30 人，响应 `members/next_cursor` |
| 成员详情 | `group.member_info` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_members_member_openid.get.html)：30 QPM，含昵称、角色、入群时间等 |
| 批量移除 | `group.remove_members` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_batch_remove_members.post.html)：30 QPM，只发 `member_openids`（1 至 20 个非空字符串），超限不拆批；成功返回 `remove_members_result: "success"` |
| 黑名单列表 | `group.blacklist` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_member_blacklist.get.html)：30 QPM，`limit` 默认 20、最大 100，响应 `users/next_cursor` |
| 黑名单增删 | `group.set_blacklist` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_member_blacklist.post.html)：60 QPM，`op=add/del`，最多 20 人；add 要求目标已不在群中，检查 `fail_openids` |

批量移除忽略旧参数 `add_to_member_blacklist=False`；命名参数或 `extra` 要求拉黑时，插件在请求前抛出 `QQOfficeNotSupported`。`extra["member_openids"]` 覆盖原名单后仍须通过校验，其他未声明的字段会被拒绝。需要拉黑时，确认移除成功后再显式调用 `group.set_blacklist`，并检查该调用返回的 `result["fail_openids"]`。

批量移除返回 `40103012` 时请群主打开“移除群成员”权限；返回 `40103011` 时请在 WEB 管理端打开该开关。成员列表、成员详情和黑名单接口仍限白名单，未授权时返回 `11253`。审批和禁言需要机器人是群管理员。

禁言批量上限存在 10/20 人的文档版本差异；插件不强制截断批量列表，调用方应以自己应用的实际权限和服务端结果为准。

## 频道管理

以下入口均位于绑定视图的 `qq.guild`；`qq.manage.me()` 为机器人全局信息。频道成员使用 `user_id`，与 QQ 群的 `member_openid` 分开。

| 能力 | 命名方法 | 主要契约与官方来源 |
| --- | --- | --- |
| 机器人信息、频道列表 | `manage.me`、`guilds` | [机器人信息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/users_me.get.html)、[频道列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/users_me_guilds.get.html)：50 QPS；列表为数组，`before/after/limit`，limit 最大 100 |
| 频道/子频道查询 | `guild_info`、`channels`、`channel_info`、`online_nums` | [频道详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id.get.html)、[子频道列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id_channels.get.html)、[子频道详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.get.html)均 50 QPS；[在线人数](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/get_online_nums.html)用于音视频/直播子频道 |
| 子频道维护 | `channel_create/update/delete` | [创建](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id_channels.post.html)、[修改](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.patch.html)、[删除](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.delete.html)：50 QPS，私域、管理员 |
| 成员 | `members`、`member_info`、`member_remove`、`role_members` | [成员列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_members.html)使用 after=user.id、limit 1..400，数组为空才结束，跨页可能重复；[角色成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_role_members.html)使用 start_index，响应 data/next；[详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_member.html)、[移除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/delete_member.html) |
| 身份组 | `roles`、`role_create/update/delete`、`member_role_add/remove` | [身份组列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/get_guild_roles.html)、[创建](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/post_guild_role.html)、[修改](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/patch_guild_role.html)、[删除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/delete_guild_role.html)；[添加成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/put_guild_member_role.html)与[移除成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/delete_guild_member_role.html)在 role_id=5 时须传 channel_id |
| 子频道权限 | `member_permissions`、`set_member_permissions`、`role_permissions`、`set_role_permissions` | [用户权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/put_channel_permissions.html)、[角色权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/put_channel_roles_permissions.html)：add/remove 为字符串位图，冲突时 remove 优先 |
| 禁言与消息设置 | `mute`、`mute_member`、`message_setting` | [全员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_mute.html)、[单人](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_member_mute.html)、[批量](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_mute_multi_member.html)：时间为秒数字符串，'0'解除；批量返回成功 user_ids；[消息设置](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/setting/message_setting.html)可查询主动推送配置 |
| 消息与私信 | `send`、`recall`、`dm_create/send/recall` | [频道发送](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/send.html)、[撤回](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/recall.html)、[私信](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/dms.html)：dm_create 返回的 guild_id 为私信会话 ID，不能用 C2C OpenID 替代 |
| 公告 | `announce_create/delete` | [创建](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/announces/post_guild_announces.html)、[删除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/announces/delete_guild_announces.html)：推荐子频道最多 3 个、整体替换；删除推荐公告用 message_id='all' |
| 精华 | `pins`、`pin_add/remove` | [查询](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/get_pins_message.html)、[添加](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/put_pins_message.html)、[移除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/delete_pins_message.html)：最多 20 条，移除时 'all' 清空 |
| 日程 | `schedules`、`schedule_info/create/update/delete` | [列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/schedule/get_schedules.html)为数组；[创建](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/schedule/post_schedule.html)和[修改](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/schedule/patch_schedule.html)使用 `{schedule: {...}}`，时间为毫秒；[详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/schedule/get_schedule.html)、[删除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/schedule/delete_schedule.html) |
| 表情表态 | `reaction_add/remove/users` | [官方文档](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html)：查询响应 users/cookie/is_end，limit 首次可设、最大 50 |
| 音频 | `audio_control`、`mic_on/off` | [控制](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/audio_control.html)、[上麦](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/put_mic.html)、[下麦](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/delete_mic.html)：需音频权限 |
| 论坛 | `threads`、`thread_info/create/delete` | [列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/get_threads_list.html)、[详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/get_thread.html)、[发表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/put_thread.html)、[删除](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/delete_thread.html)：私域；发表使用 PUT，format 1文本/2HTML/3Markdown/4JSON |
| 接口授权 | `api_permissions`、`api_permission_demand` | [查询](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/api_permissions/get_guild_api_permission.html)、[申请](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/api_permissions/post_api_permission_demand.html)：申请会发送授权链接，默认每频道每天 3 条 |

频道单条消息查询和历史列表本次仅找到[官方 SDK 文档](https://bot.q.qq.com/wiki/develop/pythonsdk/api/message/get_message.html)，没有据此推定当前开放范围或新增历史分页契约，因此未增加专用方法。已具备权限的调用方仍可使用视图的 `call()`。

## 机器人菜单、面板与互动

`manage.menu_get/menu_put` 已对应[全局菜单](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_menu.put.html)，仅 C2C；读 30 QPM、写 5 QPM。

`manage.panel_list/create/get/update/delete/target` 已对应[指令面板](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels.post.html)：c2c/group/channel/dm 四种 scope，只有前两者能指定关联用户或群。读 30 QPM、写 10 QPM、修改关联对象 60 QPM。

[互动事件](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/interaction_create.html)按原始类型分流：消息按钮（11）只走 AstrBot 的 `ButtonInteraction` 和原生 ACK；扩展订阅保留其他互动的原始字段，仅为快捷菜单（12）自动调用[应答接口](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/interactions_interaction_id.put.html)。

快捷菜单的自动和手动应答共用资格，重复调用抛 `QQOfficeDuplicateAck`；需要自定义 code 时关闭 `interaction_auto_ack`。明确拒绝释放资格，未知结果保留去重。

## 事件补丁与边界

- QQ 群加入、退出、申请事件的 `member_openid` 会归一到 `ev.member_openid`。
- 频道创建/变更/删除的 `d.id` 是频道 ID；子频道对应事件的 `d.id` 是子频道 ID。原始字段完整保存在 `ev.raw`，SDK 包装对象仍保留在 `ev.obj`。
- 频道用户归一为 `ev.user_id`；表态和撤回等目标消息归一为 `ev.message_id`。撤回从嵌套 `message` 读取频道、作者和消息 ID；网关最外层 ID 独立保留为 `payload_id`。
- 群事件下发 `union_group_openid` 时，可用它关联已绑定的第三方应用；调用群接口仍用 `group_openid`。普通消息的昵称和头像从宿主保留的 `author` 字段读取。
- 补丁同时覆盖已有 WS state 和 Webhook helper 缓存的 state；重复挂载不叠加，卸载恢复本插件拥有的处理器与 parser。
- 新增频道成员、普通频道消息/撤回、私信撤回、论坛、开放论坛、音频和音视频成员事件。频道扩展位按专属订阅者启用，`on_any` 不自动申请全部私域权限；首次订阅后需让 WS 重连或重载适配器，identify 才会携带新位。权限降级不剔除 AstrBot 已有的 1<<12、1<<25、1<<30。
- 事件位以[官方 Intents 总表](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html)为基线；[开放论坛](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html)和[音视频成员事件](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/audio_or_live_channel_member.html)另由独立页面与 SDK 核对。
- `GROUP_JOIN_REQUEST` 的 1<<24/1<<25 标注存在文档版本差异，目前保留既有处理方式；默认群成员事件配置会另外启用 1<<24。
- 不替换 AstrBot 已有普通消息 handler，不迁移其持久会话格式。频道私信主动发送请明确使用 `guild.dm_send(dm_guild_id, ...)`；`qq.send_rich(...)`（来自 `svc.for_event(event)`）可从当前事件识别频道/私信，避免误走 QQ 群/C2C。

## 调用示例

```python
async def list_group_members(qq, group_openid):
    cursor = ""
    while True:
        page = await qq.group.members(group_openid, cursor=cursor)
        for member in page["members"]:
            yield member
        cursor = page.get("next_cursor", "")
        if not cursor:
            break


async def remove_and_report(qq, group_openid, member_openids):
    result = await qq.group.remove_members(group_openid, member_openids)
    return result["remove_members_result"]


async def stream_reply(qq, user_openid, request_msg_id, first_text, remaining_text):
    first = await qq.c2c.stream_send(user_openid, first_text, msg_id=request_msg_id)
    return await qq.c2c.stream_send(
        user_openid, remaining_text, msg_id=request_msg_id,
        stream_msg_id=first["id"], index=1, input_state=10,
    )


async def reply_in_guild_dm(qq, dm_guild_id, message_id, content):
    return await qq.guild.dm_send(dm_guild_id, content, msg_id=message_id)
```

示例中的 `qq = service.instance(id)` 或 `qq = service.for_event(event)` 需先绑定；
根服务 `service` 只提供构建器、全局订阅、实例查询与状态，不直接调用接口。

## 服务门面（SDK v2）

其他插件通过原生注册表发现本插件并取得公开服务门面：

```python
meta = context.get_registered_star("astrbot_plugin_qqoffice_expand")
if meta and meta.activated and meta.star_cls is not None \
        and callable(getattr(meta.star_cls, "get_service", None)):
    service = meta.star_cls.get_service(api_version=2)   # 不兼容时抛 unsupported_version
    status = service.get_status()   # 同步本地快照：无网络、不 refresh 路由
```

- `get_status()`：`{api_version, instance_id, state, ready, reason, instances}`；
  `state` 为 initializing/ready/unavailable/closing/closed，根服务就绪与
  平台连接就绪分开（`instances` 快照只含安全字段，无 token/secret/config）。
- `capabilities()`：`{api_version: 2, features: [qq.instance, qq.events,
  qq.rich_message, qq.group, qq.c2c, qq.guild, qq.manage]}`，实现支持 ≠
  账号已获平台权限。
- `await wait_ready(timeout)`：成功返回状态快照，超时抛 `TimeoutError`，
  closing/closed 抛 `code="service_closed"` 的 RuntimeError。
- 委托入口：`instance(id)`、`for_event(event)`、`on(event_type, handler)`、
  `on_any(handler)`、`md/reference/md_image`、`ref_from_event(event)`；
  业务调用一律经绑定视图，门面不透传任意属性，无根级 send_rich/group。
- 生命周期：插件 terminate 开始即拒绝新业务（closing），清理后永久 closed；
  重载后新服务 `instance_id` 不同。旧入口 `star_cls.ready/status()/wait_ready()`
  （布尔）保留兼容。

## 验证

在安装了 AstrBot 和 `qq-botpy` 的 Python 3.12 环境中，从插件根目录逐个运行测试脚本。涉及 HTTP 的测试使用本机回环服务或内存中的响应，不需要机器人凭据。

```sh
set -e
for test in tests/*_test.py; do
    python -B "$test"
done
```
