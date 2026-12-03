"""The Tier 3 checks, run INSIDE Isaac Sim (Kit) by `isaac-test.py` through Kit's `--exec` (build spec
`docs/agents/Specs/repository-and-build.md` §11 Tier 3, §13, §14 check 6, §6 I4; ADR-0042).

`isaac-test.py` launches Kit headless with the extension enabled and this file as `--exec`; Kit runs it on its main
thread once the app is up. It checks, and writes to `$AMT_DTP_ISAAC_TEST_OUT/result.json` (one entry per check:
PASS, FAIL or SKIP with a note), then asks Kit to quit:

    extension       the extension is enabled, started (its instance exists) and loaded from the folder under test
                    ($AMT_DTP_ISAAC_TEST_EXT_PATH: exts/amt.dtp.ise in the checkout, exts/amt.dtp.ise-<version> from
                    a zip, ADR-0044), not from a copy on another search path
    lib             `amt.dtp.iss` imports from the extension's `pip_prebundle/`, and its version equals the
                    extension's (SKIP when the lib is the development link, whose version is `0.0.0+unknown`)
    record-isaac    the running Isaac Sim's release line equals the record's `isaac_sim.version`
    record-python   the running interpreter's major.minor equals the record's `isaac_sim.python`
    record-usd      `Usd.GetVersion()` equals the record's `isaac_sim.usd`
    platform        the running platform is one the record's `platforms` list says the extension ships for (the
                    record carries no per-platform tested status, ADR-0047: say in the PR or the release notes
                    which platforms this run covered)
    api-isaac       Isaac Sim's own API answers on port 8011 (`GET /docs`)
    api-management         the Management API answers on port 8012 and `GET /api/extension/version` equals the extension's version
    api-coprocessor the coprocessor answers `GET /api/application/version` on port 8013 with the extension's version
                    (SKIP when it answers `0.0.0`: an editable install without the build's VERSION file, which is
                    the development venv; `isaac-test.py` turns that into a FAIL for any other launch path, and
                    judges the time budget from Kit's log, which says which path was taken; this file only polls,
                    up to its deadline, and logs a marker when it gets the answer)
    api-kinematics  the kinematics service answers on port 8014 (`GET /api/docs`)
    coprocessor-launch   the coprocessor's FIRST start (the extension starts it in the background, ADR-0053): its
                    state becomes `ready`, within the budget of its launch path, measured by the launcher itself
                    from the launch of the process to its first answer: 30 s from a platform's bundle (a freshly
                    unpacked bundle pays once for its first read and its bytecode: about 12 s measured on Windows),
                    180 s from the development venv, 900 s for the first-start install of the unbundled zip (its
                    own timeout)
    coprocessor-restart  a SECOND start in the same session (stopped and started again through the extension's
                    service): `ready` within 10 s from a bundle, 30 s otherwise
    coprocessor-lost     the coprocessor's process is killed from outside: the launcher reports it (`failed`, `lost`)
                    within 15 s, and a restart through the service makes it `ready` again
    api-coprocessor-state  the Management API reports that state (`GET /api/extension/coprocessor` = `ready`)

Threading (AGENTS.md, `Reference/threading-model.md`): everything that touches Kit runs on Kit's loop, in short
steps of one coroutine; the HTTP polling runs on worker threads and the coroutine only sleeps while it waits. Only
the standard library plus Kit's and the extension's own modules; nothing is installed.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

import carb
import omni.kit.app

EXT_NAME = "amt.dtp.ise"
OUT = Path(os.environ.get("AMT_DTP_ISAAC_TEST_OUT", "."))
EXTS = os.environ.get("AMT_DTP_ISAAC_TEST_EXTS")
EXT_PATH = os.environ.get("AMT_DTP_ISAAC_TEST_EXT_PATH")  # the extension folder inside EXTS (set by isaac-test.py)
MARKER = "[isaac-test]"

READY_DEADLINE_S = 120.0   # for Kit to report the app ready and the extension to have started
API_DEADLINE_S = 60.0      # the three in-process APIs (they start on their own threads during the extension's start)
COPROCESSOR_DEADLINE_S = float(os.environ.get("AMT_DTP_ISAAC_TEST_COPROCESSOR_DEADLINE", "180"))
POLL_S = 0.5

_results: dict[str, dict] = {}


def _record(name: str, status: str, note: str) -> None:
    _results[name] = {"status": status, "note": note}
    (carb.log_warn if status == "FAIL" else carb.log_info)(f"{MARKER} {status} {name}: {note}")


def _ok(name: str, note: str) -> None:
    _record(name, "PASS", note)


def _fail(name: str, note: str) -> None:
    _record(name, "FAIL", note)


def _skip(name: str, note: str) -> None:
    _record(name, "SKIP", note)


def _get(url: str, timeout: float = 2.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace").strip()


def _poll(url: str, deadline_s: float, result: dict) -> None:
    """Worker thread: GET `url` every POLL_S until it answers or `deadline_s` passes; `result` gets `body`,
    `elapsed_s` (from the start of polling) and `answered_at` (time.monotonic()), or `error`."""
    started = time.monotonic()
    last_error = "no attempt made"
    while True:
        try:
            body = _get(url)
            now = time.monotonic()
            result.update(body=body, elapsed_s=now - started, answered_at=now)
            return
        except (urllib.error.URLError, OSError, ValueError) as ex:
            last_error = str(ex)
        if time.monotonic() - started > deadline_s:
            result.update(error=f"no answer within {deadline_s:.0f} s (last error: {last_error})")
            return
        time.sleep(POLL_S)


def _unquote(body: str) -> str:
    """A JSON string body (`"0.1.0a4"`) to its value; anything else unchanged."""
    try:
        value = json.loads(body)
        return value if isinstance(value, str) else body
    except ValueError:
        return body


async def _wait_for_extension(app, manager) -> str | None:
    """The enabled extension id, once the app is ready and the extension's instance exists (set at the end of its
    `on_startup`); None after READY_DEADLINE_S."""
    started = time.monotonic()
    while time.monotonic() - started < READY_DEADLINE_S:
        if app.is_app_ready() and manager.is_extension_enabled(EXT_NAME):
            try:
                from amt.dtp.ise.extension import get_amt_dtp_extension_instance  # noqa: PLC0415
                get_amt_dtp_extension_instance()
                return manager.get_enabled_extension_id(EXT_NAME)
            except Exception:  # noqa: BLE001 (not started yet, or failed: the log says which)
                pass
        await asyncio.sleep(POLL_S)
    return None


def _check_extension(manager, ext_id: str | None) -> tuple[str | None, str | None]:
    """The extension's folder and version, after recording the `extension` check."""
    if ext_id is None:
        enabled = manager.is_extension_enabled(EXT_NAME)
        _fail("extension", f"{EXT_NAME} did not start within {READY_DEADLINE_S:.0f} s"
                           f" (enabled: {enabled}); Kit's log has the traceback if its startup raised")
        return None, None
    path = Path(manager.get_extension_path(ext_id)).resolve()
    version = str(manager.get_extension_dict(ext_id)["package"]["version"])
    if EXT_PATH or EXTS:
        expected = Path(EXT_PATH).resolve() if EXT_PATH else (Path(EXTS) / EXT_NAME).resolve()
        if path != expected:
            _fail("extension", f"{ext_id} loaded from another search path: {path} (expected {expected})")
            return path, version
    _ok("extension", f"{ext_id} started, loaded from the folder under test")
    return path, version


