"""Import DAG for the scheduling-system module split."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "resilimes"

NEW_CORE = (
    "contracts",
    "dataplat",
    "judge",
    "state",
    "validate",
    "schedule",
)

FORBIDDEN_PRODUCTION = ("smt", "dispatch", "optimize", "explain")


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


def test_contracts_are_stdlib_only() -> None:
    violations: list[str] = []
    for py in (PKG / "contracts").rglob("*.py"):
        for mod in _imported_modules(py):
            if mod.startswith("resilimes.") and not mod.startswith("resilimes.contracts"):
                violations.append(f"{py.relative_to(ROOT).as_posix()} -> {mod}")
    assert not violations, f"contracts must stay stdlib-only: {violations}"


def test_dataplat_cut_does_not_hydrate_state_or_load_judge() -> None:
    violations: list[str] = []
    for py in (PKG / "dataplat" / "cut").rglob("*.py"):
        for mod in _imported_modules(py):
            if mod.startswith(("resilimes.state", "resilimes.judge", "resilimes.schedule")):
                violations.append(f"{py.relative_to(ROOT).as_posix()} -> {mod}")
    assert not violations, f"CutBuilder must stop at ScheduleInput: {violations}"


def test_new_core_dag() -> None:
    allowed: dict[str, tuple[str, ...]] = {
        "contracts": ("resilimes.contracts",),
        "judge": ("resilimes.contracts", "resilimes.judge"),
        "state": ("resilimes.contracts", "resilimes.judge", "resilimes.state"),
        "dataplat": ("resilimes.contracts", "resilimes.dataplat"),
        "validate": (
            "resilimes.contracts",
            "resilimes.judge",
            "resilimes.state",
            "resilimes.validate",
        ),
        "schedule": (
            "resilimes.contracts",
            "resilimes.dataplat",
            "resilimes.judge",
            "resilimes.state",
            "resilimes.validate",
            "resilimes.schedule",
        ),
    }
    violations: list[str] = []
    for pkg_name, prefixes in allowed.items():
        pkg_dir = PKG / pkg_name
        for py in pkg_dir.rglob("*.py"):
            rel = py.relative_to(PKG / pkg_name)
            is_adapter = pkg_name == "dataplat" and rel.parts[:1] == ("adapters",)
            for mod in _imported_modules(py):
                if not mod.startswith("resilimes."):
                    continue
                if is_adapter and mod.startswith("resilimes.smt"):
                    continue
                if not mod.startswith(prefixes):
                    violations.append(f"{pkg_name}/{rel.as_posix()} -> {mod}")
    assert not violations, f"New-core DAG violations: {violations}"


def test_production_packages_do_not_import_new_core_yet() -> None:
    violations: list[str] = []
    watched = (
        "resilimes.contracts",
        "resilimes.dataplat",
        "resilimes.judge",
        "resilimes.state",
        "resilimes.validate",
        "resilimes.schedule",
    )
    for pkg in FORBIDDEN_PRODUCTION:
        pkg_dir = PKG / pkg
        if not pkg_dir.exists():
            continue
        for py in pkg_dir.rglob("*.py"):
            for mod in _imported_modules(py):
                if any(mod == prefix or mod.startswith(prefix + ".") for prefix in watched):
                    violations.append(f"{py.relative_to(ROOT).as_posix()} -> {mod}")
    assert not violations, f"Production packages must not import the new core yet: {violations}"


def test_no_dispatch_or_rtd_package_was_added() -> None:
    assert not (PKG / "rtd").exists()
    # Existing dispatch remains as the legacy evaluation arm until parity.
    assert (PKG / "dispatch").exists()


def test_legacy_scheduling_shim_package_removed() -> None:
    assert not (PKG / "scheduling").exists()
    assert not (PKG / "kernel" / "aps.py").exists()
    assert not (PKG / "kernel" / "dispatch.py").exists()
    assert not (PKG / "kernel" / "erp.py").exists()
