"""UT-08: production packages must not import the new scheduling core yet."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE_MODULES = (
    "resilimes.contracts",
    "resilimes.dataplat",
    "resilimes.judge",
    "resilimes.state",
    "resilimes.validate",
    "resilimes.schedule",
)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    mods: set[str] = set()
    rel_pkg = ".".join(path.relative_to(ROOT).with_suffix("").parts[:-1])
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                base_parts = rel_pkg.split(".")
                prefix = ".".join(base_parts[: len(base_parts) - (node.level - 1)])
                target = f"{prefix}.{node.module}" if node.module else prefix
                mods.add(target)
            elif node.module:
                mods.add(node.module)
    return mods


def _is_core_import(mod: str) -> bool:
    return any(mod == prefix or mod.startswith(prefix + ".") for prefix in CORE_MODULES)


def test_no_reverse_imports_into_new_core_from_existing_packages() -> None:
    forbidden_callers = ("smt", "explain", "dispatch", "optimize")
    violations: list[str] = []
    for pkg in forbidden_callers:
        pkg_dir = ROOT / "resilimes" / pkg
        if not pkg_dir.exists():
            continue
        for py in pkg_dir.rglob("*.py"):
            for mod in _imported_modules(py):
                if _is_core_import(mod):
                    violations.append(f"{py.relative_to(ROOT).as_posix()} -> {mod}")
    assert not violations, (
        f"Reverse imports into the scheduling core forbidden (BD-01): {violations}"
    )


def test_legacy_scheduling_package_removed() -> None:
    assert not (ROOT / "resilimes" / "scheduling").exists()