def _check_lib(ext_path: Path | None, ext_version: str | None) -> None:
    try:
        import amt.dtp.iss  # noqa: PLC0415
        from amt.dtp.ise.__version__ import same_version  # noqa: PLC0415
    except Exception as ex:  # noqa: BLE001
        _fail("lib", f"amt.dtp.iss does not import: {ex!r}")
        return
    lib_path = Path(amt.dtp.iss.__file__).resolve().parent
    lib_version = amt.dtp.iss.__version__
    prebundle = (ext_path / "pip_prebundle") if ext_path else None
    # Resolved, a junction or symlink (the development link) points into the repository's iss/src, so the unresolved
    # path is what tells whether the import went through pip_prebundle; its resolution tells whether it is the link.
    unresolved = Path(amt.dtp.iss.__file__).parent
    through_prebundle = prebundle is not None and prebundle in [p.resolve() for p in unresolved.parents]
    if not through_prebundle:
        _fail("lib", f"amt.dtp.iss imported from {lib_path}, not from the extension's pip_prebundle/")
        return
    # The development link (a symlink or a junction) resolves elsewhere (the repository's iss/src); an installed
    # wheel's folder resolves to itself and comes with a .dist-info
    link = prebundle / "amt" / "dtp" / "iss"
    linked = link.resolve() != link
    if lib_version == "0.0.0+unknown":
        if linked or not list(prebundle.glob("amt_dtp_iss-*.dist-info")):
            _skip("lib", "amt.dtp.iss imports from pip_prebundle/ as the development link (no .dist-info), so its"
                         " version is 0.0.0+unknown and is not compared; a built zip is what proves the version")
        else:
            _fail("lib", "amt.dtp.iss imports from pip_prebundle/ with a .dist-info, yet reports 0.0.0+unknown")
        return
    if ext_version and same_version(lib_version, ext_version):
        _ok("lib", f"amt.dtp.iss {lib_version} from pip_prebundle/ equals the extension's {ext_version}")
    else:
        _fail("lib", f"amt.dtp.iss {lib_version} from pip_prebundle/ differs from the extension's {ext_version}")


