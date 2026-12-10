# 官机扩展（astrbot_plugin_qqoffice_expand）

为 AstrBot 的 QQ 官方机器人适配器补充官方 API 与扩展事件，**供其他插件调用**。普通消息收发仍由 AstrBot 负责；本插件提供按实例路由的调用入口、频控与配额、扩展事件订阅和统一的错误处理，支持任意数量的适配器实例同时运行。

- [功能](#功能)
- [环境要求](#环境要求)
- [安装](#安装)
- [接入（供其他插件）](#接入供其他插件)
- [配置](#配置)
- [运行机制](#运行机制)
- [已知限制](#已知限制)
- [诊断与联调](#诊断与联调)
- [项目结构](#项目结构)

全部接口与调用示例见 [docs/API_COVERAGE.md](docs/API_COVERAGE.md)，多实例设计见 [docs/MULTI_INSTANCE_DESIGN.md](docs/MULTI_INSTANCE_DESIGN.md)，版本变化见 [CHANGELOG.md](CHANGELOG.md)。

## 功能

| 类别 | 内容 |
| --- | --- |
| 多实例路由 | 主动调用按 AstrBot 配置实例 ID 绑定，事件回复使用原事件的来源；同 AppID、同环境的实例共享配额与去重，不同机器人隔离 |
| 群管理 | 成员列表与详情、批量移除、黑名单、撤回、禁言、入群审批、自动审批策略、群信息与机器人状态 |
| 单聊 | 好友资料查询、独立流式分片、撤回、全参数发送、输入中状态、互动召回、富媒体上传 |
| 上传 | 群聊/单聊富媒体上传；分片预上传、分片确认与合并 |
| 频道 | 频道与子频道、成员、身份组、权限、禁言、消息与私信、公告、精华、日程、表情表态、音频、论坛、接口授权 |
| 管理 | 自定义菜单、指令面板、互动应答 |
| 富消息 | `send_rich`：Markdown 和引用回复；上传与发送在同一操作上下文内完成 |
| 通用调用 | `call()` 访问任意官方端点：端点频控、主动消息配额、被动回复窗口与自动降级、token/频控自动重试、网关错误页识别、错误码排查建议 |
| 扩展事件 | 可订阅全部实例或指定实例，回调收到含来源的事件字典；仅快捷菜单由扩展在 3 秒内自动应答 |
| 引用索引 | REFIDX 按机器人身份持久化，全局容量上限 |
| 诊断 | `/qqoffice_status` 查看实例、身份、挂载、订阅、频控与事件处理状态 |

## 环境要求

| 依赖 | 版本 | 说明 |
| --- | --- | --- |
| Python | >= 3.12 | 与 AstrBot 基线一致 |
| AstrBot | >= 4.30.4 | 1.0.0 起通过宿主的插件间服务调用 |
| botpy | 1.2.1 | AstrBot 自带，无需单独安装 |

仅支持 QQ 官方机器人适配器：`qq_official`（WebSocket）与 `qq_official_webhook`（Webhook），实例数量不限。

消息按钮由 AstrBot 的 `Button`、`ActionRow` 和 `@filter.button_action` 处理。旧宿主没有原生按钮时，本扩展不提供替代实现。

## 安装

在 AstrBot 插件页右下角点击加号，选择从链接安装：`https://github.com/piexian/astrbot_plugin_qqoffice_expand`。安装后无需重启 AstrBot。

### intents 与适配器重载

- 扩展事件需要的 intents 位只能随 WebSocket identify 下发。插件在适配器实例化时自动注入，新建或重载的适配器会直接带上。
- 已建立的 WebSocket 会话缺少所需位时，在管理面板重载对应适配器即可；Webhook 不受影响。
- 运行中首次订阅频道类事件，或修改 `enable_group_member_events` 后，也需要重载一次适配器。不指定事件类型的订阅不会自动申请全部权限。
- 未在 QQ 开放平台开通对应权限、identify 被网关 4013/4014 拒绝时，插件会按实例剔除扩展位保住基础连接并记录日志，其他实例不受影响；开通权限后重载适配器即可。
- `/qqoffice_status` 中的 `verdict` 显示每个实例会话实际携带的 intents。

## 接入（供其他插件）

### 获取服务

提供方插件 ID 是 `piexian/astrbot_plugin_qqoffice_expand`。以下五个服务均通过 AstrBot 的 `context.service` 获取；公开方法都是异步方法。

| 服务 ID | 用途 |
| --- | --- |
| `qq-office` | 绑定实例、查询状态、订阅事件、构建与发送富消息、调用 QQ 端点 |
| `qq-group` | 群消息、上传、成员与群管理 |
| `qq-c2c` | 单聊消息、流式分片、好友资料、上传与输入状态 |
| `qq-guild` | 频道、子频道与频道私信 |
| `qq-manage` | 机器人信息、菜单、指令面板、素材与互动应答 |

临时调用用 `await context.service.require(提供方插件 ID, 服务 ID)`；默认最多等 5 秒，`timeout=0` 立即尝试。提供方未启用或重载后旧句柄失效时，获取或调用句柄可能抛出 `astrbot.api.star.ServiceUnavailableError`。下一次调用重新获取句柄。常驻组件用 `@requires_services` 声明依赖，并在 `initialize()` 中用 `context.service.attach(组件)` 挂载，不必监听插件加载广播。

只有离开本扩展就不能工作的消费插件，才在**消费方**的 `metadata.yaml` 中声明必需依赖：

```yaml
dependencies:
  piexian/astrbot_plugin_qqoffice_expand: ">=1,<2"
```

同一插件还能在其他平台工作时，不要声明这项必需依赖；只在 QQ 功能里获取服务，缺少服务时继续使用宿主能力。

### 主动调用与事件回复

主动调用先选 AstrBot 的平台配置 ID。`root.bind_instance()` 返回绑定字典；四个业务服务的方法都把这个 `binding` 作为第一个参数。没有默认机器人。

```python
from astrbot.api.star import Context

PROVIDER = "piexian/astrbot_plugin_qqoffice_expand"


async def group_info(ctx: Context, platform_id: str, group_openid: str) -> dict:
    root = await ctx.service.require(PROVIDER, "qq-office")
    group = await ctx.service.require(PROVIDER, "qq-group")
    binding = await root.bind_instance(platform_id)
    return await group.info(binding, group_openid)
```

实例必须已经加载。同一配置 ID 和机器人身份的适配器重载后，主动绑定可以继续使用；改绑 AppID 或切换环境后需要重新绑定。服务已经发布不等于 QQ 传输已经就绪，平台状态可通过 `/qqoffice_status` 查看。

回复原生 QQ 消息时，原样传入 `event.get_extra("qqoffice_source")`；扩展事件回调则使用 `event["source"]`。不要传入 `AstrMessageEvent` 本身，也不要用平台 ID 重建旧事件的来源。下面的指令在其他平台或扩展不可用时仍能用文本回复：

```python
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import ServiceUnavailableError, Star


class CheckIn(Star):
    @filter.command("签到")
    async def check_in(self, event: AstrMessageEvent):
        source = event.get_extra("qqoffice_source")
        if source is not None:
            try:
                root = await self.context.service.require(
                    "piexian/astrbot_plugin_qqoffice_expand", "qq-office", timeout=0
                )
                markdown = await root.md("**签到成功**")
                await root.send_rich(source, markdown=markdown)
                return
            except ServiceUnavailableError:
                pass
        yield event.plain_result("签到成功")
```

来源保留消息目标和可用的 `msg_id`（含频道消息）。只有 `GROUP_ADD_ROBOT`、`GROUP_MSG_RECEIVE`、`INTERACTION_CREATE`、`C2C_MSG_RECEIVE`、`FRIEND_ADD` 才可能按场景推断 `event_id`。其他事件没有被动回复凭据时按主动消息计费；旧代次事件不能转发到新实例。

扩展最多保留最近 8192 份事件来源。来源被淘汰、提供方被重载或适配器被替换后，应丢弃旧引用；不要取当前实例重新发送原来的回复。

群和单聊的图文卡片、群 @全体标签见[图文卡片与群提醒](docs/API_COVERAGE.md#图文卡片与群提醒)。消息按钮仍用 AstrBot 的 `Button`、`ActionRow` 和 `@filter.button_action`；本体负责按钮 ACK 和回复，不能把点击 ID 当成被动 `msg_id`。

### 订阅扩展事件

消费插件发布自己的回调服务，实现 `async on_event(event: dict)`。在常驻组件的 `on_services_ready()` 中调用 `await root.subscribe(plugin_id, service_id, event_type=None, binding=None)`，传入**消费方**的插件 ID 和回调服务 ID。省略 `event_type` 接收所有已启用类型，省略 `binding` 接收所有实例；指定实例时传入主动绑定字典。

`subscribe()` 返回订阅 ID；主动停止时调用 `await root.unsubscribe(订阅 ID)`。提供方重载后在就绪钩子里重新订阅。见[可直接使用的订阅示例](docs/API_COVERAGE.md#订阅扩展事件)。

### 从 0.4.0 升级

1.0.0 移除了 `get_service()`。先升级 AstrBot，再将扩展与支持原生协议的消费插件配套升级。如果需要回退，请恢复此前实际配合使用的版本。RG2 1.4.0 请求 SDK v1，而扩展 0.4.0 只提供 v2，这两个版本不能配套使用。

| 0.4.0 写法（已移除） | 1.x 替代方式 |
| --- | --- |
| `get_registered_star()` → `get_service(2)`、读取门面状态属性 | 临时调用用 `require()`，常驻组件用 `attach()`；不从服务句柄读取属性 |
| `service.instance(id)`、`view.group` 等属性 | `await root.bind_instance(id)` 得到字典，单独获取业务服务，例如 `await group.info(binding, group_openid)` |
| `for_event(event)`、`ev.source`、`ev.raw` | 原生消息从 `qqoffice_source` 取来源；扩展事件从字典读取 `event["source"]`、`event["raw"]` |
| `on` / `on_any` 传函数、调用返回的解绑闭包 | 发布异步回调服务，以插件 ID 和服务 ID 订阅，以订阅 ID 解绑 |
| 同步 `md` / `reference` / `md_image` | 对根服务的构建方法使用 `await`，把返回的字典或字符串传给发送方法 |
| 传 `bytes`、文件对象或后台任务句柄 | 媒体传 URL、路径或 base64 字符串；持续输入状态用任务 ID 管理 |

持续输入状态使用 `await c2c.input_notify(binding, openid, keepalive=True, owner_plugin_id=self.plugin_id)`。所有者必须已启用并完成初始化；用返回的 `task_id` 调用 `await root.input_status(task_id)` 或 `await root.cancel_input(task_id)`。所有者或扩展卸载时会停止续发。

### 异常

服务不可用时会抛出宿主的 `ServiceUnavailableError`。参数不符合服务契约时会抛出 `TypeError` 或 `ValueError`；路由和 QQ 接口错误如下：

| 异常 | 含义 | 建议 |
| --- | --- | --- |
| `InstanceUnavailable` | 实例被禁用、删除或尚未加载 | 不重试，降级处理 |
| `InstanceIdentityChanged` | 同一 ID 已改绑其他 AppID | 确认目标后重新调用 `await root.bind_instance(id)` |
| `StaleSourceEvent` | 事件或操作属于已重载的旧代次 | 丢弃，不要重放 |
| `TransportNotReady` | 实例已加载但尚无可用 HTTP（如未登录） | 稍后再试 |
| `QQOfficeDuplicateAck` | 同一互动已应答或正在应答 | 不要重复应答 |
| `QQOfficeAPIError` | 官方接口返回业务错误，`code` 为错误码，`advice` 为排查建议 | 按 `code` 处理 |
| `QQOfficeGatewayError` | 平台网关错误页或 5xx；写操作结果未知，插件不自动重发 | 自行判断是否重试 |
| `QQOfficeNotSupported` | 当前场景不支持该能力，或参数不合法 | 降级或修正参数 |

前四项是路由错误：请求尚未进入 botpy，扩展不会换实例重放。服务不可用可以降级；QQ 明确返回的业务错误应按其 `code` 处理。

## 配置

**频控与回复**

| 配置项 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `certified_bot` | bool | false | 全局默认认证限额：群聊认证 60/分钟、未认证 30/分钟；C2C 认证 10/秒、未认证 5/秒且 30/分钟 |
| `certified_bots` | template_list | [] | 按 AppID 覆盖认证限额（每条 appid + certified）；未列出的用全局默认 |
| `developer_admin_groups` | template_list | [] | 开发者是群主或管理员的 `appid` + `group_openid`，不看机器人认证或机器人自身角色 |
| `auto_degrade_proactive` | bool | true | 普通同场景回复超窗或超次时改发主动消息；群来源私回、来源未知的私信和流式首片除外 |
| `dot_replace` | bool | false | 群聊文本点号替换，规避 40054010 误拦 |
| `retry_max` | int | 3 | 频控自动等待重试上限；401/11244 的 token 重试固定 1 次 |

**事件与应答**

| 配置项 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `interaction_auto_ack` | bool | true | 仅快捷菜单（type=12）自动应答 code=0；需要手动应答时关闭 |
| `interaction_ack_concurrency` | int | 128 | 同时进行的自动应答上限，超出时跳过并计数 |
| `event_handler_concurrency` | int | 16 | 同时运行的订阅回调上限，自动应答不占此名额 |
| `event_queue_size` | int | 1024 | 等待执行的回调上限，满时拒绝新增并计数 |
| `event_handler_timeout` | float | 0 | 单个异步回调的超时秒数，0 表示不限时；超时取消回调并计数 |
| `enable_group_member_events` | bool | true | 订阅群成员进出事件（intent 1<<24）；修改后需重载适配器 |

**引用索引**

| 配置项 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `ref_ttl_days` | int | 7 | 引用索引本地保留天数；0 表示不落盘 |
| `ref_max_entries` | int | 50000 | 全插件容量上限，不随实例数增长 |

域名与沙箱环境跟随各适配器自身配置（Webhook 的 `is_sandbox`），插件不提供全局开关。

## 运行机制

### 机器人身份与多实例

- 每个 AstrBot 平台配置 ID 绑定一个机器人身份（AppID + 生产/沙箱）。同一身份的多个实例共享主动配额、被动回复计数、互动去重和引用缓存，合并计算；不同身份完全隔离。生产环境新旧域名别名不算不同身份。
- 实例重载或重连不会清零未过期的用量；实例被删除或禁用后，新请求立即被拒绝。
- 请求在限流等待后、每次重试前都会核验实例与代次，写操作不会重放到其他机器人或新代次。

### 被动回复与 msg_seq

- 群聊和单聊都从原消息发送时间起算 60 分钟。每条群消息默认可回复 5 次；仅当机器人开发者是该群群主或管理员时，才把 AppID 和群 OpenID 加入 `developer_admin_groups`，启用 50 次。单聊来源始终为 4 次。
- 用群消息 `msg_id` 调用 `await c2c.send(binding, 原发送者, 内容, msg_id=...)`，与原群回复共用次数和 `msg_seq`。原发送者须是机器人好友，由 QQ 校验；私回失败不改发主动私信，也不支持用群消息开单聊流。
- 事件来源字典保留原消息来源；主动绑定可查到同一机器人已经观察的来源。仅传未观察到或已清理的 `msg_id` 时，按目标会话从首次调用估算额度，不推断作者和跨场景关系，原时效与归属由 QQ 校验。来源不明的私信不自动降级。
- 同一来源的自动 `msg_seq` 从随机基数递增，同身份实例共享。
- 发送明确失败时只退回额度，不回收序号；频控重试沿用原序号。显式传入的 `msg_seq` 原样使用并推进上界。
- 流式发送未传 `msg_seq` 时，首片按回复键分配，续片自动沿用首片序号。

### 互动应答

- 快捷菜单的自动与手动应答共用 `(机器人身份, interaction_id)` 资格，同一互动只能应答一次，重复调用抛 `QQOfficeDuplicateAck`。
- 快捷菜单（type=12）默认由扩展自动应答。需要自定义 code 时关闭 `interaction_auto_ack`，在订阅者中调用 `await manage.interaction_ack(binding, interaction_id, ...)`。消息按钮（type=11）只走 AstrBot 原生回调；其余互动只分发，不自动应答。
- 官方明确拒绝时释放资格，可以重新应答；网络结果未知时保留去重，不会重复应答。

### 事件处理

- 每个回调在独立 Task 中运行，沿用投递事件时的上下文；同时运行数受 `event_handler_concurrency` 限制，超出的进入有界队列。
- 回调服务只接收可序列化的事件字典。`on_event()` 是异步方法，应正常传播取消；阻塞事件循环的代码无法被超时中断。
- `/qqoffice_status` 显示运行中、排队、丢弃、超时的回调数，以及在途和被跳过的自动应答数。队列溢出的告警日志每 60 秒最多一次。

### token 刷新与热重载

- 同一 botpy Token 对象的过期刷新与 401 后的强制刷新会合并为一次；刷新完成后才到达的 401 不会再次触发刷新。不同适配器的 Token 互不合并。
- 响应捕获与 Token 补丁在插件重载间共享，按引用计数恢复；卸载时等待已在进行的刷新结束。
- 宿主在卸载时先撤销服务句柄，扩展再清理自己拥有的补丁和任务。如果清理被取消或失败，后续 `terminate()` 会继续清理。

### 媒体来源

- 服务间传递媒体只用 JSON 数据；群和单聊可用 HTTP(S) URL、宿主可读的本地路径或 base64/data URI。内存中的二进制先编码，不传 `bytes`、`Path`、文件对象或消息组件。
- URL 只交给 QQ 文件接口，由官方服务器拉取，插件不在本机下载，因此不做地址校验；`ftp://`、`file://` 等其他协议会被拒绝。
- 本地文件与 base64 在本机读取后上传，相同内容按机器人身份缓存 `file_info`。频道与频道私信的 `send_rich` 只支持图片 URL。

## 已知限制

- 已进入 botpy 的在途 HTTP 请求，无法在实例被禁用的瞬间取消。
- 旧版本生成的无身份引用索引文件不会自动归属到任何机器人，也不会被删除；新记录写入独立的 v2 文件。
- 多实例路由依赖 AstrBot 平台管理器的 `_inst_map`；如果宿主缺少这个映射，扩展会拒绝路由请求。

## 诊断与联调

向机器人发送指令：

```
/qqoffice_status
```

可以查看实例列表、机器人身份、补丁挂载、intents、订阅、频控以及事件处理状态。

以下是连接真实 QQ 后的联调步骤和预期结果。CI 只运行离线自测。

| # | 能力 | 步骤 | 预期 |
| --- | --- | --- | --- |
| 1 | 实例路由 | 分别绑定两个平台 ID，再调用 `await group.info(binding, group_openid)` | 各自返回对应机器人视角的群信息 |
| 2 | 事件来源 | 双实例各点一次快捷菜单 | 回调收到两个事件，`event["source"]["platform_id"]` 不同，各自应答 |
| 3 | 禁用实例 | 在面板禁用一台后立即调用 | 立即抛 `InstanceUnavailable`，其他实例正常 |
| 4 | 同 ID 重载 | 重载适配器后用旧的长期绑定调用 | 正常跟随；旧事件抛 `StaleSourceEvent` |
| 5 | 改绑 AppID | 同一 ID 改 AppID 后用旧绑定调用 | 抛 `InstanceIdentityChanged` |
| 6 | 配额共享 | 同 AppID 的两个实例对同一条普通群消息交替群回和私回原发送者 | 共用 5 次；第 6 次私回报错，不改发主动私信 |
| 7 | 富消息 | `send_rich` 发送 Markdown | 群内渲染正常 |
| 8 | 引用回复 | 用已记录的 REFIDX 调用 `await root.reference(ref_idx)`，将结果作为 `reference` 发送 | 引用气泡正常，按身份隔离 |
| 9 | 沙箱 | Webhook 配置 `is_sandbox` | 该实例身份为 sandbox，与生产实例配额分开 |
| 10 | intents 拒断 | 未开通权限时订阅成员事件 | 仅该实例降级保连，其他实例不受影响 |

## 项目结构

- `service_protocol.py`：五个服务的公开契约和方法签名。
- `main.py`：插件入口、服务装配与诊断指令。
- `api/`：群、单聊、频道和管理接口。
- `core/`：实例路由、事件补丁、频控、配额、引用与媒体处理。
- `tests/`：逐脚本运行的离线回归。

__如果这个插件对你有帮助，请给个 ⭐ Star 支持一下！__
