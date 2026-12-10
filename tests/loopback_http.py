"""让真实 botpy 保留 URL、鉴权和解码流程，只把 TCP 目的地换成回环服务器。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiohttp import ClientSession
from botpy.http import BotHttp
from yarl import URL


class LoopbackHTTP(BotHttp):
    def __init__(self, server, *, app_id="local", token="local", is_sandbox=False):
        super().__init__(timeout=3, is_sandbox=is_sandbox)
        self._session = ClientSession()
        self._token = SimpleNamespace(app_id=app_id, check_token=AsyncMock(), get_string=lambda: token)
        self.urls = []
        send = self._session.request

        def send_to_loopback(method, url, **kwargs):
            self.urls.append(str(url))
            return send(method, server.make_url(URL(url).relative()), **kwargs)

        self._session.request = send_to_loopback
