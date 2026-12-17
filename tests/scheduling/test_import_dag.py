"""UT-08: Automated AST import DAG guard enforcing BD-01 and BD-07 boundaries."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHED_DIR = ROOT / "resilimes" / "scheduling"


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


def test_no_reverse_imports_into_scheduling_from_existing_packages() -> None:
    forbidden_callers = ("smt", "explain", "dispatch", "optimize")
    violations: list[str] = []
    for pkg in forbidden_callers:
        pkg_dir = ROOT / "resilimes" / pkg
        if not pkg_dir.exists():
            continue
        for py in pkg_dir.rglob("*.py"):
            for mod in _imported_modules(py):
                if mod == "resilimes.scheduling" or mod.startswith("resilimes.scheduling."):
                    violations.append(f"{py.relative_to(ROOT).as_posix()} -> {mod}")
    assert not violations, (
        f"Reverse imports into resilimes.scheduling forbidden (BD-01): {violations}"
    )


def test_scheduling_internal_dag_and_zero_smt_leakage() -> None:
    violations: list[str] = []
    for py in sorted(SCHED_DIR.rglob("*.py")):
        rel = py.relative_to(SCHED_DIR)
        top = rel.parts[0] if len(rel.parts) > 1 else "__init__"
        imports = _imported_modules(py)

        # Only adapters/ may ever import resilimes.smt / optimize / planning / priority.
        if top != "adapters":
            for mod in imports:
                if mod.startswith(
                    (
                        "resilimes.smt",
                        "resilimes.optimize",
                        "resilimes.planning",
                        "resilimes.priority",
                    )
                ):
                    violations.append(f"{rel.as_posix()} -> {mod} (non-adapter upstream import)")

        # L0 types/ must stay stdlib-only.
        if top == "types":
            for mod in imports:
                if mod.startswith("resilimes.") and not mod.startswith(
                    "resilimes.scheduling.types"
                ):
                    violations.append(
                        f"{rel.as_posix()} -> {mod} (types/ must not import siblings)"
                    )

        # state/ may only depend on types/ and constraints.protocol.
        if top == "state":
            for mod in imports:
                if mod.startswith("resilimes.scheduling.") and not mod.startswith(
                    (
                        "resilimes.scheduling.state",
                        "resilimes.scheduling.types",
                        "resilimes.scheduling.constraints.protocol",
                    )
                ):
                    violations.append(f"{rel.as_posix()} -> {mod} (state/ DAG violation)")

        # constraints/ must not depend on solvers/ or control/ or state.transition.
        if top == "constraints":
            for mod in imports:
                if mod.startswith(
                    (
                        "resilimes.scheduling.solvers",
                        "resilimes.scheduling.control",
                        "resilimes.scheduling.state.transition",
                    )
                ):
                    violations.append(f"{rel.as_posix()} -> {mod} (constraints/ DAG violation)")

    assert not violations, f"Scheduling DAG violations: {violations}"
