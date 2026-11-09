#!/usr/bin/env python3
"""Run the code-quality tools over the three code trees and count their findings (root `make quality`).

The tools are configured but NOT enforced (ADR-0046, the user, 2026-11-04): the code does not meet their
requirements yet, and enabling a tool means fixing its findings first. So there are two modes:

    quality.py --report [--enforced "ruff mypy"]   every tool, exit 0 ALWAYS (`make quality`): each tool's output,
                                                   then one table of finding counts per tool and tree
    quality.py TOOL...                             those tools, exit 1 when any of them reports findings
                                                   (`make quality-<tool>`: the target `QUALITY_ENFORCE` adds to
                                                   `make check`)
    quality.py --list                              the tool names

Tools and what counts as a finding (the tool's own exit status decides pass or fail; the count is informational):
    ruff         `ruff check` findings + files `ruff format --check` would change, per tree (root ruff.toml)
    mypy         errors, per package (iss/pyproject.toml, iscp/pyproject.toml; the extension is not configured:
                 its imports are Isaac Sim's, whose stubs are not in any venv)
    vulture      dead-code lines (root pyproject.toml, [tool.vulture])
    bandit       issues (root pyproject.toml, [tool.bandit]; tests are excluded)
    interrogate  functions and classes without a docstring; fails below the threshold ([tool.interrogate])
    radon        blocks with cyclomatic complexity rank C or worse and modules with maintainability rank C
                 (radon lists them; xenon, radon's threshold front-end, decides pass or fail with the same limits)
    audit        known vulnerabilities (pip-audit) in the lib's and the coprocessor's dev venvs, in the extension's
                 prebundled packages and in the docs tooling; needs network access (the advisory database)
    deptry       declared-vs-used dependency issues, per package ([tool.deptry])
    imports      broken import-linter contracts (root .importlinter)
    coverage     1 when the test coverage of a package is below its `fail_under` ([tool.coverage.report])

Each tool runs from a development venv (iss/venv-linux or iscp/venv-linux on Linux, the venv-windows ones on
Windows; `make dev` / `dev.bat` create them with the tools from the `dev` extras): the tree-wide tools from the
lib's, the per-package ones from their package's, import-linter from the coprocessor's (the only venv with both
packages). Paths printed by the tools are relative to the repository root, nothing machine-specific is written.

Docs: Extension Development > Code Quality. Only the standard library (Python 3.9+).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ISS = ROOT / "iss"
ISCP = ROOT / "iscp"
ISE = ROOT / "ise" / "exts" / "amt.dtp.ise"
EXTENSION_SOURCE = ISE / "amt"
TREES = {"iss": ISS / "src", "iscp": ISCP / "src", "ise": EXTENSION_SOURCE}
PACKAGES = {"iss": ISS, "iscp": ISCP}

TOOLS = ["ruff", "mypy", "vulture", "bandit", "interrogate", "radon", "audit", "deptry", "imports", "coverage"]

# radon / xenon thresholds (no config file: xenon takes them on the command line, radon's listing uses the same)
CC_MAX_BLOCK = "B"     # a block worse than B (rank C+) is a finding
CC_MAX_AVERAGE = "A"   # the average complexity per tree must stay A
MI_MAX_MODULE = "B"    # a module with maintainability rank C is a finding


@dataclass
class Row:
    tool: str
    tree: str
    findings: int | None   # None: not applicable / not configured
    detail: str
    failed: bool


def venv_bin(package: Path, tool: str) -> Path:
    """The tool's executable in the package's development venv for this OS (ADR-0029 names)."""
    if os.name == "nt":
        path = package / "venv-windows" / "Scripts" / f"{tool}.exe"
    else:
        path = package / "venv-linux" / "bin" / tool
    if not path.exists():
        kind = "dev.bat" if os.name == "nt" else "make dev"
        sys.exit(f"quality: {rel(path)} is missing: run `{kind}` at the repository root first "
                 f"(it installs the tools from the `dev` extras)")
    return path


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def run(args: list, cwd: Path = ROOT, env: dict | None = None) -> tuple[int, str]:
    """Run a tool, echo its output (stdout and stderr merged, indented), return (exit code, output)."""
    print(f"$ {' '.join(rel(Path(a)) if isinstance(a, Path) else str(a) for a in args)}"
          + (f"   (in {rel(cwd)})" if cwd != ROOT else ""))
    full_env = dict(os.environ)
    full_env["PYTHONIOENCODING"] = "utf-8"
    full_env.setdefault("PYTHONUTF8", "1")
    if env:
        full_env.update(env)
    proc = subprocess.run([str(a) for a in args], cwd=str(cwd), env=full_env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace")
    text = proc.stdout or ""
    for line in text.splitlines():
        print("  " + line)
    return proc.returncode, text


def last_int(pattern: str, text: str, default: int = 0) -> int:
    matches = re.findall(pattern, text)
    return int(matches[-1]) if matches else default


# ----------------------------------------------------------------------------------------------------------- tools
def tool_ruff() -> list[Row]:
    ruff = venv_bin(ISS, "ruff")
    rows = []
    for name, tree in {"iss": ISS, "iscp": ISCP, "ise": ISE}.items():
        code, out = run([ruff, "check", "--output-format", "concise", tree])
        lint = last_int(r"Found (\d+) error", out) if code != 0 else 0
        fcode, fout = run([ruff, "format", "--check", "--output-format", "concise", tree])
        fmt = last_int(r"(\d+) files? would be reformatted", fout) if fcode != 0 else 0
        rows.append(Row("ruff", name, lint + fmt, f"lint {lint}, format {fmt} file(s)", code != 0 or fcode != 0))
    return rows


def tool_mypy() -> list[Row]:
    rows = []
    for name, package in PACKAGES.items():
        code, out = run([venv_bin(package, "mypy")], cwd=package)
        errors = last_int(r"Found (\d+) error", out) if code != 0 else 0
        rows.append(Row("mypy", name, errors, f"{errors} error(s)", code != 0))
    rows.append(Row("mypy", "ise", None, "not configured: the extension imports Isaac Sim, no stubs in a venv", False))
    return rows


def tool_vulture() -> list[Row]:
    code, out = run([venv_bin(ISS, "vulture")])
    rows = []
    for name, tree in TREES.items():
        prefix = rel(tree) + "/"
        count = sum(1 for line in out.splitlines() if line.replace("\\", "/").startswith(prefix))
        rows.append(Row("vulture", name, count, f"{count} dead-code line(s)", code != 0 and count > 0))
    return rows


def tool_bandit() -> list[Row]:
    code, out = run([venv_bin(ISS, "bandit"), "-c", ROOT / "pyproject.toml", "-q", "-f", "json",
                     "-r", *TREES.values()])
    results = []
    try:
        start = out.index("{")
        results = json.loads(out[start:]).get("results", [])
    except (ValueError, json.JSONDecodeError):
        print("  quality: could not parse bandit's JSON output")
    for item in results:
        print(f"  {rel(Path(item['filename']))}:{item['line_number']}: {item['test_id']} "
              f"[{item['issue_severity']}/{item['issue_confidence']}] {item['issue_text']}")
    rows = []
    for name, tree in TREES.items():
        prefix = rel(tree) + "/"
        count = sum(1 for item in results if rel(Path(item["filename"])).startswith(prefix))
        rows.append(Row("bandit", name, count, f"{count} issue(s)", count > 0))
    if code not in (0, 1):
        rows.append(Row("bandit", "-", None, f"bandit exited {code}", True))
    return rows


def tool_interrogate() -> list[Row]:
    rows = []
    for name, tree in TREES.items():
        code, out = run([venv_bin(ISS, "interrogate"), "-c", ROOT / "pyproject.toml", tree])
        # interrogate's table columns: Total, Miss, Cover, Cover%
        match = re.search(r"TOTAL\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([\d.]+)%", out)
        if match:
            total, missing, covered, percent = match.groups()
            detail = f"{missing} of {total} without a docstring ({percent} % covered)"
            rows.append(Row("interrogate", name, int(missing), detail, code != 0))
        else:
            rows.append(Row("interrogate", name, None, "no TOTAL line in the output", True))
    return rows


def tool_radon() -> list[Row]:
    radon = venv_bin(ISS, "radon")
    xenon = venv_bin(ISS, "xenon")
    rows = []
    for name, tree in TREES.items():
        _, cc = run([radon, "cc", "-s", "-n", "C", "--total-average", tree])
        blocks = len(re.findall(r"^\s+[FMC] \d+:\d+ ", cc, re.M))
        _, mi = run([radon, "mi", "-s", "-n", "C", tree])
        modules = len([line for line in mi.splitlines() if " - C " in line])
        average = re.search(r"Average complexity: ([A-F]) \(([\d.]+)\)", cc)
        code, _ = run([xenon, "--max-absolute", CC_MAX_BLOCK, "--max-modules", MI_MAX_MODULE,
                       "--max-average", CC_MAX_AVERAGE, tree])
        detail = f"{blocks} block(s) rank C+, {modules} module(s) MI rank C"
        if average:
            detail += f", average {average.group(1)} ({average.group(2)})"
        rows.append(Row("radon", name, blocks + modules, detail, code != 0))
    return rows


def tool_audit() -> list[Row]:
    rows = []
    for name, package in PACKAGES.items():
        code, out = run([venv_bin(package, "pip-audit"), "--skip-editable", "--progress-spinner", "off"])
        found = last_int(r"Found (\d+) known vulnerabilit", out)
        rows.append(Row("audit", f"{name} venv", found, f"{found} known vulnerabilit(y/ies)", code != 0))
    pip_audit = venv_bin(ISS, "pip-audit")
    for name, requirements in {"ise prebundle": ISE / "config" / "requirements.txt",
                               "docs": ROOT / "docs" / "requirements.txt"}.items():
        code, out = run([pip_audit, "--no-deps", "--progress-spinner", "off", "-r", requirements])
        found = last_int(r"Found (\d+) known vulnerabilit", out)
        rows.append(Row("audit", name, found, f"{found} known vulnerabilit(y/ies)", code != 0))
    return rows


def tool_deptry() -> list[Row]:
    rows = []
    for name, package in PACKAGES.items():
        args = [venv_bin(package, "deptry"), "."]
        if name == "iscp":
            args += ["--config", deptry_config_for_dynamic_dependencies(package, "amt-dtp-iscp").name]
        code, out = run(args, cwd=package)
        issues = last_int(r"Found (\d+) dependency issue", out) if code != 0 else 0
        rows.append(Row("deptry", name, issues, f"{issues} issue(s)", code != 0))
    return rows


def deptry_config_for_dynamic_dependencies(package: Path, distribution: str) -> Path:
    """A pyproject.toml for deptry's `--config` when the package's dependencies are dynamic (the coprocessor's come
    from setup.py, which deptry cannot read: it expects `[tool.setuptools.dynamic] dependencies = {file = ...}`).
    The generated file (gitignored, next to the real one) states `[project] dependencies` from the editable
    install's metadata, the `dev` extra as the development group, and copies the `[tool.deptry]` tables verbatim."""
    python = venv_bin(package, "python")
    _, requires = run([python, "-c",
                       f"import importlib.metadata as m; print('\\n'.join(m.requires('{distribution}') or []))"],
                      cwd=package)
    dependencies, dev = [], []
    for line in requires.splitlines():
        line = line.strip()
        if not line:
            continue
        requirement, _, marker = line.partition(";")
        if "extra ==" not in marker:
            dependencies.append(requirement.strip())
        elif 'extra == "dev"' in marker:
            dev.append(requirement.strip())
    source = (package / "pyproject.toml").read_text(encoding="utf-8").splitlines()
    deptry_tables, keep = [], False
    for line in source:
        if line.startswith("["):
            keep = line.startswith("[tool.deptry")
        if keep:
            deptry_tables.append(line)
    text = (
        "# GENERATED by .github/scripts/quality.py for deptry (`make quality-deptry`): the dynamic dependencies\n"
        "# from the editable install's metadata, plus the [tool.deptry] tables of pyproject.toml. Gitignored.\n"
        f'[project]\nname = "{distribution}"\ndependencies = [\n'
        + "".join(f'    "{d}",\n' for d in dependencies) + "]\n\n[project.optional-dependencies]\ndev = [\n"
        + "".join(f'    "{d}",\n' for d in dev) + "]\n\n" + "\n".join(deptry_tables) + "\n"
    )
    path = package / ".deptry-pyproject.toml"
    path.write_text(text, encoding="utf-8")
    return path


