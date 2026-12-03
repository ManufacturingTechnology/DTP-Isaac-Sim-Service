"""The launcher's background start (ADR-0053) on a fake process, a fake installer and a fake version route: the
states a start passes through, what the listeners are told, `wait_ready` for the code that needs the coprocessor,
the failures (an early exit, no answer in time, a failing or endless install), stop, and a second start."""
import subprocess
import threading
import time
from typing import Optional

import pytest

from amt.dtp.iss.coprocessor import _launcher as launcher_module
from amt.dtp.iss.coprocessor._launcher import CoProcessorLauncher, CoProcessorNotReady

from .test_launcher import LINUX, WINDOWS, FakeProcess, Layout, make


class Answers:
    """The fake version route: no answer until `up(version)`."""

    def __init__(self):
        self.version: Optional[str] = None
        self.asked = 0

    def up(self, version: str = "0.3.0") -> None:
        self.version = version

    def get(self, url, timeout):
        self.asked += 1
        if self.version is None:
            raise ConnectionError("connection refused")
        answers = self

        class Response:
            text = f'"{answers.version}"\n'

            def raise_for_status(self):
                pass

        return Response()


@pytest.fixture
def world(monkeypatch):
    """A fake process class and a fake version route; real threads and real (short) waits."""
    FakeProcess.started.clear()
    monkeypatch.setattr(launcher_module.subprocess, "Popen", FakeProcess)
    answers = Answers()
    monkeypatch.setattr(launcher_module.requests, "get", answers.get)
    return answers


def background(layout: Layout, **kwargs) -> CoProcessorLauncher:
    kwargs.setdefault("poll_interval", 0.005)
    return make(layout, **kwargs)


