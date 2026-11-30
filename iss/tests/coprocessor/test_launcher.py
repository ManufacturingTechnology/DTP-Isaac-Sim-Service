"""The coprocessor launcher (`amt.dtp.iss.coprocessor._launcher`) on fake folder layouts, a fake process and a fake
installer: which command line each launch path chooses, the scrubbed child environment, and the supervision."""
import io
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

import pytest

from amt.dtp.iss.coprocessor import _launcher as launcher_module
from amt.dtp.iss.coprocessor._launcher import CoProcessorLauncher

WINDOWS = "windows-x86_64"
LINUX = "linux-x86_64"


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


class Layout:
    """Builds the coprocessor folder of each launch path."""

    def __init__(self, folder: Path, platform: str):
        self.folder = folder
        self.platform = platform
        self.windows = platform.startswith("windows")
        folder.mkdir(parents=True, exist_ok=True)

    @property
    def venv_python(self) -> Path:
        return self.folder / ("venv-windows/Scripts/python.exe" if self.windows else "venv-linux/bin/python")

    @property
    def console_script(self) -> Path:
        return self.folder / ("venv-windows/Scripts/amt-dtp-iscp.exe" if self.windows else "venv-linux/bin/amt-dtp-iscp")

    @property
    def installer(self) -> Path:
        return self.folder / ("install.bat" if self.windows else "install.sh")

    @property
    def bundle_launcher(self) -> Path:
        return self.folder / f"site-{self.platform}" / "launch.py"

    def development(self, with_venv: bool = True) -> "Layout":
        touch(self.folder / "src/amt/dtp/iscp/coprocessor.py")
        if with_venv:
            touch(self.venv_python)
        return self

    def bundle(self) -> "Layout":
        touch(self.bundle_launcher)
        return self

    def installed(self) -> "Layout":
        touch(self.venv_python)
        touch(self.console_script)
        return self

    def with_installer(self) -> "Layout":
        touch(self.installer)
        return self


def make(layout: Layout, interpreter: Optional[Path] = Path("/host/python"), **kwargs) -> CoProcessorLauncher:
    return CoProcessorLauncher(layout.folder, layout.platform, lambda: interpreter, **kwargs)


# ---- construction -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("platform", ["macos-arm64", "x86_64", "", None])
def test_platform_must_be_a_record_platform_name(tmp_path, platform):
    with pytest.raises(ValueError):
        CoProcessorLauncher(tmp_path, platform, lambda: None)


def test_interpreter_must_be_callable(tmp_path):
    with pytest.raises(TypeError):
        CoProcessorLauncher(tmp_path, WINDOWS, Path("/host/python"))


def test_properties_before_start(tmp_path):
    launcher = make(Layout(tmp_path, LINUX))
    assert launcher.application_folder == tmp_path and launcher.platform == LINUX
    assert launcher.command == [] and launcher.pid is None and launcher.exit_code is None
    assert not launcher.is_running() and not launcher.has_exited()
    assert launcher.version() is None
    assert launcher.read_stdout() == "" and launcher.read_stderr() == ""
    assert "not started" in repr(launcher)
    launcher.stop()  # nothing to stop


# ---- the three launch paths ------------------------------------------------------------------------------


@pytest.mark.parametrize("platform", [WINDOWS, LINUX])
def test_development_venv_comes_first_even_with_a_bundle(tmp_path, platform):
    layout = Layout(tmp_path, platform).development().bundle().installed()
    args, source = make(layout).command_line(8013)
    assert args == [str(layout.venv_python), "-m", "amt.dtp.iscp.coprocessor", "--port", "8013"]
    assert source == "development venv"


@pytest.mark.parametrize("platform, hint", [(WINDOWS, "iscp\\dev.bat"), (LINUX, "make dev")])
def test_development_without_its_venv_says_how_to_create_it(tmp_path, platform, hint):
    layout = Layout(tmp_path, platform).development(with_venv=False).bundle()
    with pytest.raises(Exception, match=f"No coprocessor venv for development.*{re.escape(hint)}"):
        make(layout).command_line(8013)


@pytest.mark.parametrize("platform", [WINDOWS, LINUX, "linux-aarch64"])
def test_bundle_runs_isolated_on_the_host_interpreter(tmp_path, platform):
    layout = Layout(tmp_path, platform).bundle().installed()
    args, source = make(layout, interpreter=Path("/isaac/kit/python/python")).command_line(8014)
    assert args == [str(Path("/isaac/kit/python/python")), "-I", "-S", str(layout.bundle_launcher), "--port", "8014"]
    assert source == f"bundle site-{platform} on the host application's interpreter"


