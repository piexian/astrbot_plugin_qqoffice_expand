"""用共享 ContextVar 观察 SDK 响应，兼容插件重载和并发请求。"""

from contextlib import contextmanager
from contextvars import ContextVar

from .errors import from_http_response

_STATE_ATTR = "_qqoffice_response_capture"


def _state(http_module):
    state = getattr(http_module, _STATE_ATTR, None)
    if state is None:
        state = {
            "current": ContextVar("qqoffice_http_status", default=None),
            "users": 0,
            "installed": None,
            "previous": None,
        }
        setattr(http_module, _STATE_ATTR, state)
    return state


@contextmanager
def capture_response_status(http_module):
    original = getattr(http_module, "_handle_response", None)
    if original is None:
        yield {}
        return
    state = _state(http_module)
    installed = state["installed"]
    if state["users"] == 0 or not getattr(installed, "_qqoffice_success_body", False):
        # 升级仍在使用的旧观察器时保留其前驱，让最后退出的调用正确还原。
        if original is installed:
            original = state["previous"]
        current = state["current"]

        async def observed(response):
            captured = current.get()
            return_body = (
                captured is not None and captured.get("return_success_body") and 200 <= response.status < 300
            )
            try:
                result = await original(response)
            except Exception as exc:
                if captured is not None:
                    captured["status"] = response.status
                    captured["headers"] = response.headers
                sdk_error = type(exc).__module__ == "botpy.errors"
                accepted = getattr(http_module, "HTTP_OK_STATUS", (response.status,))
                missing_message = isinstance(exc, KeyError) and exc.args == ("message",)
                if return_body and response.status not in accepted and (sdk_error or missing_message):
                    # botpy 会把不在其成功状态列表里的 2xx 当作错误响应。
                    return await response.read()
                if (
                    captured is not None
                    and sdk_error
                    and response.status >= 400
                ):
                    captured["body"] = await response.text()
                    captured["error"] = from_http_response(
                        response.status, captured["body"], response.headers
                    )
                raise
            if captured is not None:
                captured["status"] = response.status
                if return_body:
                    # SDK 的字符串可能是原文，也可能是已解码的 JSON 标量。
                    captured["headers"] = response.headers
                    return await response.read()
            return result

        observed._qqoffice_success_body = True
        state["previous"] = original
        state["installed"] = observed
        http_module._handle_response = observed
    state["users"] += 1
    captured = {}
    token = state["current"].set(captured)
    try:
        yield captured
    finally:
        state["current"].reset(token)
        state["users"] -= 1
        if state["users"] == 0:
            if http_module._handle_response is state["installed"]:
                http_module._handle_response = state["previous"]
            state["installed"] = state["previous"] = None
