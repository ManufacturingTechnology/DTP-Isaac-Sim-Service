"""The coprocessor's pins against the Isaac Sim environment record (build spec §6 I3, ADR-0036).

The coprocessor runs on its own packages, so most of its pins don't need to match Isaac Sim at all; the ones it shares
with the lib (the record's `[bundled]` packages) are pinned to exactly the version Isaac Sim bundles, so one set of
versions serves the lib inside Isaac Sim, the test venvs and the coprocessor. `DEPENDENCIES` lives in `setup.py`
(the dynamic `dependencies` of pyproject.toml); it is read here from the source file, and, when the test venv
installed the built wheel, from the wheel's metadata too, so the two can't drift apart.

The record is located relative to the repository root, found by walking up from this file (never an absolute path).
"""
import ast
import importlib.metadata
import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement  # a dependency of pytest

RECORD_RELATIVE = Path("ise/exts/amt.dtp.ise/config/isaac-sim.toml")
SETUP_RELATIVE = Path("iscp/setup.py")


def repo_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / RECORD_RELATIVE).is_file():
            return folder
    raise AssertionError(f"{RECORD_RELATIVE} not found above {Path(__file__)}: run `make isaac-record` (or isaac-record.bat)")


@pytest.fixture(scope="module")
def root() -> Path:
    return repo_root()


@pytest.fixture(scope="module")
def record(root) -> dict:
    with (root / RECORD_RELATIVE).open("rb") as f:
        return tomllib.load(f)


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def setup_dependencies(root: Path) -> dict[str, Requirement]:
    """`DEPENDENCIES` from setup.py, read from the source (importing setup.py would run setup())."""
    tree = ast.parse((root / SETUP_RELATIVE).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DEPENDENCIES" for t in node.targets):
            return {canonical(Requirement(r).name): Requirement(r) for r in ast.literal_eval(node.value)}
    raise AssertionError(f"no DEPENDENCIES assignment in {SETUP_RELATIVE}")


def test_coprocessor_pins_bundled_packages_to_the_record(root, record):
    pins = setup_dependencies(root)
    problems = []
    for name, version in record["bundled"].items():
        pin = pins.get(canonical(name))
        if pin is None:
            continue  # not a coprocessor dependency: nothing to match
        if str(pin.specifier) != f"=={version}":
            problems.append(f"{name}: setup.py pins `{pin}`, the record says Isaac Sim bundles {version}")
    assert not problems, "\n".join(problems)


def test_installed_metadata_matches_setup_py(root):
    try:
        declared = importlib.metadata.requires("amt-dtp-iscp") or []
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("amt-dtp-iscp is not installed as a distribution (source tree on the path)")
    installed = {canonical(Requirement(r).name): Requirement(r) for r in declared if "extra ==" not in r}
    for name, pin in setup_dependencies(root).items():
        assert name in installed, f"{pin} is in setup.py but not in the installed wheel's metadata"
        assert str(installed[name].specifier) == str(pin.specifier), f"{name}: wheel {installed[name]} vs setup.py {pin}"
