#!/usr/bin/env python3
"""The Isaac Sim environment record: generate it from the installed Isaac Sim, check it, or read it.

The record, `ise/exts/amt.dtp.ise/config/isaac-sim.toml`, is the repository's one statement of which Isaac Sim
version the service is developed and tested against and what that Isaac Sim bundles (build spec
`docs/agents/Specs/repository-and-build.md` §6, ADR-0036). It is GENERATED from the install behind the
`ise/isaac-sim` symlink and never typed; committing a changed record is the decision to support a new Isaac Sim
version (user docs: Extension Development › Upgrading Isaac Sim). This script is its only reader and writer:
the makefiles, the tests and the docs hook read the file it writes; nothing else parses the install.

    isaac-record.py                  generate the record from the install and WRITE it (`make isaac-record`,
                                     `isaac-record.bat`); also writes the constraints file
    isaac-record.py --check          generate it and DIFF it against the committed file; writes nothing; exit 1
                                     when they differ (`make dev` in ise/, `ise\\dev.bat`: printed, not fatal)
    isaac-record.py --constraints    render `isaac-constraints.txt` from the COMMITTED record (no install needed):
                                     a pip constraints file the test venvs and the license check pass with `-c`
    isaac-record.py --get KEY        print one value of the committed record, e.g. `--get isaac_sim.version`
                                     (the container's makefile reads its base image tag this way)
    isaac-record.py --platforms      print the platforms the extension ships for (PLATFORMS below), space-separated:
                                     the ONE list, read by `ise/makefile` for the bundles and the platform zips and
                                     by CI's artifact assertion, so adding a platform is one line here
    isaac-record.py --pins           print the pins the COMMITTED record implies and whether the tracked files agree
                                     (the lib's `usd` extra, `usd-core==<usd>`; the coprocessor's exact pins of the
                                     `[bundled]` packages; the lib's ranges, which must CONTAIN the record's
                                     versions); writes nothing; exit 1 when any disagrees: the dry run of
                                     --apply-pins (user docs: Extension Development > Upgrading Isaac Sim, step 3)
    isaac-record.py --apply-pins     rewrite the literal `==` pins that disagree (`usd-core==` in iss/pyproject.toml,
                                     the `[bundled]` packages' `==` entries in `DEPENDENCIES` of iscp/setup.py) and
                                     report each change. A lib RANGE is never rewritten: the advice is printed and
                                     the exit status stays 1 while one excludes the record's version. Idempotent: a
                                     second run finds everything in agreement and writes nothing
    isaac-record.py --isaac-sim DIR  use DIR instead of the `ise/isaac-sim` symlink
    isaac-record.py --root DIR       use DIR as the repository root (the record, iss/ and iscp/ under it) instead of
                                     the checkout this script sits in: for trying the pin modes on a copy

WHAT IS READ FROM THE INSTALL (version numbers only; nothing of NVIDIA's is copied, ADR-0025)
    [isaac_sim] version   the first line of the install's `VERSION` file, with the prerelease and build suffix
                          dropped (`6.2.0-rc.14+release…` -> `6.2.0`): the release line.
    [isaac_sim] python    Isaac's bundled interpreter (`kit/python/python.exe` on Windows, `kit/python/bin/python3`
                          on Linux), run with `-I`: `major.minor`.
    [isaac_sim] usd       Isaac's bundled OpenUSD, numbered as the `usd-core` wheel on PyPI numbers it:
                          `Usd.GetVersion()` from the `omni.usd.libs-*` extension, imported in Isaac's interpreter
                          ((0, 25, 11) -> "25.11").
    [bundled]             the versions of the packages Isaac ships that the lib depends on and the extension does
                          NOT ship in pip_prebundle: the names in `iss/pyproject.toml` `[project] dependencies` minus
                          those in `ise/exts/amt.dtp.ise/config/requirements.txt` (spec I2: a derivable set; the
                          lib's tests assert it). Each version is read with `importlib.metadata` from the
                          `pip_prebundle` folders of Isaac's extensions, in the order Kit puts them on `sys.path`
                          as closely as an offline reader can know it (PREBUNDLE_ORDER below). When a package is
                          found in several extensions at different versions, every version is printed and the
                          first by that order is recorded, with the extension's name in a comment.
    platforms             the platforms the extension ships a bundle and a zip for (PLATFORMS below), a top-level
                          list; not read from the install. The record carries no per-platform tested status
                          (ADR-0047): which platforms a Tier 3 run covered is said in the PR or the release notes.

The interpreter is run with code that finds the install from its own `sys.executable`, so no path crosses the
process boundary: that is what lets `make isaac-record` under WSL run the Windows `python.exe` through interop
(verified 2026-11-03), and the record itself carries no path at all.

Only the standard library (Python 3.11+ for `tomllib`): the TOML is written by hand, in a fixed layout, so that the
committed file is stable and `--check` is an exact comparison. On Windows, `isaac-record.bat` runs this with
Isaac's own interpreter, so no system Python is needed.
"""
from __future__ import annotations