def test_bundle_for_another_platform_is_not_used(tmp_path):
    layout = Layout(tmp_path, WINDOWS).installed()
    touch(tmp_path / f"site-{LINUX}" / "launch.py")
    args, source = make(layout).command_line(8013)
    assert source == "first-start install (venv)"


def test_bundle_without_the_host_interpreter_fails(tmp_path):
    layout = Layout(tmp_path, LINUX).bundle()
    with pytest.raises(Exception, match="interpreter was not found"):
        make(layout, interpreter=None).command_line(8013)


def test_first_start_install_is_used_when_present(tmp_path, monkeypatch):
    layout = Layout(tmp_path, WINDOWS).installed().with_installer()
    runs = []
    monkeypatch.setattr(launcher_module.subprocess, "run", lambda **kwargs: runs.append(kwargs))
    args, source = make(layout).command_line(8013)
    assert args == [str(layout.console_script), "--port", "8013"] and source == "first-start install (venv)"
    assert runs == [], "an existing venv is not reinstalled"


@pytest.mark.parametrize("platform", [WINDOWS, LINUX])
def test_first_start_install_runs_the_installer_in_a_scrubbed_environment(tmp_path, monkeypatch, platform):
    layout = Layout(tmp_path, platform).with_installer()
    monkeypatch.setenv("PYTHONPATH", "/kit/python")
    monkeypatch.setenv("PATH", "/usr/bin")
    runs = []

    def fake_run(**kwargs):
        runs.append(kwargs)
        layout.installed()  # the installer creates the venv and the console script
        return subprocess.CompletedProcess(kwargs["args"], 0, b"", b"")

    monkeypatch.setattr(launcher_module.subprocess, "run", fake_run)
    args, source = make(layout).command_line(8013)
    (run,) = runs
    if platform == WINDOWS:
        assert run["args"] == [str(layout.installer), "no_pause"]
    else:
        assert run["args"] == ["bash", str(layout.installer), "no_pause"], "never exec()'d: the mode bit may be lost"
    assert run["cwd"] == str(tmp_path)
    assert "PYTHONPATH" not in run["env"] and run["env"]["PATH"] == "/usr/bin"
    assert args == [str(layout.console_script), "--port", "8013"] and source == "first-start install (venv)"


def test_a_failing_installer_raises(tmp_path, monkeypatch):
    layout = Layout(tmp_path, LINUX).with_installer()
    monkeypatch.setattr(launcher_module.subprocess, "run",
                        lambda **kwargs: subprocess.CompletedProcess(kwargs["args"], 1, b"out", b"no python3"))
    with pytest.raises(Exception, match="Could not install coprocessor"):
        make(layout).command_line(8013)


def test_nothing_to_run_is_reported(tmp_path, monkeypatch):
    layout = Layout(tmp_path, LINUX)
    monkeypatch.setattr(launcher_module.subprocess, "run", lambda **kwargs: pytest.fail("no installer to run"))
    with pytest.raises(Exception, match=f"No coprocessor available to run.*site-{LINUX}"):
        make(layout).command_line(8013)


# ---- the child environment -------------------------------------------------------------------------------


