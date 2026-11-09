"""The lib against the Isaac Sim environment record (build spec `Specs/repository-and-build.md` §6 I3, ADR-0036).

The record, `ise/exts/amt.dtp.ise/config/isaac-sim.toml`, is generated from the installed Isaac Sim by
`make isaac-record` and is the one statement of the Isaac Sim version the service is tested against. These Tier 1
tests (no Isaac Sim needed) keep everything that must agree with it honest:

- the `usd` extra's `usd-core` pin equals the record's OpenUSD version;
- the lib's declared requirement for each `[bundled]` package is satisfied by the version Isaac Sim bundles;
- `[bundled]` is exactly the lib's runtime dependencies that the extension doesn't ship in `pip_prebundle`
  (`config/requirements.txt`), so the set stays derivable;
- the tracked files that can't render the record (readmes, notices, the container, the Install and Deploy pages)
  state no Isaac Sim version other than the record's, or a placeholder the docs hook or the container fills in.

The record is located relative to the repository root, found by walking up from this file (never an absolute path).
"""
import importlib.metadata
import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement  # a dependency of pytest
from packaging.version import Version

RECORD_RELATIVE = Path("ise/exts/amt.dtp.ise/config/isaac-sim.toml")
PREBUNDLE_REQUIREMENTS_RELATIVE = Path("ise/exts/amt.dtp.ise/config/requirements.txt")
LIB_PYPROJECT_RELATIVE = Path("iss/pyproject.toml")

# Tracked files that state the Isaac Sim version in prose or configuration (they can't read the record at run time;
# the docs pages render `{{ isaac_sim.version }}` through docs/hooks/isaac_record.py, the container fills in its
# placeholders from .env). Every version string they still carry must be the record's.
VERSIONED_FILES = (
    "ise/readme.md",
    "ise/THIRD-PARTY-NOTICES.md",
    "THIRD-PARTY-NOTICES.md",
    "container/build/Dockerfile",
    "container/build/user.config.json",
    "container/docker-compose.yml",
    "container/makefile",
    "container/readme.md",
    "docs/public/Getting Started/020-Install.md",
    "docs/public/Getting Started/900-Deploy.md",
)
# An Isaac Sim version string as those files would state it: in prose, as a docs URL, or as the container tag.
VERSION_STRING = re.compile(
    r"(?:Isaac Sim|isaac-sim:|isaacsim\.omniverse\.nvidia\.com/|Assets/Isaac/)\s*v?(\d+\.\d+(?:\.\d+)?)", re.I)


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


@pytest.fixture(scope="module")
def pyproject(root) -> dict:
    with (root / LIB_PYPROJECT_RELATIVE).open("rb") as f:
        return tomllib.load(f)


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def lib_requirements(pyproject: dict) -> list[Requirement]:
    """The lib's runtime requirements: from the installed distribution's metadata when the test venv installed the
    built wheel (what ships), else from pyproject.toml (a source checkout on the path)."""
    try:
        declared = [r for r in importlib.metadata.requires("amt-dtp-iss") or [] if "extra ==" not in r]
    except importlib.metadata.PackageNotFoundError:
        declared = pyproject["project"]["dependencies"]
    return [Requirement(r) for r in declared]


def test_record_has_the_expected_shape(record):
    assert set(record) == {"isaac_sim", "bundled", "platforms"}
    assert re.fullmatch(r"\d+\.\d+\.\d+", record["isaac_sim"]["version"]), "the version is the release line only"
    assert re.fullmatch(r"\d+\.\d+", record["isaac_sim"]["python"])
    assert re.fullmatch(r"\d+\.\d+(\.\d+)?", record["isaac_sim"]["usd"])
    assert record["bundled"], "[bundled] is empty"
    platforms = record["platforms"]
    assert isinstance(platforms, list) and platforms, "platforms is the list of platforms the extension ships for"
    assert len(set(platforms)) == len(platforms), "a platform is listed once"
    for platform in platforms:
        assert re.fullmatch(r"(linux|windows)-(x86_64|aarch64)", platform), platform


def test_usd_extra_pins_usd_core_to_the_record(pyproject, record):
    usd_extra = [Requirement(r) for r in pyproject["project"]["optional-dependencies"]["usd"]]
    (usd_core,) = [r for r in usd_extra if canonical(r.name) == "usd-core"]
    assert str(usd_core.specifier) == f"=={record['isaac_sim']['usd']}", (
        f"the `usd` extra pins {usd_core}, the record says OpenUSD {record['isaac_sim']['usd']}")


def test_lib_requirements_include_the_bundled_versions(pyproject, record):
    requirements = {canonical(r.name): r for r in lib_requirements(pyproject)}
    problems = []
    for name, version in record["bundled"].items():
        requirement = requirements.get(canonical(name))
        if requirement is None:
            problems.append(f"{name}: in the record's [bundled] but not a lib dependency")
        elif not requirement.specifier.contains(Version(version), prereleases=True):
            problems.append(f"{name}: the lib requires `{requirement}`, Isaac Sim bundles {version}")
    assert not problems, "\n".join(problems)


def test_bundled_is_exactly_the_lib_dependencies_not_in_pip_prebundle(root, pyproject, record):
    shipped = set()
    for line in (root / PREBUNDLE_REQUIREMENTS_RELATIVE).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            shipped.add(canonical(Requirement(line).name))
    lib_names = {canonical(r.name) for r in lib_requirements(pyproject)}
    expected = lib_names - shipped
    recorded = {canonical(name) for name in record["bundled"]}
    assert recorded == expected, (
        f"[bundled] must be the lib's dependencies minus pip_prebundle's requirements.txt: "
        f"missing {sorted(expected - recorded)}, extra {sorted(recorded - expected)}; run `make isaac-record`")


@pytest.mark.parametrize("relative", VERSIONED_FILES)
def test_tracked_files_state_no_other_isaac_sim_version(root, record, relative):
    path = root / relative
    if not path.is_file():
        pytest.skip(f"{relative} does not exist")
    expected = record["isaac_sim"]["version"]
    line_ = expected.rsplit(".", 1)[0]
    offenders = []
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for match in VERSION_STRING.finditer(line):
            if match.group(1) not in (expected, line_):
                offenders.append(f"{relative}:{number}: {match.group(0).strip()!r} (the record says {expected})")
    assert not offenders, "\n".join(offenders)
