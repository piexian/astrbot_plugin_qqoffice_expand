"""把四域契约的公开方法委托给绑定后的命名操作。"""

from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import iscoroutinefunction, signature

from ..service_protocol import (
    QQC2CProtocol,
    QQGroupProtocol,
    QQGuildProtocol,
    QQManageProtocol,
)

_Response = dict | list | str
_Dispatch = Callable[[dict, str, list, dict], Awaitable[_Response]]
_Method = Callable[..., Awaitable[_Response]]


def _validate_media_source(source: object) -> None:
    if isinstance(source, str):
        return
    if isinstance(source, list) and all(isinstance(item, str) for item in source):
        return
    raise TypeError("source 必须是字符串或字符串列表")


def _delegate(declaration: _Method, name: str, dispatch: _Dispatch) -> _Method:
    public_signature = signature(declaration)

    @wraps(declaration)
    async def call(self, binding: dict, *args, **kwargs) -> _Response:
        supplied = public_signature.bind(self, binding, *args, **kwargs).arguments
        if "source" in supplied:
            _validate_media_source(supplied["source"])
        return await dispatch(binding, name, list(args), kwargs)

    return call


def _registration(
    contract: type, domain: str, dispatch: _Dispatch
) -> tuple[type, object]:
    methods = {
        name: _delegate(declaration, f"{domain}.{name}", dispatch)
        for name, declaration in vars(contract).items()
        if not name.startswith("_") and iscoroutinefunction(declaration)
    }
    implementation = type(f"{contract.__name__}Impl", (contract,), methods)
    return contract, implementation()


def domain_registrations(dispatch: _Dispatch) -> tuple[tuple[type, object], ...]:
    """返回可一起传给 ctx.service.provide 的四个注册项。"""
    return (
        _registration(QQGroupProtocol, "group", dispatch),
        _registration(QQC2CProtocol, "c2c", dispatch),
        _registration(QQGuildProtocol, "guild", dispatch),
        _registration(QQManageProtocol, "manage", dispatch),
    )
