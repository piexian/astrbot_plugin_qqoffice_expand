"""把本工作区的插件与测试消费方安装到隔离目录，并运行宿主管理器。"""

import asyncio
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import yaml

from host_fixture import HOST_ROOT, PROVIDER, PROVIDER_ID, ROOT, make_context

from astrbot import __version__
from astrbot.core import db_helper, sp
from astrbot.core.star.star_manager import PluginManager

CONSUMER = "service_consumer"
CONSUMER_ID = f"local/{CONSUMER}"


def install_plugins(store):
    provider = store / PROVIDER
    shutil.copytree(ROOT, provider, ignore=shutil.ignore_patterns(
        ".git", ".github", ".venv", "__pycache__", "*.pyc", "artifacts", "docs", "plan", "tests",
    ))
    version = str(yaml.safe_load((provider / "metadata.yaml").read_text(encoding="utf-8"))["version"])
    consumer = store / CONSUMER
    consumer.mkdir()
    for name in ("main.py", "service_protocol.py"):
        shutil.copyfile(ROOT / "tests/fixtures" / CONSUMER / name, consumer / name)
    set_dependency(consumer, f"=={version}")
    return version


def set_dependency(directory, requirement):
    manifest = {
        "name": CONSUMER, "author": "local", "version": "1.0.0", "desc": "原生服务回归消费方",
        "dependencies": {PROVIDER_ID: requirement},
    }
    (directory / "metadata.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")


@asynccontextmanager
async def plugin_manager(instances):
    context = make_context(SimpleNamespace(_inst_map=instances))
    manager = PluginManager(context, context.get_config())
    manager.reserved_plugin_path = str(HOST_ROOT / "empty-builtin-plugins")
    store = Path(manager.plugin_store_path)
    assert store == HOST_ROOT / "data/plugins"
    version = install_plugins(store)
    Path(manager.plugin_config_path).mkdir(exist_ok=True, parents=True)
    sys.path.insert(0, str(HOST_ROOT))
    print(f"AstrBot {__version__}: {PluginManager.__module__}, provider {version}", flush=True)
    try:
        await db_helper.initialize()
        yield manager, version
    finally:
        try:
            for name in (CONSUMER, PROVIDER):
                metadata = context.get_registered_star(name)
                if metadata and metadata.activated:
                    await manager.turn_off_plugin(name)
            await context.service._drain_components()
        finally:
            await sp.close()
            await db_helper.engine.dispose()
            sys.path.remove(str(HOST_ROOT))


async def expect_transition(consumer, expected):
    transition = await asyncio.wait_for(consumer.transitions.get(), 3)
    assert transition == expected, (transition, expected)