def until(condition, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return condition()


def record(launcher: CoProcessorLauncher) -> list:
    states: list = []
    launcher.add_state_listener(lambda state, source: states.append(state))
    return states


# ---- the states of a start that works ---------------------------------------------------------------------


def test_a_new_launcher_is_stopped(tmp_path):
    launcher = make(Layout(tmp_path, LINUX).development())
    assert launcher.state == "stopped" and launcher.error is None and launcher.source is None
    assert launcher.reported_version is None and launcher.ready_after_s is None
    assert launcher.status() == {"state": "stopped", "source": None, "error": None, "version": None,
                                 "ready_after_s": None, "lost": False}
    assert not launcher.lost
    assert CoProcessorLauncher.STATES == ("stopped", "installing", "starting", "ready", "failed")


def test_background_start_returns_at_once_and_becomes_ready_when_the_process_answers(tmp_path, world):
    launcher = background(Layout(tmp_path, WINDOWS).development())
    states = record(launcher)
    started = time.monotonic()
    launcher.start_background(8013)
    assert time.monotonic() - started < 1.0, "the caller is not held"
    assert until(lambda: launcher.is_running())
    assert launcher.state == "starting" and launcher.source == "development venv"
    assert until(lambda: world.asked >= 2), "it keeps asking a process that has not answered"
    assert launcher.state == "starting"
    world.up("0.3.0")
    assert until(lambda: launcher.state == "ready" and states[-1:] == ["ready"])
    assert states == ["starting", "ready"]
    assert launcher.reported_version == "0.3.0" and launcher.ready_after_s is not None and launcher.ready_after_s >= 0
    assert launcher.status()["state"] == "ready" and launcher.status()["version"] == "0.3.0"
    assert "state=ready" in repr(launcher)
    launcher.stop()
    assert launcher.state == "stopped" and states[-1] == "stopped"


def test_a_start_is_refused_while_another_is_under_way(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    launcher.start_background()
    with pytest.raises(RuntimeError, match="already running"):
        launcher.start_background()
    with pytest.raises(RuntimeError, match="already running"):
        launcher.start()
    launcher.stop()
    assert not launcher.is_running() and launcher.state == "stopped"


def test_stop_right_after_a_background_start_leaves_no_process_running(tmp_path, world):
    """Whether the worker had launched yet or not when stop() came: nothing runs afterwards."""
    for _ in range(20):
        launcher = background(Layout(tmp_path, LINUX).development())
        launcher.start_background()
        launcher.stop()
        assert not launcher.is_running() and launcher.state == "stopped"
    assert all(process.returncode is not None for process in FakeProcess.started), "every launched process was ended"


def test_a_second_start_after_a_stop_measures_its_own_time(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    world.up()
    launcher.start_background()
    assert until(lambda: launcher.state == "ready")
    launcher.stop()
    assert launcher.state == "stopped"
    launcher.start_background()
    assert launcher.reported_version is None and launcher.ready_after_s is None or launcher.state == "ready"
    assert until(lambda: launcher.state == "ready")
    assert len(FakeProcess.started) == 2 and launcher.ready_after_s is not None
    launcher.stop()


# ---- listeners --------------------------------------------------------------------------------------------


def test_listeners_are_called_on_the_worker_thread_and_a_failing_one_is_skipped(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    threads: list = []

    def failing(state, source):
        raise ValueError("a listener's own problem")

    launcher.add_state_listener(failing)
    launcher.add_state_listener(lambda state, source: threads.append((state, threading.current_thread().name)))
    world.up()
    launcher.start_background()
    assert until(lambda: ("ready", "AMT DTP coprocessor start") in threads), "a failing listener does not stop the start"
    assert launcher.state == "ready"
    launcher.stop()
    with pytest.raises(TypeError):
        launcher.add_state_listener("not callable")


# ---- wait_ready -------------------------------------------------------------------------------------------


def test_wait_ready_returns_the_version_once_the_process_answers(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    launcher.start_background()
    threading.Timer(0.1, world.up, args=("1.2.3",)).start()
    assert launcher.wait_ready(timeout=5.0) == "1.2.3"
    assert launcher.wait_ready(timeout=0.0) == "1.2.3", "ready: no waiting"
    launcher.stop()


def test_wait_ready_gives_up_after_its_limit_and_says_what_is_going_on(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    launcher.start_background()
    with pytest.raises(CoProcessorNotReady, match="still starting after 0 s") as caught:
        launcher.wait_ready(timeout=0.05)
    assert caught.value.state == "starting" and caught.value.error is None
    launcher.stop()


def test_wait_ready_on_a_stopped_launcher_raises(tmp_path):
    with pytest.raises(CoProcessorNotReady, match="not started") as caught:
        make(Layout(tmp_path, LINUX).development()).wait_ready(timeout=1.0)
    assert caught.value.state == "stopped"


def test_wait_ready_after_a_blocking_start_asks_the_process_itself(tmp_path, world, monkeypatch):
    monkeypatch.setattr(launcher_module.time, "sleep", lambda seconds: None)
    launcher = make(Layout(tmp_path, LINUX).development(), startup_wait=0.0)
    launcher.start(8013)
    assert launcher.state == "starting", "a blocking start watches for an early exit, it does not wait for an answer"
    world.up("2.0.0")
    assert launcher.wait_ready(timeout=1.0) == "2.0.0" and launcher.state == "ready"
    launcher.stop()


# ---- failures ---------------------------------------------------------------------------------------------


def test_a_process_that_exits_fails_the_start_with_what_it_wrote(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    states = record(launcher)
    original_init = FakeProcess.__init__

    def exiting_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.exit(3, b"ModuleNotFoundError: no module named trimesh")

    FakeProcess.__init__ = exiting_init
    try:
        launcher.start_background()
        assert until(lambda: launcher.state == "failed" and states[-1:] == ["failed"])
    finally:
        FakeProcess.__init__ = original_init
    assert "exit code 3" in launcher.error and "ModuleNotFoundError" in launcher.error
    assert states == ["starting", "failed"]
    with pytest.raises(CoProcessorNotReady, match=r"(?s)failed to start.*ModuleNotFoundError") as caught:
        launcher.wait_ready(timeout=1.0)
    assert caught.value.state == "failed" and "exit code 3" in caught.value.error


def test_a_process_that_never_answers_fails_after_the_ready_timeout_and_is_terminated(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development(), ready_timeout=0.05)
    launcher.start_background()
    assert until(lambda: launcher.state == "failed")
    assert "did not answer within 0 s" in launcher.error
    (process,) = FakeProcess.started
    assert process.terminated, "a coprocessor that never came up is not left running"


def test_a_missing_folder_fails_the_background_start_instead_of_raising(tmp_path, world):
    launcher = CoProcessorLauncher(tmp_path / "missing", LINUX, lambda: None, poll_interval=0.005)
    launcher.start_background()
    assert until(lambda: launcher.state == "failed")
    assert "does not exist" in launcher.error


def test_a_blocking_start_that_fails_is_failed_too(tmp_path, world, monkeypatch):
    monkeypatch.setattr(launcher_module.time, "sleep", lambda seconds: None)
    launcher = CoProcessorLauncher(tmp_path / "missing", LINUX, lambda: None)
    with pytest.raises(FileNotFoundError):
        launcher.start()
    assert launcher.state == "failed" and "does not exist" in launcher.error


# ---- a coprocessor that dies after it was ready ------------------------------------------------------------


def test_a_ready_process_that_exits_on_its_own_is_failed_and_lost(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development(), watch_interval=0.005)
    states = record(launcher)
    world.up()
    launcher.start_background()
    assert until(lambda: launcher.state == "ready" and states[-1:] == ["ready"])
    assert not launcher.lost
    (process,) = FakeProcess.started
    process.exit(-11)
    assert until(lambda: launcher.state == "failed" and states[-1:] == ["failed"])
    assert launcher.lost and launcher.status()["lost"] is True
    assert "stopped unexpectedly (exit code -11) after it had been running" in launcher.error
    assert states == ["starting", "ready", "failed"]
    with pytest.raises(CoProcessorNotReady, match="is not running: .*stopped unexpectedly") as caught:
        launcher.wait_ready(timeout=1.0)
    assert caught.value.state == "failed"


def test_a_lost_coprocessor_can_be_started_again_and_is_no_longer_lost(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development(), watch_interval=0.005)
    world.up()
    launcher.start_background()
    assert until(lambda: launcher.state == "ready")
    FakeProcess.started[0].exit(1)
    assert until(lambda: launcher.state == "failed" and launcher.lost)
    launcher.stop()
    assert launcher.status()["state"] == "stopped" and not launcher.lost, "lost goes only with the failed of a loss"
    launcher.start_background()
    assert until(lambda: launcher.state == "ready")
    assert not launcher.lost and len(FakeProcess.started) == 2
    launcher.stop()


def test_a_stop_of_a_ready_process_is_not_a_loss(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development(), watch_interval=0.005)
    states = record(launcher)
    world.up()
    launcher.start_background()
    assert until(lambda: launcher.state == "ready" and states[-1:] == ["ready"])
    launcher.stop()
    time.sleep(0.05)
    assert launcher.state == "stopped" and not launcher.lost and "failed" not in states


def test_a_start_that_never_became_ready_is_failed_but_not_lost(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development(), ready_timeout=0.05)
    launcher.start_background()
    assert until(lambda: launcher.state == "failed")
    assert not launcher.lost


# ---- the first-start install ------------------------------------------------------------------------------


def test_install_needed_only_for_the_unbundled_layout_with_an_incomplete_venv(tmp_path):
    assert not make(Layout(tmp_path / "dev", LINUX).development().with_installer()).install_needed()
    assert not make(Layout(tmp_path / "bundle", LINUX).bundle().with_installer()).install_needed()
    assert not make(Layout(tmp_path / "installed", LINUX).installed().with_installer()).install_needed()
    assert not make(Layout(tmp_path / "nothing", LINUX)).install_needed(), "no installer: nothing to run"
    assert make(Layout(tmp_path / "fresh", LINUX).with_installer()).install_needed()
    assert make(Layout(tmp_path / "fresh-windows", WINDOWS).with_installer()).install_needed()


def test_the_install_runs_on_the_worker_in_the_installing_state_then_the_process_starts(tmp_path, world, monkeypatch):
    layout = Layout(tmp_path, WINDOWS).with_installer()
    release = threading.Event()
    runs = []

    def fake_run(**kwargs):
        runs.append(kwargs)
        release.wait(5.0)
        layout.installed()
        return subprocess.CompletedProcess(kwargs["args"], 0, b"", b"")

    monkeypatch.setattr(launcher_module.subprocess, "run", fake_run)
    launcher = background(layout, install_timeout=123.0)
    states = record(launcher)
    started = time.monotonic()
    launcher.start_background()
    assert time.monotonic() - started < 1.0, "the caller is not held by the install"
    assert launcher.state == "installing"
    asked = time.monotonic()
    with pytest.raises(CoProcessorNotReady, match="is being installed.*several minutes") as caught:
        launcher.wait_ready(timeout=30.0)
    assert caught.value.state == "installing"
    assert time.monotonic() - asked < 1.0, "an install is not waited for: the caller is told at once"
    assert until(lambda: len(runs) == 1) and runs[0]["timeout"] == 123.0, "the installer gets the install timeout"
    world.up()
    release.set()
    assert until(lambda: launcher.state == "ready" and states[-1:] == ["ready"])
    assert states == ["installing", "starting", "ready"] and launcher.source == "first-start install (venv)"
    launcher.stop()


def test_a_failing_install_fails_the_start(tmp_path, world, monkeypatch):
    layout = Layout(tmp_path, LINUX).with_installer()
    monkeypatch.setattr(launcher_module.subprocess, "run",
                        lambda **kwargs: subprocess.CompletedProcess(kwargs["args"], 1, b"out", b"no python3"))
    launcher = background(layout)
    states = record(launcher)
    launcher.start_background()
    assert until(lambda: launcher.state == "failed" and states[-1:] == ["failed"])
    assert "Could not install coprocessor" in launcher.error and states == ["installing", "failed"]
    assert FakeProcess.started == [], "nothing is launched after a failed install"


def test_an_install_that_runs_out_of_time_fails_the_start_and_says_so(tmp_path, world, monkeypatch):
    layout = Layout(tmp_path, LINUX).with_installer()

    def endless(**kwargs):
        raise subprocess.TimeoutExpired(kwargs["args"], kwargs["timeout"])

    monkeypatch.setattr(launcher_module.subprocess, "run", endless)
    launcher = background(layout, install_timeout=900.0)
    launcher.start_background()
    assert until(lambda: launcher.state == "failed")
    assert "did not finish within 900 s" in launcher.error and "network" in launcher.error


def test_the_default_timeouts(tmp_path):
    launcher = make(Layout(tmp_path, LINUX))
    assert launcher._install_timeout == 900.0, "15 minutes for the first-start install (the user, 2026-11-30)"
    assert launcher._ready_timeout == 180.0


# ---- stop -------------------------------------------------------------------------------------------------


def test_stop_while_starting_terminates_the_process_and_is_not_a_failure(tmp_path, world):
    launcher = background(Layout(tmp_path, LINUX).development())
    states = record(launcher)
    launcher.start_background()
    assert until(lambda: launcher.is_running())
    launcher.stop()
    assert launcher.state == "stopped" and "failed" not in states
    (process,) = FakeProcess.started
    assert process.terminated
    time.sleep(0.05)
    assert launcher.state == "stopped", "the worker does not turn a stop into a failure afterwards"


def test_stop_during_the_install_launches_nothing_afterwards(tmp_path, world, monkeypatch):
    layout = Layout(tmp_path, LINUX).with_installer()
    release = threading.Event()

    def fake_run(**kwargs):
        release.wait(5.0)
        layout.installed()
        return subprocess.CompletedProcess(kwargs["args"], 0, b"", b"")

    monkeypatch.setattr(launcher_module.subprocess, "run", fake_run)
    launcher = background(layout)
    launcher.start_background()
    assert launcher.state == "installing"
    launcher.stop()
    assert launcher.state == "stopped"
    release.set()
    time.sleep(0.1)
    assert FakeProcess.started == [] and launcher.state == "stopped"
