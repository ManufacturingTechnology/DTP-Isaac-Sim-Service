#!/usr/bin/env python3
"""Tier 3: run Isaac Sim headless with the extension and check it (`make isaac-test`, `isaac-test.bat`).

The one test that needs the real thing (build spec `docs/agents/Specs/repository-and-build.md` §11 Tier 3,
§13, §14 check 6, §6 I4; ADR-0042): it runs on a developer machine with a GPU and the `ise/isaac-sim` link, never in
CI, by a developer before a release PR on each platform that ships a platform zip, or by an agent on request. It is
slow (minutes: Isaac Sim's start-up, the shader cache on a first headless start) and it owns ports 8011-8014 while it
runs.

    isaac-test.py                 test the CHECKOUT's extension folder (ise/exts): the extension as `make dev` /
                                  `dev.bat` or a `make build` left it (after `dev` the coprocessor is the development
                                  venv; after `build` it is the bundle)
    isaac-test.py ZIP             test a BUILT extension zip (dist/amt_dtp_ise-<v>-<os>-<arch>.zip or the unbundled
                                  one): unzipped into the output folder (its root folder is amt.dtp.ise-<v>,
                                  ADR-0044) and loaded from there
    isaac-test.py --timeout SEC   kill Isaac Sim after SEC seconds (default 900) and fail
    isaac-test.py --out DIR       the output folder (default ise/build/isaac-test, gitignored; wiped first)
    isaac-test.py --isaac-sim DIR use DIR instead of the `ise/isaac-sim` link
    isaac-test.py --app FILE.kit  the Kit app file to run (default apps/isaacsim.exp.full.kit, the one isaac-sim.bat /
                                  isaac-sim.sh start)

WHAT IT DOES
    1. Refuses when the link (or `--isaac-sim`) has no Kit executable, or when something already listens on a port
       of 8011-8014 (another Isaac Sim, or a coprocessor left behind): the run would test that, not this.
    2. Launches `<isaac-sim>/kit/kit.exe <app> --no-window --ext-folder <folder> --enable amt.dtp.ise --exec
       isaac-test-kit.py ...` (the Linux binary is `kit/kit`) with the user's Kit settings left alone
       (`--/app/settings/loadUserConfig=0 --/app/settings/persistent=0`: the user's own extension folders, which may
       hold another copy of the extension, are not searched, and nothing is written to their user.config.json),
       Kit's log written to the output folder (`--/log/file`, at Info level so the extension's lines are in it), and
       the extension's configuration file pointed at a fresh one in the output folder (`AMT_DTP_ISE_CONFIG_PATH`),
       so the defaults apply (the coprocessor autostarts, the kinematics service on 8014) whatever the developer's
       own configuration says. The same flags NVIDIA's own headless warm-up script uses, otherwise. The extension is
       enabled by NAME (`--enable amt.dtp.ise`): the folder under test is the only extension folder on the path that
       holds it, so Kit has one version to take. Were several on one path (the checkout's ise/exts and an unzipped
       release, say), Kit would pick by its own version ordering and the full id, `--enable amt.dtp.ise-<version>`,
       is what pins one; here that is never needed.
    3. `isaac-test-kit.py` (next to this file) runs inside Kit: the checks it documents, written to `result.json`,
       then it asks Kit to quit. This process waits with the timeout and kills the whole process tree if it is
       exceeded.
    4. Reads `result.json` and Kit's log: the launch path the extension took for the coprocessor (its "Starting the
       coprocessor from the ..." line: the development venv, the bundle on Isaac Sim's interpreter, or the
       first-start install) for the summary, and, only when the check script wrote no `coprocessor-launch` verdict
       of its own (it measures the first and a second start from the launcher's own clock, ADR-0053; it is missing
       when the script died early), when the coprocessor answered, against the first-start budget for that path:
       30 s from a bundle (spec §14), 180 s otherwise. Then prints the summary, one line per check, the log's path,
       and exits 1 on any FAIL (2 when the run itself could not happen).

The output folder keeps `kit.log`, `console.log` (Kit's stdout and stderr), `result.json`, the configuration file
the run used and, for a zip, the unzipped extension (`exts/amt.dtp.ise-<v>/`). It is gitignored (`ise/build/`, kept by `clean`,
removed by `distclean`); anything copied out of it into a report must be redacted of paths and usernames first
(AGENTS.md). Only the standard library (Python 3.11+); on Windows `isaac-test.bat` runs this with Isaac Sim's own
interpreter, so no system Python is needed.

A pass is not recorded anywhere in the repository (ADR-0047): say in the PR, or in the release notes for a run from
a platform zip, which platforms the run covered (user docs: Extension Development > Contributing, > Build and
Release).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ISAAC_SIM = ROOT / "ise" / "isaac-sim"
EXTS = ROOT / "ise" / "exts"
OUT = ROOT / "ise" / "build" / "isaac-test"
KIT_SCRIPT = Path(__file__).resolve().with_name("isaac-test-kit.py")
EXT_NAME = "amt.dtp.ise"
PORTS = {8011: "Isaac Sim's API", 8012: "the Management API", 8013: "the coprocessor", 8014: "the kinematics service"}
DEFAULT_APP = "apps/isaacsim.exp.full.kit"

# The coprocessor's time budgets per launch path (seconds from the extension's "Starting the coprocessor" line to the
# first answer), for the FIRST start, used only when the check script left no verdict of its own: the bundle needs no
# install and no network, but a freshly unpacked one pays once for its first read (spec §14 check 6, ADR-0053)
BUDGET_BUNDLE_S = 30.0
BUDGET_OTHER_S = 180.0
# Kit's log: `2026-11-03T14:22:23Z [94,962ms] [Info] [channel] message`
_STAMP = re.compile(r"\[([\d,]+)ms\]")
_STARTING = re.compile(r"Starting the coprocessor from the (.+?): ")
# The extension's first contact with the coprocessor, whichever way the comparison went (service/coprocessor.py)
_VERSION_LINE = re.compile(r"Coprocessor version (\S+) (\(matches the extension\)|differs from the extension's)")
_MARKER = re.compile(r"\[isaac-test\] coprocessor answered .* at ([\d.]+) s after app start")
# The extension's logger tags its levels [INF] / [WAR] / [ERR] (its IsaacSink); Kit echoes the console copy of the
# same line with ANSI colors around the tag, which this does not match, so each warning is counted once
_ENV_WARNING = re.compile(r"\[WAR\].*config/isaac-sim\.toml")
_STARTUP_ERROR = re.compile(r"Exception (initializing|starting) \w+ service|Failed to startup python extension")


def rel(path: Path) -> str:
    """A path for the console: relative to the repository root when it is inside it."""
    try:
        return str(path.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def kit_executable(isaac_sim: Path) -> Path | None:
    for candidate in (isaac_sim / "kit" / "kit.exe", isaac_sim / "kit" / "kit"):
        if candidate.is_file():
            return candidate
    return None


def listening(port: int) -> bool:
    """Whether something accepts connections on 127.0.0.1:port."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def unzip_extension(zip_path: Path, out: Path) -> tuple[Path, Path]:
    """Unzip a built extension zip into `out/exts/` and return (that folder, the extension folder inside it). The
    first is a Kit extension search folder; the zip's root is `amt.dtp.ise-<version>/` (ADR-0044; the unversioned
    `amt.dtp.ise/` of a zip built before it is accepted too). Members that would land outside the folder are
    refused."""
    folder = out / "exts"
    folder.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.namelist():
            target = (folder / member).resolve()
            if folder.resolve() not in (target, *target.parents):
                raise ValueError(f"{zip_path.name}: member {member!r} would land outside the output folder")
        archive.extractall(folder)
    roots = sorted(p for p in folder.iterdir()
                   if p.is_dir() and (p.name == EXT_NAME or p.name.startswith(EXT_NAME + "-")))
    if len(roots) != 1 or not (roots[0] / "config" / "extension.toml").is_file():
        raise ValueError(f"{zip_path.name} holds no single {EXT_NAME}-<version>/config/extension.toml at its root"
                         f" (found: {[p.name for p in roots] or 'nothing'})")
    return folder, roots[0]


