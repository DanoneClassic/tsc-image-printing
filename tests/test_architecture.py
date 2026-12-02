"""The dependency rule, enforced: inner layers must not import outer ones."""

import ast
from pathlib import Path

import pytest

import tsc_label

ROOT = Path(tsc_label.__file__).parent
STDLIB_IO = {"socket", "http", "subprocess", "argparse", "webbrowser"}

# layer -> top-level modules / tsc_label subpackages it must never import
FORBIDDEN = {
    "domain": {"PIL", "serial", "win32print", *STDLIB_IO}
    | {"application", "rendering", "transport", "interfaces", "config"},
    "application": {"PIL", "serial", "win32print", *STDLIB_IO}
    | {"rendering", "transport", "interfaces"},
    "rendering": {"transport", "interfaces", "application", *STDLIB_IO},
    "transport": {"PIL", "rendering", "interfaces", "application"},
}


def imported_modules(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    result = set()
    for name in names:
        parts = name.split(".")
        result.add(parts[1] if parts[0] == "tsc_label" and len(parts) > 1 else parts[0])
    return result


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_imports(layer):
    for path in (ROOT / layer).rglob("*.py"):
        bad = imported_modules(path) & FORBIDDEN[layer]
        assert not bad, f"{path.relative_to(ROOT)} must not import {sorted(bad)}"