def tool_imports() -> list[Row]:
    # The extension folder on the path, so `amt.dtp.ise` is a root package (grimp parses it, never imports it)
    code, out = run([venv_bin(ISCP, "lint-imports"), "--config", ROOT / ".importlinter"],
                    env={"PYTHONPATH": str(ISE)})
    kept = last_int(r"Contracts: (\d+) kept", out)
    broken = last_int(r"(\d+) broken", out)
    if code != 0 and not re.search(r"Contracts: \d+ kept", out):
        return [Row("imports", "lib, coprocessor", None, "import-linter did not run (see its output)", True)]
    return [Row("imports", "lib, coprocessor", broken, f"{kept} contract(s) kept, {broken} broken", code != 0)]


def tool_coverage() -> list[Row]:
    rows = []
    for name, package in PACKAGES.items():
        code, out = run([venv_bin(package, "pytest"), "--cov", "--cov-report=term-missing:skip-covered",
                         "-q", "-p", "no:cacheprovider", "tests"], cwd=package)
        total = re.search(r"^TOTAL\s+.*?\s(\d+(?:\.\d+)?)%", out, re.M)
        threshold = re.search(r"FAIL Required test coverage of (\d+(?:\.\d+)?)%", out)
        percent = total.group(1) if total else "?"
        detail = f"{percent} % covered" + (f" (below the {threshold.group(1)} % threshold)" if threshold else "")
        if not total:
            detail = "no coverage total in the output (tests failed to run?)"
        rows.append(Row("coverage", name, 1 if (code != 0) else 0, detail, code != 0))
    return rows