import argparse
import difflib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RECORD = ROOT / "ise" / "exts" / "amt.dtp.ise" / "config" / "isaac-sim.toml"
CONSTRAINTS = RECORD.with_name("isaac-constraints.txt")
ISAAC_SIM = ROOT / "ise" / "isaac-sim"
LIB_PYPROJECT = ROOT / "iss" / "pyproject.toml"
COPROCESSOR_SETUP = ROOT / "iscp" / "setup.py"
PREBUNDLE_REQUIREMENTS = RECORD.with_name("requirements.txt")


def set_root(root: Path) -> None:
    """Point every path at another repository root (`--root`: a copy of the tracked files, for trying the pin modes)."""
    global ROOT, RECORD, CONSTRAINTS, ISAAC_SIM, LIB_PYPROJECT, COPROCESSOR_SETUP, PREBUNDLE_REQUIREMENTS
    ROOT = root
    RECORD = ROOT / "ise" / "exts" / "amt.dtp.ise" / "config" / "isaac-sim.toml"
    CONSTRAINTS = RECORD.with_name("isaac-constraints.txt")
    ISAAC_SIM = ROOT / "ise" / "isaac-sim"
    LIB_PYPROJECT = ROOT / "iss" / "pyproject.toml"
    COPROCESSOR_SETUP = ROOT / "iscp" / "setup.py"
    PREBUNDLE_REQUIREMENTS = RECORD.with_name("requirements.txt")

# The platforms the extension ships for (spec §7.3, ADR-0038): `<os>-<arch>` as the wheel tags and `uname` name them.
# The one list: `ise/makefile` reads it with `--platforms` (its PLATFORMS variable) to build one bundle and one zip per
# platform, and the record's top-level `platforms` list has the same entries (the extension warns at start on a
# platform that isn't one of them).
PLATFORMS = ("linux-x86_64", "windows-x86_64", "linux-aarch64")

# Where Isaac's bundled Python packages live, in the order the record prefers them. Kit APPENDS each extension's
# `[[python.module]] path` to sys.path as the extension starts (kit/kernel/py/omni/ext/_impl/_internal.py,
# `sys.path.append`, V 2026-11-03), so the extension that starts first wins an import. `omni.kit.pip_archive` starts
# first (`order = -1000`, it is a dependency of most of Kit); `omni.services.pip_archive` is pulled in by the
# `omni.services.*` extensions ours depends on and started before `omni.pip.cloud` in a 2026-11-02 Isaac Sim 6.2
# log; the rest follow. Globs are relative to the install; the extension name is the folder name up to its version.
PREBUNDLE_ORDER = (
    "extscache/omni.kit.pip_archive-*/pip_prebundle",
    "extscache/omni.services.pip_archive-*/pip_prebundle",
    "exts/omni.pip.cloud/pip_prebundle",
    "exts/omni.pip.compute/pip_prebundle",
    "extscache/omni.pip.*/pip_prebundle",
    "exts/*/pip_prebundle",
    "extscache/*/pip_prebundle",
)