def _check_record() -> None:
    try:
        from amt.dtp.ise.isaac_record import (  # noqa: PLC0415
            environment_warnings, load_record, running_isaac_version, running_platform)
        record = load_record()
    except Exception as ex:  # noqa: BLE001
        for name in ("record-isaac", "record-python", "record-usd", "platform"):
            _fail(name, f"the record could not be read: {ex!r}")
        return
    expected = record["isaac_sim"]

    running = running_isaac_version()
    if running == expected["version"]:
        _ok("record-isaac", f"running Isaac Sim {running} = record {expected['version']}")
    else:
        _fail("record-isaac", f"running Isaac Sim {running} != record {expected['version']}")

    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    if python == expected["python"]:
        _ok("record-python", f"running Python {python} ({sys.version.split()[0]}) = record {expected['python']}")
    else:
        _fail("record-python", f"running Python {python} ({sys.version.split()[0]}) != record {expected['python']}")

    try:
        from pxr import Usd  # noqa: PLC0415
        version = Usd.GetVersion()  # (0, 25, 11) -> "25.11", as the usd-core wheel and the record number it
        usd = f"{version[1]}.{version[2]}"
    except Exception as ex:  # noqa: BLE001
        _fail("record-usd", f"Usd.GetVersion() failed: {ex!r}")
    else:
        if usd == expected["usd"]:
            _ok("record-usd", f"Usd.GetVersion() {version} = record {expected['usd']}")
        else:
            _fail("record-usd", f"Usd.GetVersion() {version} != record {expected['usd']}")

    here = running_platform()
    warnings = environment_warnings(record)
    tail = f"; the extension logged {len(warnings)} environment warning(s)" if warnings else "; no environment warning"
    if here in record["platforms"]:
        _ok("platform", f"{here} is one the extension ships for{tail}")
    else:
        _fail("platform", f"{here} is not in the record's platforms ({', '.join(record['platforms'])}){tail}")