def test_child_environment_drops_the_hosts_python_variables_and_keeps_path(monkeypatch):
    for key in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE", "LD_PRELOAD"):
        monkeypatch.setenv(key, "from-kit")
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("CARB_APP_PATH", "/kit")
    env = CoProcessorLauncher.child_environment()
    assert env["PATH"] == "/usr/bin" and env["CARB_APP_PATH"] == "/kit"
    assert not any(key in env for key in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE", "LD_PRELOAD"))
    assert "PYTHONPATH" in os.environ, "the caller's own environment is untouched"


# ---- start, supervise, stop (a fake process) -------------------------------------------------------------


class FakeProcess:
    """What the launcher uses of `subprocess.Popen`: a process that is running until `exit(code)`."""

    started: list["FakeProcess"] = []

    def __init__(self, args, cwd, env, stdout, stderr, **options):
        self.args, self.cwd, self.env, self.options = args, cwd, env, options
        self.pid = 4242
        self.returncode: Optional[int] = None
        self.stdout = io.BytesIO(b"")
        self.stderr = io.BytesIO(b"")
        self.terminated = False
        self.killed = False
        self.wait_raises = False
        FakeProcess.started.append(self)

    def exit(self, code: int, stderr: bytes = b""):
        self.returncode = code
        self.stderr = io.BytesIO(stderr)

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        if not self.wait_raises:
            self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        if self.wait_raises and self.returncode is None:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return self.returncode


@pytest.fixture
def fake_popen(monkeypatch):
    FakeProcess.started.clear()
    monkeypatch.setattr(launcher_module.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(launcher_module.time, "sleep", lambda seconds: None)
    return FakeProcess


def test_start_runs_the_command_with_the_parent_pid_in_the_folder_with_the_scrubbed_environment(tmp_path, monkeypatch, fake_popen):
    monkeypatch.setenv("PYTHONPATH", "/kit/python")
    layout = Layout(tmp_path, WINDOWS).development()
    terminated_ports = []
    launcher = make(layout, terminate_port=terminated_ports.append, startup_wait=0.0)
    launcher.start(8013)
    (process,) = fake_popen.started
    assert process.args == [str(layout.venv_python), "-m", "amt.dtp.iscp.coprocessor", "--port", "8013",
                            "--parent-pid", str(os.getpid())]
    assert process.cwd == str(tmp_path) and "PYTHONPATH" not in process.env
    assert launcher.command == process.args
    assert terminated_ports == [8013], "a rogue instance on the port is terminated before the start"
    assert launcher.is_running() and not launcher.has_exited() and launcher.pid == 4242 and launcher.exit_code is None
    assert "running" in repr(launcher)
    with pytest.raises(RuntimeError, match="already running"):
        launcher.start(8013)
    launcher.stop()
    assert process.terminated and not process.killed
    assert terminated_ports == [8013, 8013], "and after the stop, for good measure"
    assert launcher.has_exited() and launcher.exit_code == -15 and "exited(-15)" in repr(launcher)


def test_start_without_a_port_terminator_calls_nothing(tmp_path, fake_popen):
    layout = Layout(tmp_path, LINUX).development()
    launcher = make(layout, startup_wait=0.0)
    launcher.start()
    (process,) = fake_popen.started
    assert process.args[-3:] == ["8013", "--parent-pid", str(os.getpid())]
    launcher.stop()


def test_an_early_exit_raises_with_the_processs_stderr(tmp_path, fake_popen):
    layout = Layout(tmp_path, LINUX).development()
    launcher = make(layout, startup_wait=0.0)

    original_init = FakeProcess.__init__

    def exiting_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.exit(3, b"ModuleNotFoundError: no module named trimesh")

    fake_popen.__init__ = exiting_init
    try:
        with pytest.raises(RuntimeError, match=r"exited unexpectedly \(exit code 3\):\nModuleNotFoundError"):
            launcher.start(8013)
    finally:
        fake_popen.__init__ = original_init
    assert launcher.has_exited() and launcher.exit_code == 3
    assert launcher.version() is None, "never came up: no port to ask"


def test_stop_kills_a_process_that_ignores_terminate(tmp_path, fake_popen):
    layout = Layout(tmp_path, LINUX).development()
    launcher = make(layout, startup_wait=0.0)
    launcher.start(8013)
    (process,) = fake_popen.started
    process.wait_raises = True
    launcher.stop(timeout=0.01)
    assert process.terminated and process.killed and launcher.exit_code == -9


def test_the_folder_must_exist(tmp_path, fake_popen):
    launcher = CoProcessorLauncher(tmp_path / "missing", LINUX, lambda: None)
    with pytest.raises(FileNotFoundError):
        launcher.start()


def test_version_asks_the_running_coprocessor(tmp_path, fake_popen, monkeypatch):
    layout = Layout(tmp_path, WINDOWS).development()
    launcher = make(layout, startup_wait=0.0)
    launcher.start(8013)
    asked = []

    class Response:
        text = '"0.3.0"\n'

        def raise_for_status(self):
            pass

    monkeypatch.setattr(launcher_module.requests, "get", lambda url, timeout: asked.append((url, timeout)) or Response())
    assert launcher.version(timeout=1.5) == "0.3.0"
    assert asked == [("http://127.0.0.1:8013/api/application/version", 1.5)]

    def failing(url, timeout):
        raise ConnectionError("refused")

    monkeypatch.setattr(launcher_module.requests, "get", failing)
    assert launcher.version() is None
    launcher.stop()