# Run inside Isaac's interpreter: find the install from the interpreter's own location (no path is passed in),
# report the Python version and `Usd.GetVersion()` from the bundled USD libraries.
PROBE = r"""
import glob, json, os, sys
root = os.path.abspath(sys.executable)
for _ in range(6):
    root = os.path.dirname(root)
    if os.path.isfile(os.path.join(root, "VERSION")) and os.path.isdir(os.path.join(root, "extscache")):
        break
else:
    raise SystemExit("isaac-record: the interpreter is not inside an Isaac Sim install")
result = {"python": "%d.%d" % sys.version_info[:2], "usd": None, "error": None}
libs = sorted(glob.glob(os.path.join(root, "extscache", "omni.usd.libs-*")))
try:
    sys.path.insert(0, libs[-1])
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.join(libs[-1], "bin"))
    from pxr import Usd
    result["usd"] = list(Usd.GetVersion())
except Exception as ex:
    result["error"] = "%s: %s" % (type(ex).__name__, ex)
print(json.dumps(result))
"""


def canonical(name: str) -> str:
    """A distribution name as pip compares it (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(requirement: str) -> str:
    """The distribution name at the front of a requirement string (`pydantic>=2.11,<3` -> `pydantic`)."""
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    if not match:
        raise ValueError(f"not a requirement: {requirement!r}")
    return canonical(match.group(1))


def bundled_names() -> list[str]:
    """The lib's runtime dependencies that the extension doesn't ship in pip_prebundle (spec I2), canonical names."""
    with LIB_PYPROJECT.open("rb") as f:
        dependencies = tomllib.load(f)["project"]["dependencies"]
    shipped = set()
    for line in PREBUNDLE_REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            shipped.add(requirement_name(line))
    return sorted(requirement_name(d) for d in dependencies if requirement_name(d) not in shipped)


def release_line(full_version: str) -> str:
    """`6.2.0-rc.14+release.52805…` -> `6.2.0`."""
    match = re.match(r"\s*(\d+\.\d+\.\d+)", full_version)
    if not match:
        raise ValueError(f"the VERSION file doesn't start with MAJOR.MINOR.PATCH: {full_version!r}")
    return match.group(1)


def interpreter(install: Path) -> Path:
    for candidate in (install / "kit" / "python" / "python.exe", install / "kit" / "python" / "bin" / "python3"):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"no interpreter under {install / 'kit' / 'python'} (python.exe or bin/python3)")


def probe(install: Path) -> dict:
    """Python and USD versions, from Isaac's interpreter."""
    python = interpreter(install)
    completed = subprocess.run([str(python), "-I", "-c", PROBE], capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(f"Isaac's interpreter failed ({python}):\n{completed.stderr.strip()}")
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    if result["error"]:
        raise RuntimeError(f"Isaac's interpreter could not import pxr: {result['error']}")
    usd = result["usd"]
    # usd-core numbers OpenUSD `YY.MM[.patch]`; Usd.GetVersion() is (0, YY, MM) (V: (0, 25, 11) in Isaac Sim 6.2).
    parts = usd[1:] if usd[0] == 0 else usd
    result["usd"] = ".".join(str(p) for p in parts)
    return result


def extension_name(folder: Path, install: Path) -> str:
    """`extscache/omni.kit.pip_archive-0.0.0+187cf21b.wx64.cp312/pip_prebundle` -> `omni.kit.pip_archive`."""
    ext = folder.relative_to(install).parts[1]
    return re.split(r"-\d", ext, maxsplit=1)[0]


def bundled_versions(install: Path, names: list[str]) -> dict[str, tuple[str, str]]:
    """name -> (version, Isaac extension providing it), from the prebundle folders in PREBUNDLE_ORDER."""
    folders: list[Path] = []
    for pattern in PREBUNDLE_ORDER:
        for folder in sorted(install.glob(pattern)):
            if folder.is_dir() and folder not in folders:
                folders.append(folder)
    found: dict[str, list[tuple[str, str]]] = {name: [] for name in names}
    for folder in folders:
        for dist in importlib.metadata.distributions(path=[str(folder)]):
            name = canonical(dist.metadata["Name"])
            if name in found:
                found[name].append((dist.version, extension_name(folder, install)))
    missing = [name for name, hits in found.items() if not hits]
    if missing:
        raise RuntimeError(f"not bundled by the installed Isaac Sim (no dist-info in any pip_prebundle): {missing}")
    chosen = {}
    for name, hits in found.items():
        version, ext = hits[0]
        chosen[name] = (version, ext)
        others = sorted({f"{v} ({e})" for v, e in hits[1:] if v != version})
        print(f"isaac-record: {name} {version} from {ext}" + (f"; also bundled as {', '.join(others)}" if others else ""))
    return chosen


def render(version: str, python: str, usd: str, bundled: dict[str, tuple[str, str]]) -> str:
    width = max(len(f'{name} = "{v}"') for name, (v, _) in bundled.items()) + 2
    shipped = ", ".join(f'"{name}"' for name in PLATFORMS)
    lines = [
        "# The Isaac Sim environment record: the ONE Isaac Sim version the service is developed and tested against,",
        "# and what it bundles that our pins must match. GENERATED by `make isaac-record` (or `isaac-record.bat`;",
        "# .github/scripts/isaac-record.py) from the installed Isaac Sim; never edit it by hand. Everything else in",
        "# the repository derives from this file or is tested against it. Docs: Extension Development > Repository",
        "# Structure, > Upgrading Isaac Sim.",
        "",
        "# The platforms the extension ships a coprocessor bundle and a platform zip for (`<os>-<arch>`; the one list",
        "# is PLATFORMS in isaac-record.py). The extension warns at start on any other platform. Which of them a",
        "# release's Tier 3 run covered is said in its release notes, not here.",
        f"platforms = [{shipped}]",
        "",
        "[isaac_sim]",
        f'version = "{version}"  # the release line (the install\'s prerelease and build suffix is dropped)',
        f'python = "{python}"    # Isaac\'s bundled interpreter (kit/python), major.minor',
        f'usd = "{usd}"      # Isaac\'s bundled OpenUSD, numbered as the usd-core wheel numbers it (Usd.GetVersion)',
        "",
        "[bundled]",
        "# Packages Isaac Sim ships that the lib depends on and the extension does not ship in pip_prebundle (the lib's",
        "# dependencies minus config/requirements.txt). The comment names the Isaac extension whose pip_prebundle",
        "# provides the package. The lib's ranges must include these versions; the coprocessor pins them exactly.",
    ]
    for name, (v, ext) in bundled.items():
        lines.append(f'{name} = "{v}"'.ljust(width) + f"# {ext}")
    return "\n".join(lines) + "\n"


def generate(install: Path) -> str:
    if not install.is_dir():
        raise FileNotFoundError(
            f"{install} is not a directory: create the ise/isaac-sim symlink to your Isaac Sim install "
            "(Linux: `ln -s <install> ise/isaac-sim`; Windows: `mklink /D ise\\isaac-sim <install>`), "
            "or pass --isaac-sim DIR")
    version = release_line((install / "VERSION").read_text(encoding="utf-8").splitlines()[0])
    print(f"isaac-record: Isaac Sim {version}")
    probed = probe(install)
    print(f"isaac-record: python {probed['python']}, usd {probed['usd']}")
    bundled = bundled_versions(install, bundled_names())
    return render(version, probed["python"], probed["usd"], bundled)


def load_record() -> dict:
    if not RECORD.is_file():
        raise FileNotFoundError(f"{RECORD} is missing: run `make isaac-record` (Linux) or `isaac-record.bat` (Windows)")
    with RECORD.open("rb") as f:
        return tomllib.load(f)


def render_constraints(record: dict) -> str:
    lines = [
        "# pip constraints rendered from isaac-sim.toml by .github/scripts/isaac-record.py (`make isaac-record`,",
        "# or `--constraints` from the committed record); regenerated by the build, gitignored, never edited.",
        "# `pip install -c <this file>` holds the packages Isaac Sim bundles, and OpenUSD (usd-core), to Isaac's",
        "# versions, so a test venv or a bundle can't disagree with the record (build spec I2).",
    ]
    lines += [f"{name}=={version}" for name, version in record["bundled"].items()]
    lines.append(f"usd-core=={record['isaac_sim']['usd']}")
    return "\n".join(lines) + "\n"


def write_constraints(record: dict) -> None:
    CONSTRAINTS.write_text(render_constraints(record), encoding="utf-8", newline="\n")
    print(f"isaac-record: wrote {CONSTRAINTS.relative_to(ROOT).as_posix()}")


# ---- The pin modes (--pins, --apply-pins) ----------------------------------------------------------------------------
# The pins the record drives (spec §6 I3; user docs: Upgrading Isaac Sim, step 3), found as LITERAL strings in the
# tracked files with regexes, so a rewrite touches nothing but the version inside one `"name==version"` literal
# (comments, layout and every other line stay). The lib's ranges are read with tomllib and only judged.

# The blocks the literals live in: the lib's `usd` extra and the coprocessor's `DEPENDENCIES` list.
LIB_USD_EXTRA_BLOCK = re.compile(r"^usd\s*=\s*\[(?P<body>.*?)^\]", re.M | re.S)
COPROCESSOR_DEPENDENCIES_BLOCK = re.compile(r"^DEPENDENCIES\s*=\s*\[(?P<body>.*?)^\]", re.M | re.S)


def requirement_literal(name: str) -> re.Pattern:
    """A requirement literal inside a Python or TOML list, `"name==1.2.3"` or `'name>=1.2,<2'`, with the name matched
    the way pip compares names (runs of `-`, `_` and `.` are one separator, case ignored)."""
    name_pattern = "[-_.]+".join(re.escape(part) for part in re.split(r"[-_.]+", name))
    return re.compile(r"""(?P<quote>["'])(?P<name>""" + name_pattern + r""")\s*(?P<spec>[^"']*)(?P=quote)""", re.I)


def version_key(version: str) -> tuple[tuple[int, ...], bool]:
    """An ordering key for a version: the release segments, then whether it is a final release (a pre-release or
    dev suffix, `2.11.10a1` / `25.11.dev0`, ranks below its release; a local label `+...` doesn't). The record's
    versions are plain releases and the lib's ranges compare releases, which this covers; the authoritative reading
    of PEP 440 is the lib's test, `iss/tests/test_isaac_record.py`, with `packaging` (a pytest dependency)."""
    match = re.fullmatch(r"\s*v?(\d+(?:\.\d+)*)(.*?)\s*", version)
    if not match:
        raise ValueError(f"not a version: {version!r}")
    release = tuple(int(part) for part in match.group(1).split("."))
    suffix = match.group(2)
    return release, (not suffix or suffix.startswith("+"))


def compare_versions(a: str, b: str) -> int:
    """-1, 0 or 1 as `a` is below, equal to or above `b`; a shorter release is padded with zeros (`2.11` = `2.11.0`)."""
    (release_a, final_a), (release_b, final_b) = version_key(a), version_key(b)
    width = max(len(release_a), len(release_b))
    key_a = (release_a + (0,) * (width - len(release_a)), final_a)
    key_b = (release_b + (0,) * (width - len(release_b)), final_b)
    return (key_a > key_b) - (key_a < key_b)


def specifier_contains(specifier: str, version: str) -> bool:
    """Whether `version` satisfies a PEP 440 specifier set such as `>=8.1,<9` or `==2.*` (an empty set contains
    everything; `>=`, `>`, `<=`, `<`, `==`, `!=`, `~=` and the `.*` wildcard of `==` / `!=`)."""
    for clause in filter(None, (c.strip() for c in specifier.split(","))):
        match = re.fullmatch(r"(===|==|!=|<=|>=|<|>|~=)\s*(\S+)", clause)
        if not match:
            raise ValueError(f"unsupported specifier clause: {clause!r}")
        operator, target = match.groups()
        if target.endswith(".*") and operator in ("==", "!="):
            prefix = version_key(target[:-2])[0]
            matches = version_key(version)[0][:len(prefix)] == prefix
            satisfied = matches if operator == "==" else not matches
        elif operator == "~=":
            # `~=2.11` means `>=2.11, ==2.*`; `~=2.11.10` means `>=2.11.10, ==2.11.*`
            prefix = version_key(target)[0][:-1]
            satisfied = compare_versions(version, target) >= 0 and version_key(version)[0][:len(prefix)] == prefix
        else:
            order = compare_versions(version, target)
            satisfied = {"==": order == 0, "===": order == 0, "!=": order != 0, "<=": order <= 0, ">=": order >= 0,
                         "<": order < 0, ">": order > 0}[operator]
        if not satisfied:
            return False
    return True


def read_literal_file(path: Path) -> str:
    """The file's text with its line endings untouched (a rewrite keeps them)."""
    with path.open(encoding="utf-8", newline="") as f:
        return f.read()


def implied_pins(record: dict) -> list[dict]:
    """What the record implies for each tracked file, one entry per pin or range:

    `file` (repo-relative), `name`, `wanted` (the record's version), `kind` (`pin`: a literal `==` the script may
    rewrite; `range`: a specifier judged by containment, never rewritten; `absent`: the package is not a dependency
    there), `current` (the specifier found, e.g. `==8.3.3` or `>=8.1,<9`), `ok`, `note`.
    """
    usd = record["isaac_sim"]["usd"]
    bundled = dict(record["bundled"])
    entries: list[dict] = []

    # 1. The lib's `usd` extra: usd-core==<usd>
    lib_text = read_literal_file(LIB_PYPROJECT)
    lib_rel = LIB_PYPROJECT.relative_to(ROOT).as_posix()
    block = LIB_USD_EXTRA_BLOCK.search(lib_text)
    literal = requirement_literal("usd-core").search(block.group("body")) if block else None
    if literal is None:
        entries.append({"file": lib_rel, "name": "usd-core", "wanted": usd, "kind": "absent", "current": "", "ok": False,
                        "note": "no `usd-core` literal in the `usd` extra (the lib's `usd` extra must pin it; spec 5.1 L3)"})
    elif not literal.group("spec").startswith("=="):
        entries.append({"file": lib_rel, "name": "usd-core", "wanted": usd, "kind": "range", "current": literal.group("spec"),
                        "ok": False, "note": "the `usd` extra must pin usd-core exactly (`==`): rewrite it by hand"})
    else:
        current = literal.group("spec")
        entries.append({"file": lib_rel, "name": "usd-core", "wanted": usd, "kind": "pin", "current": current,
                        "ok": current == f"=={usd}", "note": "the `usd` extra"})

    # 2. The lib's ranges for the [bundled] packages: must contain the record's versions (never rewritten)
    with LIB_PYPROJECT.open("rb") as f:
        dependencies = tomllib.load(f)["project"]["dependencies"]
    for name, version in bundled.items():
        found = next((d for d in dependencies if requirement_name(d) == canonical(name)), None)
        if found is None:
            entries.append({"file": lib_rel, "name": name, "wanted": version, "kind": "absent", "current": "", "ok": False,
                            "note": "in the record's [bundled] but not a lib dependency (a stale record: `make isaac-record`)"})
            continue
        spec = re.sub(r"^\s*[A-Za-z0-9][A-Za-z0-9._-]*\s*(\[[^\]]*\])?", "", found.split(";", 1)[0]).strip()
        entries.append({"file": lib_rel, "name": name, "wanted": version, "kind": "range", "current": spec,
                        "ok": specifier_contains(spec, version),
                        "note": "a range (client programs install the lib next to their own packages): widened by hand, never rewritten"})

    # 3. The coprocessor's exact pins of the [bundled] packages (DEPENDENCIES in setup.py)
    setup_text = read_literal_file(COPROCESSOR_SETUP)
    setup_rel = COPROCESSOR_SETUP.relative_to(ROOT).as_posix()
    block = COPROCESSOR_DEPENDENCIES_BLOCK.search(setup_text)
    if block is None:
        raise ValueError(f"{setup_rel}: no `DEPENDENCIES = [...]` list")
    for name, version in bundled.items():
        literal = requirement_literal(name).search(block.group("body"))
        if literal is None:
            entries.append({"file": setup_rel, "name": name, "wanted": version, "kind": "absent", "current": "", "ok": True,
                            "note": "not a coprocessor dependency: nothing to pin"})
        elif literal.group("spec").startswith("=="):
            current = literal.group("spec")
            entries.append({"file": setup_rel, "name": name, "wanted": version, "kind": "pin", "current": current,
                            "ok": current == f"=={version}", "note": "pinned exactly (shared with the lib)"})
        else:
            entries.append({"file": setup_rel, "name": name, "wanted": version, "kind": "range", "current": literal.group("spec"),
                            "ok": False, "note": "a shared package must be pinned exactly (`==`) in the coprocessor: rewrite it by hand"})
    return entries


def print_pins(entries: list[dict]) -> None:
    width_file = max(len(e["file"]) for e in entries)
    width_req = max(len(e["name"] + e["current"]) for e in entries)
    print(f"isaac-record: the pins {RECORD.relative_to(ROOT).as_posix()} implies")
    for e in entries:
        requirement = e["name"] + e["current"]
        if e["ok"]:
            verdict = "OK" if e["kind"] != "absent" else "--"
        elif e["kind"] == "pin":
            verdict = f"CHANGE to {e['name']}=={e['wanted']}"
        else:
            verdict = f"MISMATCH: the record says {e['wanted']}"
        print(f"  {e['file']:<{width_file}}  {requirement:<{width_req}}  {verdict}  ({e['note']})")


def rewrite_pin(path: Path, block: re.Pattern, name: str, wanted: str) -> bool:
    """Replace the version inside the one `"name==<old>"` literal of the block in `path`; True when the file changed."""
    text = read_literal_file(path)
    match = block.search(text)
    if match is None:
        return False

    def replace(m: re.Match) -> str:
        if not m.group("spec").startswith("=="):
            return m.group(0)
        return f"{m.group('quote')}{m.group('name')}=={wanted}{m.group('quote')}"

    body = requirement_literal(name).sub(replace, match.group("body"), count=1)
    if body == match.group("body"):
        return False
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text[:match.start("body")] + body + text[match.end("body"):])
    return True


