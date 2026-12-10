"""在导入 AstrBot 前隔离数据目录，为每个独立测试进程创建真实 Context。"""

import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory

_RUNTIME = TemporaryDirectory(prefix="qqoffice-host-")
HOST_ROOT = Path(_RUNTIME.name)
os.environ["ASTRBOT_ROOT"] = str(HOST_ROOT)

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = "astrbot_plugin_qqoffice_expand"
PROVIDER_ID = f"piexian/{PROVIDER}"
SERVICES = ("qq-office", "qq-group", "qq-c2c", "qq-guild", "qq-manage")


def make_context(platform_manager):
    from astrbot.api.star import Context
    from astrbot.core import astrbot_config, db_helper

    return Context(
        event_queue=asyncio.Queue(), config=astrbot_config, db=db_helper,
        provider_manager=None, platform_manager=platform_manager, conversation_manager=None,
        message_history_manager=None, persona_manager=None, astrbot_config_mgr=None,
        knowledge_base_manager=None, cron_manager=None,
    )


async def initialize_main(plugin):
    """底层装配测试单独构造 Main，但仍在真实的注册作用域内初始化。"""
    from astrbot.core.star.star import StarMetadata
    from astrbot.core.utils.plugin_scope import plugin_scope

    owner = StarMetadata(author="piexian", name=PROVIDER)
    with plugin_scope(owner.plugin_id), plugin.context.service._lifecycle(owner):
        await plugin.initialize()
    return owner