def kill_tree(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except OSError:
            process.kill()
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass


def launch(kit: Path, app: Path, exts: Path, ext_dir: Path, out: Path, timeout_s: float) -> tuple[int | None, float]:
    """Run Kit to completion (or the timeout); returns (exit code or None when killed, seconds it ran). `exts` is the
    search folder passed to Kit, `ext_dir` the extension folder inside it that the checks expect to be loaded."""
    log = out / "kit.log"
    console = out / "console.log"
    args = [
        str(kit), str(app),
        "--no-window",
        "--ext-folder", str(exts),
        "--enable", EXT_NAME,
        "--/app/settings/loadUserConfig=0",
        "--/app/settings/persistent=0",
        "--/app/hangDetector/enabled=0",
        "--/app/fastShutdown=1",
        "--/app/file/ignoreUnsavedStage=1",
        "--/crashreporter/skipOldDumpUpload=1",
        "--/structuredLog/enable=0",
        f"--/log/file={log}",
        "--/log/fileLogLevel=Info",
        "--/log/flushStandardStreamOutput=1",
        "--exec", str(KIT_SCRIPT),
    ]
    env = os.environ.copy()
    env["AMT_DTP_ISAAC_TEST_OUT"] = str(out)
    env["AMT_DTP_ISAAC_TEST_EXTS"] = str(exts)
    env["AMT_DTP_ISAAC_TEST_EXT_PATH"] = str(ext_dir)
    env["AMT_DTP_ISE_CONFIG_PATH"] = str(out / "config.json")
    (out / "command.txt").write_text(" ".join(args) + "\n", encoding="utf-8")
    print(f"isaac-test: launching {rel(kit)} {app.name} --no-window --ext-folder {rel(exts)} --enable {EXT_NAME}"
          f" --exec {rel(KIT_SCRIPT)} (timeout {timeout_s:.0f} s; log {rel(log)})", flush=True)
    started = time.monotonic()
    with console.open("wb") as sink:
        process = subprocess.Popen(args, cwd=str(kit.parent), env=env, stdout=sink, stderr=subprocess.STDOUT,
                                   start_new_session=(sys.platform != "win32"))
        try:
            code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            print(f"isaac-test: Isaac Sim did not exit within {timeout_s:.0f} s; killing its process tree", flush=True)
            kill_tree(process)
            code = None
    return code, time.monotonic() - started


def read_log(log: Path) -> dict:
    """What the summary needs from Kit's log: the coprocessor's launch path and the time it took to answer, the
    extension's environment warnings, and start-up errors."""
    info: dict = {"source": None, "started_s": None, "answered_s": None, "env_warnings": [], "errors": []}
    if not log.is_file():
        return info
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        stamp = _STAMP.search(line)
        at = int(stamp.group(1).replace(",", "")) / 1000.0 if stamp else None
        if (m := _STARTING.search(line)) and info["source"] is None:
            info["source"], info["started_s"] = m.group(1), at
        elif _VERSION_LINE.search(line) and info["answered_s"] is None:
            info["answered_s"] = at
        elif (m := _MARKER.search(line)) and info["answered_s"] is None:
            info["answered_s"] = float(m.group(1))
        elif _ENV_WARNING.search(line):
            info["env_warnings"].append(line.split("[WAR]", 1)[1].strip())
        elif _STARTUP_ERROR.search(line):
            info["errors"].append(line.strip())
    return info


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("zip", nargs="?", type=Path, help="a built extension zip to test instead of ise/exts")
    parser.add_argument("--timeout", type=float, default=900.0, metavar="SEC", help="kill Isaac Sim after SEC seconds (default 900)")
    parser.add_argument("--out", type=Path, default=OUT, metavar="DIR", help="the output folder (default ise/build/isaac-test)")
    parser.add_argument("--isaac-sim", type=Path, default=ISAAC_SIM, metavar="DIR", help="the Isaac Sim install (default: ise/isaac-sim)")
    parser.add_argument("--app", default=DEFAULT_APP, metavar="FILE.kit", help=f"the Kit app file, relative to the install (default {DEFAULT_APP})")
    args = parser.parse_args(argv)

    # 1. The guards
    kit = kit_executable(args.isaac_sim)
    if kit is None:
        print(f"isaac-test: no Kit executable under {rel(args.isaac_sim)}/kit/. Link your Isaac Sim install first:\n"
              f"  Linux:   ln -s <Isaac Sim install directory> ise/isaac-sim\n"
              f"  Windows: mklink /D ise\\isaac-sim <Isaac Sim install directory>   (or mklink /J, which needs no privilege)",
              file=sys.stderr)
        return 2
    app = args.isaac_sim / args.app
    if not app.is_file():
        print(f"isaac-test: no app file {rel(app)}", file=sys.stderr)
        return 2
    busy = [port for port in PORTS if listening(port)]
    if busy:
        print("isaac-test: refusing to run: something already listens on "
              + ", ".join(f"{port} ({PORTS[port]})" for port in busy)
              + "; close the running Isaac Sim (and any coprocessor left behind) first", file=sys.stderr)
        return 2
    if args.zip is not None and not args.zip.is_file():
        print(f"isaac-test: no such zip: {args.zip}", file=sys.stderr)
        return 2

    # 2. The output folder and the extension folder under test
    out = args.out.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    if args.zip is not None:
        try:
            exts, ext_dir = unzip_extension(args.zip.resolve(), out)
        except (zipfile.BadZipFile, ValueError, OSError) as ex:
            print(f"isaac-test: {ex}", file=sys.stderr)
            return 2
        print(f"isaac-test: testing {args.zip.name}, unzipped into {rel(ext_dir)}", flush=True)
    else:
        exts = EXTS
        ext_dir = exts / EXT_NAME
        if not (ext_dir / "config" / "extension.toml").is_file():
            print(f"isaac-test: no {EXT_NAME} under {rel(exts)}", file=sys.stderr)
            return 2
        print(f"isaac-test: testing the checkout's extension folder {rel(ext_dir)}", flush=True)

    # 3. The run
    code, took = launch(kit, app, exts, ext_dir, out, args.timeout)

    # 4. The verdict
    checks: dict[str, dict] = {}
    result = out / "result.json"
    if result.is_file():
        checks = json.loads(result.read_text(encoding="utf-8")).get("checks", {})
    if not checks:
        checks["isaac-test-kit"] = {"status": "FAIL", "note": (
            f"the check script wrote no result.json: Isaac Sim "
            + ("was killed at the timeout" if code is None else f"exited with code {code}")
            + " before it ran or finished; read the log")}
    log_info = read_log(out / "kit.log")
    source = log_info["source"]
    api = checks.get("api-coprocessor")
    if api and api["status"] == "SKIP" and source and source != "development venv":
        # Only the development venv's editable install lacks the build's VERSION file; from the bundle or the
        # first-start install an unversioned coprocessor is a packaging fault
        api["status"] = "FAIL"
        api["note"] = f"launched from the {source}, not the development venv, yet unversioned: {api['note']}"
    if "coprocessor-launch" in checks:
        pass  # the check script measured it from the launcher's own clock
    elif api and api["status"] in ("PASS", "SKIP"):
        budget = BUDGET_BUNDLE_S if source and source.startswith("bundle") else BUDGET_OTHER_S
        if source is None or log_info["started_s"] is None:
            checks["coprocessor-launch"] = {"status": "FAIL", "note":
                "Kit's log has no 'Starting the coprocessor from the ...' line, so the launch path and its start time"
                " are unknown (is the extension's Info logging reaching the log?)"}
        elif log_info["answered_s"] is None:
            checks["coprocessor-launch"] = {"status": "FAIL", "note":
                f"launched from the {source} at {log_info['started_s']:.1f} s, but the log shows no answer time"}
        else:
            elapsed = log_info["answered_s"] - log_info["started_s"]
            ok = elapsed <= budget
            checks["coprocessor-launch"] = {"status": "PASS" if ok else "FAIL", "note":
                f"launched from the {source}; answered {elapsed:.1f} s after launch"
                f" (budget {budget:.0f} s for this path)"}
    elif source:
        checks["coprocessor-launch"] = {"status": "FAIL", "note": f"launched from the {source}, but it never answered"}
    if log_info["errors"]:
        checks["startup-errors"] = {"status": "FAIL", "note": "Kit's log reports: " + " | ".join(log_info["errors"][:3])}

    print()
    print(f"Tier 3 (Isaac Sim headless) on {rel(exts)}: {took:.0f} s" + ("" if code is not None else " (KILLED at the timeout)")
          + (f", Kit exit code {code}" if code is not None else ""))
    for name, check in checks.items():
        print(f"  {check['status']:4} {name:20} {check['note']}")
    for warning in log_info["env_warnings"]:
        print(f"  NOTE environment         {warning}")
    print(f"  log: {rel(out / 'kit.log')}  (console: {rel(out / 'console.log')}, result: {rel(result)})")
    failed = [name for name, check in checks.items() if check["status"] == "FAIL"]
    print(f"Tier 3: {'FAIL' if failed else 'PASS'} ({len(checks) - len(failed)} of {len(checks)} checks passed"
          + (f"; failed: {', '.join(failed)}" if failed else "") + ")")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