def apply_pins(entries: list[dict]) -> int:
    """Rewrite the `pin` entries that disagree, report, and return the number of entries still to be fixed by hand."""
    blocks = {LIB_PYPROJECT.relative_to(ROOT).as_posix(): (LIB_PYPROJECT, LIB_USD_EXTRA_BLOCK),
              COPROCESSOR_SETUP.relative_to(ROOT).as_posix(): (COPROCESSOR_SETUP, COPROCESSOR_DEPENDENCIES_BLOCK)}
    changed = 0
    for e in entries:
        if e["kind"] == "pin" and not e["ok"]:
            path, block = blocks[e["file"]]
            if rewrite_pin(path, block, e["name"], e["wanted"]):
                changed += 1
                print(f"isaac-record: {e['file']}: {e['name']}{e['current']} -> {e['name']}=={e['wanted']}")
    if changed:
        print(f"isaac-record: {changed} pin{'s' if changed != 1 else ''} rewritten")
    else:
        print("isaac-record: every `==` pin already agrees with the record; nothing written")
    left = [e for e in entries if not e["ok"] and e["kind"] != "pin"]
    for e in left:
        print(f"isaac-record: BY HAND: {e['file']}: {e['name']}{e['current']} does not admit the record's"
              f" {e['wanted']}: {e['note']}")
    return len(left)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="diff the generated record against the committed one; write nothing")
    mode.add_argument("--constraints", action="store_true", help="render isaac-constraints.txt from the committed record")
    mode.add_argument("--get", metavar="KEY", help="print one value of the committed record (e.g. isaac_sim.version)")
    mode.add_argument("--platforms", action="store_true", help="print the platforms the extension ships for, space-separated")
    mode.add_argument("--pins", action="store_true", help="print the pins the committed record implies and whether each tracked file agrees; exit 1 on a disagreement")
    mode.add_argument("--apply-pins", action="store_true", help="rewrite the literal `==` pins that disagree with the committed record (never a lib range)")
    parser.add_argument("--isaac-sim", metavar="DIR", type=Path, default=None, help="the Isaac Sim install (default: ise/isaac-sim)")
    parser.add_argument("--root", metavar="DIR", type=Path, default=None, help="the repository root to work in (default: this checkout)")
    args = parser.parse_args(argv)
    if args.root is not None:
        set_root(args.root.resolve())
    if args.isaac_sim is None:
        args.isaac_sim = ISAAC_SIM

    if args.pins or args.apply_pins:
        entries = implied_pins(load_record())
        print_pins(entries)
        if args.apply_pins:
            return 1 if apply_pins(entries) else 0
        if all(e["ok"] for e in entries):
            print("isaac-record: every pin agrees with the record")
            return 0
        print("isaac-record: pins disagree with the record (above): `--apply-pins` rewrites the `==` pins; a range is"
              " widened by hand (Extension Development > Upgrading Isaac Sim, step 3)")
        return 1
    if args.platforms:
        print(" ".join(PLATFORMS))
        return 0
    if args.get:
        value = load_record()
        for key in args.get.split("."):
            value = value[key]
        print(value)
        return 0
    if args.constraints:
        write_constraints(load_record())
        return 0

    text = generate(args.isaac_sim)
    committed = RECORD.read_text(encoding="utf-8").replace("\r\n", "\n") if RECORD.is_file() else ""
    if args.check:
        if text == committed:
            print(f"isaac-record: {RECORD.relative_to(ROOT).as_posix()} is up to date with the installed Isaac Sim")
            return 0
        sys.stdout.writelines(difflib.unified_diff(
            committed.splitlines(keepends=True), text.splitlines(keepends=True),
            fromfile="committed isaac-sim.toml", tofile="installed Isaac Sim"))
        print("isaac-record: the installed Isaac Sim differs from the committed record (above). Nothing was written:"
              " `make isaac-record` rewrites the record, and committing that is the decision to support this"
              " version (Extension Development > Upgrading Isaac Sim).")
        return 1
    RECORD.write_text(text, encoding="utf-8", newline="\n")
    print(f"isaac-record: {'updated' if text != committed else 'unchanged'} {RECORD.relative_to(ROOT).as_posix()}")
    write_constraints(load_record())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (FileNotFoundError, RuntimeError, ValueError, KeyError) as ex:
        print(f"isaac-record: error: {ex}", file=sys.stderr)
        sys.exit(2)
