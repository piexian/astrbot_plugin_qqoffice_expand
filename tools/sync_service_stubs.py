"""从运行时服务契约更新类型存根；--check 仅检查签名和文档字符串。"""

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def contracts():
    for module in ("service_protocol.py", "office_protocol.py"):
        source = (ROOT / module).read_text(encoding="utf-8")
        for cls in ast.parse(source).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            for dec in cls.decorator_list:
                if isinstance(dec, ast.Call) and ast.unparse(dec.func) == "service_contract":
                    service_id = ast.literal_eval(dec.args[0])
                    declaration = ast.get_source_segment(source, cls)
                    yield service_id, f"from typing import Protocol\n\n\n{declaration}\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="检查存根，不写文件")
    args = parser.parse_args()
    paths = set()
    failed = False
    for service_id, expected in contracts():
        path = ROOT / "contract" / service_id / "__init__.pyi"
        paths.add(path)
        if path.is_file() and ast.dump(ast.parse(path.read_text(encoding="utf-8"))) == ast.dump(ast.parse(expected)):
            continue
        if args.check:
            print(f"存根与运行时契约不一致：{path.relative_to(ROOT)}", file=sys.stderr)
            failed = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
    for obsolete in sorted(set((ROOT / "contract").glob("*/__init__.pyi")) - paths):
        print(f"未发布的服务不应带有存根：{obsolete.relative_to(ROOT)}", file=sys.stderr)
        failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