async def _check_apis(ext_version: str | None) -> None:
    probes = {
        "api-isaac": ("http://127.0.0.1:8011/docs", API_DEADLINE_S, {}),
        "api-management": ("http://127.0.0.1:8012/api/extension/version", API_DEADLINE_S, {}),
        "api-coprocessor": ("http://127.0.0.1:8013/api/application/version", COPROCESSOR_DEADLINE_S, {}),
        "api-kinematics": ("http://127.0.0.1:8014/api/docs", API_DEADLINE_S, {}),
    }
    app = omni.kit.app.get_app()
    # One clock for the log: time.monotonic() at this instant corresponds to the app's "seconds since start", the
    # clock Kit's log stamps lines with, so a worker thread's monotonic reading converts to a log time.
    mono0, app0 = time.monotonic(), app.get_time_since_start_s()
    threads = [threading.Thread(target=_poll, args=(url, deadline, result), daemon=True, name=f"isaac-test {name}")
               for name, (url, deadline, result) in probes.items()]
    for thread in threads:
        thread.start()
    while any(thread.is_alive() for thread in threads):
        await asyncio.sleep(POLL_S)

    try:
        from amt.dtp.ise.__version__ import same_version  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        same_version = None  # noqa: N806

    for name, (url, _deadline, result) in probes.items():
        if "error" in result:
            _fail(name, f"{url}: {result['error']}")
            continue
        body = _unquote(result["body"])
        answered_app_s = app0 + (result["answered_at"] - mono0)
        if name in ("api-management", "api-coprocessor"):
            if same_version is not None and ext_version and same_version(body, ext_version):
                note = f"{url} = {body} (equals the extension's version)"
                status = "PASS"
            elif name == "api-coprocessor" and body.strip('"').startswith("0.0.0"):
                # An editable install made without the build's VERSION file (the development venv, ADR-0035) has no
                # version to compare, like the lib's development link above; isaac-test.py fails this SKIP when
                # the launch path was not the development venv
                note = (f"{url} = {body}: an install without the build's VERSION file (the development venv), so its"
                        f" version is not compared with the extension's {ext_version}; a built zip is what proves it")
                status = "SKIP"
            else:
                note = f"{url} = {body}, but the extension's version is {ext_version}"
                status = "FAIL"
        else:
            note = f"{url} answered ({len(result['body'])} bytes)"
            status = "PASS"
        note += f" at {answered_app_s:.1f} s after app start, after {result['elapsed_s']:.1f} s of polling"
        if name == "api-coprocessor" and status in ("PASS", "SKIP"):
            # The marker isaac-test.py reads from Kit's log, with the extension's own "Starting the coprocessor"
            # line, to judge the time budget per launch path (spec §14 check 6: 10 s from a bundle)
            carb.log_warn(f"{MARKER} coprocessor answered {url} = {body} at {answered_app_s:.3f} s after app start")
        _record(name, status, note)


def _budget(source: str | None, first_start: bool) -> float:
    """The coprocessor's start budget in seconds, by launch path (the launcher's `source` label)."""
    if source and source.startswith("bundle"):
        return 30.0 if first_start else 10.0
    if source and source.startswith("first-start install"):
        return 900.0 if first_start else 30.0
    return 180.0 if first_start else 30.0


async def _settled(application, deadline_s: float) -> dict:
    """The launcher's status once it is neither installing nor starting, or after ``deadline_s``."""
    started = time.monotonic()
    while application.state in ("installing", "starting") and time.monotonic() - started < deadline_s:
        await asyncio.sleep(0.1)
    return application.status()


def _judge_start(name: str, status: dict, first_start: bool) -> None:
    source = status["source"]
    budget = _budget(source, first_start)
    which = "first start" if first_start else "second start"
    if status["state"] != "ready":
        _fail(name, f"{which} from the {source}: state '{status['state']}'"
                    + (f", {status['error']}" if status["error"] else "") + f" (budget {budget:.0f} s)")
        return
    after = status["ready_after_s"]
    note = (f"{which} from the {source}: ready {after:.1f} s after its launch (budget {budget:.0f} s),"
            f" version {status['version']}")
    (_ok if after is not None and after <= budget else _fail)(name, note)


async def _check_coprocessor_first_start():
    """Returns the extension's coprocessor service, or None when it does not start the coprocessor."""
    try:
        from amt.dtp.ise.service.coprocessor import CoProcessorService  # noqa: PLC0415
    except Exception as ex:  # noqa: BLE001
        _fail("coprocessor-launch", f"the extension's coprocessor service is not importable: {type(ex).__name__}: {ex}")
        return None
    service = CoProcessorService()
    application = service.application
    if application is None:
        _skip("coprocessor-launch", "the extension does not start the coprocessor (autostart_coprocessor is off)")
        return None
    _judge_start("coprocessor-launch", await _settled(application, COPROCESSOR_DEADLINE_S), first_start=True)
    return service


