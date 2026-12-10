"""检查插件运行时的日志器是否从 AstrBot 公共 API 导入。"""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGGER_NAMES = {"logger", "_logger", "Logger", "getLogger", "get_logger", "LogManager"}
LOG_SOURCES = LOGGER_NAMES | {"logging", "loguru", "structlog", "logbook", "aiologger", "logzero"}


def invalid_logger_sources(tree):
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            prefix = "." * node.level + (f"{node.module}." if node.module else "")
        elif isinstance(node, ast.Import):
            prefix = ""
        else:
            continue

        for alias in node.names:
            if prefix == "astrbot.api." and alias.name == "logger" and alias.asname is None:
                continue
            source = (prefix + alias.name).lstrip(".")
            parts = source.split(".")
            if (
                LOG_SOURCES.intersection(parts)
                or alias.asname in {"logger", "_logger"}
                or parts[:3] == ["astrbot", "core", "log"]
                or alias.name == "*"
            ):
                yield alias.lineno, ast.unparse(node)
            else:
                imported.add(alias.asname or alias.name.partition(".")[0])

    # 只检查导入名称上的属性，不把 self.logger 等实例属性当作导入来源。
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or node.attr not in LOGGER_NAMES or not isinstance(node.ctx, ast.Load):
            continue
        owner = node.value
        while isinstance(owner, ast.Attribute):
            owner = owner.value
        if isinstance(owner, ast.Name) and owner.id in imported:
            yield node.lineno, ast.unparse(node)


class LoggerImportTests(unittest.TestCase):
    def test_runtime_logger_imports(self):
        errors = []
        for pattern in ("*.py", "core/**/*.py", "api/**/*.py"):
            for path in sorted(ROOT.glob(pattern)):
                relative = path.relative_to(ROOT)
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(relative))
                errors.extend(f"{relative}:{line}: {source}" for line, source in invalid_logger_sources(tree))
        if errors:
            self.fail("日志器必须通过 from astrbot.api import logger 导入：\n" + "\n".join(errors))


if __name__ == "__main__":
    unittest.main()
