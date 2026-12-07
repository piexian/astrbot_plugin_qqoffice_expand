"""错误标准化层：官方错误码 → 带排查建议（advice）的可捕获异常。

advice 依据官方错误码排查建议整理。
调用方按异常类型降级：QQOfficeNotSupported=场景不支持，
QQOfficeGatewayError=平台侧异常可重试，UploadDailyLimitExceeded=当日上传超限。
"""

from __future__ import annotations

import json as _json
import re as _re

__all__ = [
    "QQOfficeError",
    "QQOfficeAPIError",
    "QQOfficeNotSupported",
    "QQOfficeGatewayError",
    "UploadDailyLimitExceeded",
    "QQOfficeDuplicateAck",
    "QQOfficeRoutingError",
    "InstanceUnavailable",
    "InstanceIdentityChanged",
    "StaleSourceEvent",
    "TransportNotReady",
    "ERROR_ADVICE",
    "from_http_response",
    "from_exception",
    "extract_biz_code",
]

# 官方错误码 → 排查建议
ERROR_ADVICE: dict[int, str] = {
    11244: "token 失效（bizCode 11244）：已自动清 token 重试一次；若仍失败请检查 appId/secret 与机器人状态",
    22006: "消息类型与内容不匹配：检查 msg_type 与 content 是否对应",
    40034005: "被动回复 msg_id 已过期：请在收到消息后尽快回复，或改用主动消息",
    40034008: "markdown 参数有空值：确保所有 Markdown 模板参数都有值",
    40034009: "markdown 参数含换行符：移除模板参数中的换行符",
    40034010: "模板参数中不能含有 markdown 语法：参数使用纯文本",
    40034011: "无效的 markdown 内容：检查 Markdown 语法",
    40034024: "msg_id 无效或越权：检查 msg_id 是否正确、是否属于当前会话",
    40034025: "event_id 无效：检查 event_id 是否来自受支持事件（群侧 INTERACTION_CREATE/GROUP_ADD_ROBOT/GROUP_MSG_RECEIVE；C2C 侧 INTERACTION_CREATE/C2C_MSG_RECEIVE/FRIEND_ADD）",
    40034100: "主动消息配额超限：等待下一分钟后自动重试，或减少发送频率",
    40034101: "机器人非群成员：请先将机器人加入目标群聊",
    40007: "流式消息已下发前缀不可修改：replace 模式必须保留已发送内容前缀",
    40054007: "文本长度超限：使用 client.chunk_text() 分块发送",
    40054010: "不允许发送 URL：群文本中「字母/汉字.字母」易被误判为链接，可开启 dot_replace 配置或手动把点替换为下划线",
    40034026: "event_id 已过期：请在收到事件后尽快回复",
    40034027: "该事件不支持回复消息：确认事件类型是否支持回复",
    40034122: "召回消息已达区间上限：30 天 4 周期各 1 条",
    40034123: "该消息不支持召回",
    40034128: "被动回复时间或次数超限：改用主动消息",
    40062003: "撤回无权限：需机器人为群管理员或仅撤回自己的消息",
    40064004: "已超出消息撤回时限（2 分钟）",
    40064009: "群消息已被其他成员撤回，无需再次撤回",
    40064010: "群消息已被本机器人撤回，不能重复操作",
    40103012: "请群主为机器人打开“移除群成员”权限开关",
    40103011: "请在 WEB 管理端为机器人打开“移除群成员”开关",
    40184001: "用户与当前机器人无好友关系，无法查询用户资料",
    11253: "应用无接口访问权限：该接口仅白名单机器人可用，联系平台运营申请",
    40093001: "文件上传或分片转存失败：按 upload_config 的重试间隔与时限重试",
    40093002: "当日上传容量超限（每日累计 2G）：请明日再试或改用外链 URL",
    630001: "interaction 参数无效：检查请求参数",
    40035001: "素材图片格式不支持：扩展名与 Content-Type 需为 png/jpeg/gif/webp 且一致",
    40035002: "素材图片超过 10MB 上限：压缩或改用公网图片 URL",
    40035003: "素材上传任务不存在/已过期（prepare 后 4 小时内有效）/不属于当前机器人",
    40035006: "素材服务端内部错误（COS 处理失败）：稍后重试",
    40035007: "素材图片数量超上限（默认 100 张）：用 material_delete 释放配额",
    40035008: "素材图片不存在或已被删除",
    40035009: "素材图片已过期或被删除：qqbot-media:// 引用失效，重新上传",
    40035010: "qqbot-media:// 引用无效或不属于当前机器人：链接与机器人绑定，不可跨用",
    630002: "interaction 获取 appid 失败：检查 Authorization Header",
    630003: "appid 与 interaction_id 不匹配：确认使用了正确的 Bot Token",
    630004: "interaction 写入失败：稍后重试",
    630005: "interaction 读取失败：稍后重试",
    630006: "interaction 获取 header appid 失败：检查请求 Header",
    630007: "interaction 数据过大：减小请求体",
    630008: "interaction 预处理失败：检查请求参数",
    40030006: "指令面板不存在：确认 panel_id",
    40030008: "URL 格式错误：确认链接以 https:// 开头",
    40030009: "面板操作进行中：稍后重试（并发冲突）",
    40030011: "生效场景不合法：scope 仅支持 c2c/group/channel/dm",
    40030012: "生效范围不合法：target_type 仅支持 all/specific；channel/dm 仅支持 all",
    40030013: "超出数量限制：减少请求数量",
    40030014: "菜单类型不合法：type 仅支持 switch/send_message/link/menu",
    40030015: "面板元素类型不合法：type 仅支持 command/link",
    40030016: "必填字段缺失",
    40030017: "操作类型不合法：op 仅支持 add/del",
    40030018: "当前场景不支持此操作",
    40030020: "内容存在安全风险：修改菜单/面板内容后重试",
    40030021: "全局面板不支持该操作：改用 target_type=specific",
}

