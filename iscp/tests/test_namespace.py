"""The coprocessor's packaging invariants (build spec `Specs/repository-and-build.md`, N2): `amt` and `amt/dtp` are
PEP 420 namespace packages, so the wheel ships no `amt/__init__.py` and no `amt/dtp/__init__.py`; and the version
comes from the distribution's metadata (ADR-0035)."""
import glob
import importlib.metadata
import zipfile
from pathlib import Path

import pytest

import amt.dtp.iscp

FORBIDDEN_NAMESPACE_FILES = {"amt/__init__.py", "amt/dtp/__init__.py"}


def _built_wheels():
    return glob.glob(str(Path(__file__).resolve().parent.parent / "dist" / "amt_dtp_iscp-*.whl"))


@pytest.mark.skipif(not _built_wheels(), reason="no built wheel in dist/ (make test builds one)")
def test_wheel_has_no_namespace_init_files():
    for wheel in _built_wheels():
        with zipfile.ZipFile(wheel) as zf:
            names = set(zf.namelist())
        assert "amt/dtp/iscp/__init__.py" in names, f"{wheel} doesn't contain the package"
        assert not (names & FORBIDDEN_NAMESPACE_FILES), f"{wheel} ships namespace __init__ files: {names & FORBIDDEN_NAMESPACE_FILES}"


@pytest.mark.skipif(not _built_wheels(), reason="no built wheel in dist/ (make test builds one)")
def test_wheel_pins_the_lib_to_its_own_version():
    for wheel in _built_wheels():
        with zipfile.ZipFile(wheel) as zf:
            metadata = next(zf.read(n).decode() for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
        version = next(line.split(":", 1)[1].strip() for line in metadata.splitlines() if line.startswith("Version:"))
        requires = [line.split(":", 1)[1].strip() for line in metadata.splitlines() if line.startswith("Requires-Dist:")]
        assert f"amt-dtp-iss=={version}" in requires, requires


def test_installed_distribution_has_no_namespace_init_files():
    try:
        files = importlib.metadata.files("amt-dtp-iscp")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("amt-dtp-iscp is not installed as a distribution (source tree on the path)")
    assert files is not None
    installed = {f.as_posix() for f in files}
    assert not (installed & FORBIDDEN_NAMESPACE_FILES), installed & FORBIDDEN_NAMESPACE_FILES


def test_version_is_the_distribution_version():
    try:
        expected = importlib.metadata.version("amt-dtp-iscp")
    except importlib.metadata.PackageNotFoundError:
        expected = "0.0.0+unknown"
    assert amt.dtp.iscp.__version__ == expected


def test_lib_and_coprocessor_share_the_namespace():
    """Both distributions import from one `amt.dtp` namespace in one environment (what N2 is for)."""
    import amt.dtp.iss
    assert amt.dtp.iss.__version__
    assert amt.dtp.iscp.__version__