RUNNERS = {
    "ruff": tool_ruff, "mypy": tool_mypy, "vulture": tool_vulture, "bandit": tool_bandit,
    "interrogate": tool_interrogate, "radon": tool_radon, "audit": tool_audit, "deptry": tool_deptry,
    "imports": tool_imports, "coverage": tool_coverage,
}


# ---------------------------------------------------------------------------------------------------------- report
def print_table(rows: list[Row], enforced: set) -> None:
    header = ("tool", "tree", "findings", "status", "enforced", "detail")
    table = [header] + [
        (r.tool, r.tree, "n/a" if r.findings is None else str(r.findings),
         "FAIL" if r.failed else "ok", "yes" if r.tool in enforced else "no", r.detail)
        for r in rows
    ]
    widths = [max(len(row[i]) for row in table) for i in range(len(header) - 1)]
    print()
    print("quality: findings per tool and tree (nothing here fails `make quality`; `make quality-<tool>` does)")
    for i, row in enumerate(table):
        print("  " + "  ".join(cell.ljust(widths[j]) for j, cell in enumerate(row[:-1])) + "  " + row[-1])
        if i == 0:
            print("  " + "  ".join("-" * w for w in widths) + "  " + "-" * 6)
    print()
    print(f"quality: {len(rows)} rows, {sum(1 for r in rows if r.failed)} would fail; enforced by `make check` now: "
          + (" ".join(sorted(enforced)) or "none")
          + " (QUALITY_ENFORCE in the root makefile)")


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tools", nargs="*", help=f"one or more of: {' '.join(TOOLS)}")
    parser.add_argument("--report", action="store_true", help="run every tool and exit 0 whatever they find")
    parser.add_argument("--enforced", default="", help="space-separated tool names to mark enforced in the table")
    parser.add_argument("--list", action="store_true", help="print the tool names and exit")
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(TOOLS))
        return 0
    unknown = [t for t in args.tools if t not in TOOLS]
    if unknown:
        parser.error(f"unknown tool(s): {' '.join(unknown)}; known: {' '.join(TOOLS)}")
    tools = TOOLS if args.report or not args.tools else args.tools
    enforced = set(args.enforced.split())
    rows: list[Row] = []
    for tool in tools:
        print(f"\n==== {tool} " + "=" * (100 - len(tool)))
        rows.extend(RUNNERS[tool]())
    print_table(rows, enforced)
    if args.report:
        return 0
    failed = sorted({r.tool for r in rows if r.failed})
    if failed:
        print(f"quality: findings in {' '.join(failed)} (see above)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