RATE_LIMITED_CODES = frozenset({429, 40034100})
TOKEN_EXPIRED_CODES = frozenset({11244})
_RETRYABLE_TEXT_CODES = RATE_LIMITED_CODES | TOKEN_EXPIRED_CODES
# 纯文本只认明确登记的终态码；其他已知码段用于 SDK 异常和结构化消息。
_CODE_RE = _re.compile(
    r'''(?:(?P<label>\b(?:biz)?code|错误码)["']?(?:\s*[:=：]\s*|\s+)["']?)?'''
    r"\b(?P<code>(?P<terminal>40064009|40064010|4010301[12]|40184001)|11244|11253|220\d\d|"
    r"4003\d{4}|4005\d{4}|4009300[12]|63000\d)\b", _re.IGNORECASE | _re.ASCII,
)

_UPLOAD_DAILY_LIMIT_CODE = 40093002

class QQOfficeError(Exception):
    """本插件全部异常的基类。"""

class QQOfficeAPIError(QQOfficeError):
    """官方接口返回的业务错误。"""

    def __init__(self, code: int, message: str, raw=None, advice: str | None = None):
        self.code = int(code)
        self.message = message
        self.raw = raw
        self.advice = advice or ERROR_ADVICE.get(self.code)
        text = f"[QQOffice {self.code}] {message}"
        if self.advice:
            text += f"（建议：{self.advice}）"
        super().__init__(text)

class QQOfficeDuplicateAck(QQOfficeError):
    """同一互动已经预留或应答，拒绝再次发送。"""


class QQOfficeNotSupported(QQOfficeError):
    """当前平台/场景不支持该能力，调用方应据此降级。"""

class QQOfficeGatewayError(QQOfficeError):
    """平台侧网关异常（HTML 错误页/5xx 文本响应），属可重试错误。code = HTTP 状态码。"""

    def __init__(self, status: int, trace_id: str | None = None, body_hint: str = ""):
        self.code = int(status)
        self.status = status
        self.trace_id = trace_id
        text = f"平台网关异常（HTTP {status}），稍后重试"
        if trace_id:
            text += f"，x-tps-trace-id={trace_id}（排障时提供给官方）"
        if body_hint:
            text += f"；响应片段：{body_hint}"
        super().__init__(text)

class QQOfficeRoutingError(QQOfficeError):
    """多实例路由失败基类：请求未进入 SDK 前被拒绝。

    InstanceUnavailable / InstanceIdentityChanged / StaleSourceEvent /
    TransportNotReady 分别对应实例消失、身份改绑、旧来源、传输未就绪。
    调用方按类型降级；路由错误不代表官方接口失败，不重试、不换实例重放。
    """


class InstanceUnavailable(QQOfficeRoutingError):
    """本体索引中已无该配置 ID 的运行实例（禁用/删除/加载中/非 QQ 官方适配器）。"""


class InstanceIdentityChanged(QQOfficeRoutingError):
    """同配置 ID 被改绑到另一机器人（AppID 或环境变化），旧视图不得转给新机器人。"""


class StaleSourceEvent(QQOfficeRoutingError):
    """事件或操作上下文属于旧运行代次（重载/替换前的 client / generation）。"""


class TransportNotReady(QQOfficeRoutingError):
    """当前实例尚无可用的 botpy HTTP（API 未挂载或 token 为 None），不能进入 SDK 请求。"""