async def _check_coprocessor_restart(service) -> None:
    application = service.application
    if application is None or application.state != "ready":
        _skip("coprocessor-restart", "the first start did not become ready, so a second start is not measured")
        return
    service.restart()
    _judge_start("coprocessor-restart", await _settled(application, 60.0), first_start=False)
    # A coprocessor that dies on its own: kill its process, expect the launcher to say it was lost, restart it
    if application.state == "ready" and application.pid is not None:
        import signal  # noqa: PLC0415
        try:
            os.kill(application.pid, signal.SIGTERM)
        except OSError as ex:
            _fail("coprocessor-lost", f"could not kill the coprocessor's process: {ex}")
        else:
            started = time.monotonic()
            while application.state == "ready" and time.monotonic() - started < 15.0:
                await asyncio.sleep(0.1)
            noticed = time.monotonic() - started
            status = application.status()
            if status["state"] != "failed" or not status.get("lost"):
                _fail("coprocessor-lost", f"killed, but the state is '{status['state']}' (lost: {status.get('lost')})"
                                          f" after {noticed:.1f} s")
            else:
                service.restart()
                again = await _settled(application, 60.0)
                (_ok if again["state"] == "ready" else _fail)(
                    "coprocessor-lost", f"killed: reported lost after {noticed:.1f} s; restarted: state"
                                        f" '{again['state']}'" + (f", {again['error']}" if again["error"] else ""))
    else:
        _skip("coprocessor-lost", "the second start did not become ready, so a loss is not simulated")
    # The Management API reports the same state (its own thread; asked from a worker thread, as the other probes)
    result: dict = {}
    thread = threading.Thread(target=_poll, args=("http://127.0.0.1:8012/api/extension/coprocessor", 10.0, result),
                              daemon=True, name="isaac-test coprocessor state")
    thread.start()
    while thread.is_alive():
        await asyncio.sleep(0.1)
    if "body" not in result:
        _fail("api-coprocessor-state", f"GET /api/extension/coprocessor did not answer: {result.get('error')}")
        return
    try:
        state = json.loads(result["body"]).get("state")
    except ValueError:
        state = None
    (_ok if state == "ready" else _fail)("api-coprocessor-state",
                                         f"GET /api/extension/coprocessor reports state '{state}'")


async def main() -> None:
    app = omni.kit.app.get_app()
    manager = app.get_extension_manager()
    code = 1
    try:
        ext_id = await _wait_for_extension(app, manager)
        ext_path, ext_version = _check_extension(manager, ext_id)
        if ext_id is not None:
            _check_lib(ext_path, ext_version)
            _check_record()
            service = await _check_coprocessor_first_start()
            await _check_apis(ext_version)
            if service is not None:
                await _check_coprocessor_restart(service)
        failed = sorted(name for name, r in _results.items() if r["status"] == "FAIL")
        code = 1 if failed else 0
        carb.log_warn(f"{MARKER} done: {sum(r['status'] == 'PASS' for r in _results.values())} passed,"
                      f" {len(failed)} failed, {sum(r['status'] == 'SKIP' for r in _results.values())} skipped"
                      + (f" (failed: {', '.join(failed)})" if failed else ""))
    except Exception:  # noqa: BLE001
        _results["isaac-test-kit"] = {"status": "FAIL", "note": "the check script raised:\n" + traceback.format_exc()}
        carb.log_error(f"{MARKER} the check script raised:\n{traceback.format_exc()}")
    finally:
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "result.json").write_text(json.dumps({"checks": _results, "exit_code": code}, indent=2),
                                             encoding="utf-8")
        finally:
            app.post_quit(code)


# A module-level reference, so the task is not garbage-collected while Kit runs it
_task = asyncio.ensure_future(main())
