"""The lib's packaging invariants (build spec `Specs/repository-and-build.md`, N2 and R3):

- `amt` and `amt/dtp` are PEP 420 namespace packages: the wheel ships no `amt/__init__.py` and no
  `amt/dtp/__init__.py` (one anywhere would hide every other `amt.dtp.*` distribution on the path);
- the lib imports nothing from Isaac Sim (`omni`, `isaacsim`, `pxr`, `carb`, `warp`) at module level: `pxr` is
  allowed only inside a function or a guarded block, in the USD-related code that uses it when it is available.
"""
import ast
import glob
import importlib.metadata
import os
import zipfile
from pathlib import Path

import pytest

import amt.dtp.iss

FORBIDDEN_NAMESPACE_FILES = {"amt/__init__.py", "amt/dtp/__init__.py"}
ISAAC_MODULES = {"omni", "isaacsim", "pxr", "carb", "warp"}


def _built_wheels():
    return glob.glob(str(Path(__file__).resolve().parent.parent / "dist" / "amt_dtp_iss-*.whl"))


@pytest.mark.skipif(not _built_wheels(), reason="no built wheel in dist/ (make test builds one)")
def test_wheel_has_no_namespace_init_files():
    for wheel in _built_wheels():
        with zipfile.ZipFile(wheel) as zf:
            names = set(zf.namelist())
        assert "amt/dtp/iss/__init__.py" in names, f"{wheel} doesn't contain the package"
        assert not (names & FORBIDDEN_NAMESPACE_FILES), f"{wheel} ships namespace __init__ files: {names & FORBIDDEN_NAMESPACE_FILES}"


def test_installed_distribution_has_no_namespace_init_files():
    """The same check on the installed distribution (the test venv installs the wheel), from its RECORD."""
    try:
        files = importlib.metadata.files("amt-dtp-iss")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("amt-dtp-iss is not installed as a distribution (source tree on the path)")
    assert files is not None
    installed = {f.as_posix() for f in files}
    assert not (installed & FORBIDDEN_NAMESPACE_FILES), installed & FORBIDDEN_NAMESPACE_FILES


def test_version_is_the_distribution_version():
    try:
        expected = importlib.metadata.version("amt-dtp-iss")
    except importlib.metadata.PackageNotFoundError:
        expected = "0.0.0+unknown"
    assert amt.dtp.iss.__version__ == expected


def _module_level_imports(tree: ast.Module):
    """Top-level names imported unconditionally at module level (not inside functions, classes, try or if)."""
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split(".")[0]


def test_lib_imports_nothing_from_isaac_sim_at_module_level():
    root = Path(next(iter(amt.dtp.iss.__path__)))
    offenders = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for name in _module_level_imports(tree):
            if name in ISAAC_MODULES:
                offenders.append(f"{path.relative_to(root).as_posix()}: {name}")
    assert not offenders, "\n".join(offenders)


def test_lib_source_contains_no_absolute_user_paths():
    """Nothing machine-specific inside the package (AGENTS.md: repo-relative paths only)."""
    root = Path(next(iter(amt.dtp.iss.__path__)))
    hits = []
    for path in sorted(root.rglob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ":\\Users\\" in line or ":/Users/" in line or "/home/" in line:
                hits.append(f"{path.relative_to(root).as_posix()}:{number}")
    assert not hits, hits