class UploadDailyLimitExceeded(QQOfficeAPIError):
    """当日上传容量超限（40093002）。"""

def extract_biz_code(text: str, *, terminal_only: bool = False, labelled_only: bool = False) -> int | None:
    """优先取文本中标为 code 的业务码，避免把其他数字当作明确拒绝。"""
    fallback = None
    for match in _CODE_RE.finditer(text or ""):
        if terminal_only and not match["terminal"]:
            continue
        code = int(match["code"])
        if match["label"]:
            return code
        if not labelled_only and fallback is None:
            fallback = code
    return fallback

def from_http_response(status: int, body, headers=None) -> QQOfficeAPIError | QQOfficeGatewayError | None:
    """把一次非 2xx 的 HTTP 响应归一为标准异常；2xx 正常响应返回 None。

    body 可以是已解析的 JSON（dict/list）或原始文本。
    """
    headers = headers or {}
    trace_id = headers.get("x-tps-trace-id") if hasattr(headers, "get") else None
    gateway = status == 429 or status >= 500

    if 200 <= status < 300 and isinstance(body, (dict, list, type(None))):
        # 鉴权等调用会直接传入成功响应；正数业务 code 仍按错误处理。
        if not isinstance(body, dict) or not isinstance(body.get("code"), int) or body["code"] <= 0:
            return None

    # 网关/CDN 会返回 HTML 错误页，按 JSON 解析会崩
    message = ""
    if isinstance(body, str):
        stripped = body.strip()
        if stripped.startswith("<") or "text/html" in str(headers.get("content-type", "")).lower():
            hint = _re.sub(r"\s+", " ", stripped[:120])
            return QQOfficeGatewayError(status, trace_id, hint)
        try:
            decoded = _json.loads(stripped)
        except ValueError:
            decoded = stripped
        if isinstance(decoded, dict):
            body = decoded
        else:
            message = stripped[:200]
            if isinstance(decoded, str) and decoded.lstrip().startswith("<"):
                return QQOfficeGatewayError(status, trace_id, decoded[:120])
            if isinstance(decoded, str) or type(decoded) is int:
                code = extract_biz_code(str(decoded), terminal_only=True, labelled_only=gateway)
                if code is not None:
                    return _build(status, code, message, body)

    if isinstance(body, dict):
        code = body.get("code")
        message = str(body.get("message") or body.get("msg") or "")
        if code is not None:
            return _build(status, int(code), message, body)
        # 部分接口错误体只有 message
        embedded = extract_biz_code(message, labelled_only=gateway)
        if embedded is not None and not (gateway and embedded in _RETRYABLE_TEXT_CODES):
            return _build(status, embedded, message, body)

    if gateway:
        return QQOfficeGatewayError(status, trace_id, message[:120])
    return QQOfficeAPIError(status, message or f"HTTP {status}", raw=body)

def _build(status: int, code: int, message: str, raw) -> QQOfficeAPIError | QQOfficeGatewayError:
    if code == _UPLOAD_DAILY_LIMIT_CODE:
        return UploadDailyLimitExceeded(code, message or "当日上传容量超限", raw=raw)
    if status == 429 or code in RATE_LIMITED_CODES:
        return QQOfficeAPIError(code or 429, message or "触发频控", raw=raw)
    return QQOfficeAPIError(code or status, message or f"HTTP {status}", raw=raw)

def from_exception(exc: Exception) -> QQOfficeAPIError | QQOfficeGatewayError | None:
    """把 botpy/底层库抛出的异常归一为标准异常；非目标异常返回 None。

    botpy 非 2xx 时抛 RuntimeError 子类（ServerError/ForbiddenError/...），
    异常文本携带官方错误码，按类名 + 文本反解。
    """
    if isinstance(exc, QQOfficeError):
        return exc
    text = str(exc)
    # botpy.errors 均为 RuntimeError 子类，按类名映射状态码（不 isinstance，避免 core 依赖 botpy）
    cls = type(exc).__name__
    status_map = {
        "AuthenticationFailedError": 401,
        "ForbiddenError": 403,
        "NotFoundError": 404,
        "MethodNotAllowedError": 405,
        "ServerError": 500,
    }
    status = status_map.get(cls)
    if "text/html" in text.lower() or text.lstrip().startswith("<"):
        return QQOfficeGatewayError(status or 502, None, text[:120])
    code = extract_biz_code(text)
    if code in _RETRYABLE_TEXT_CODES:
        code = extract_biz_code(text, labelled_only=True)
        if code is None and status == 500:
            return QQOfficeGatewayError(status, None, text[:120])
    if code is not None or status is not None:
        return _build(status or 500, code or 0, text, exc)
    return None
