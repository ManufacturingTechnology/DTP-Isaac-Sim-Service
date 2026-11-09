"""Launch and supervise the coprocessor process (ADR-0037, build spec §7.2 C2–C4).

Where the coprocessor comes from is decided in `CoProcessorApplication.start`, in this order:

1. **Development:** `coprocessor/` is a link to the repository's `iscp/` (detected by its source file being there),
   and the coprocessor runs as `python -m amt.dtp.iscp.coprocessor` from the per-OS venv that `iscp/dev.bat` or
   `make -C iscp dev` created (`venv-windows/` or `venv-linux/`, ADR-0029; an editable install of the lib and the
   coprocessor).
2. **The bundle** (a platform zip): `coprocessor/site-<os>-<arch>/` for the running platform exists, and the
   coprocessor runs on **Isaac Sim's own interpreter**, `kit/python`, as `<python> -I -S <site>/launch.py --port <n>`:
   isolated from Kit's environment and Isaac's site-packages, with the bundle's packages first on its path. No
   install, no network, no system Python.
3. **The first-start install** (the unbundled zip, ADR-0030, the fallback while the bundles are new): `install.bat` /
   `install.sh` create a venv from the system Python and install the coprocessor wheel into it, then the venv's
   `amt-dtp-iscp` console script runs. Minutes the first time, and it needs network access.

The setting that disables the launch altogether (`autostart_coprocessor`, read by `service/coprocessor.py`) is
unchanged: with it off, nothing here runs.
"""
import subprocess
import sys
import os
import time
import threading
import psutil
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone
import inspect

import requests

from amt.dtp.iss.logging import _logger, LogEntry, LogLevels

from ..isaac_record import running_platform

# TODO: need to add logging to coprocessor, dumping json via stdout, and in this app,
#   have a thread that continuously reads stdout and logs it, so all the logging is
#   centralized in one place.

# The coprocessor's venv folder per OS (ADR-0029), in dev mode and after a first-start install.
_VENV_WINDOWS = "venv-windows"
_VENV_LINUX = "venv-linux"
# The coprocessor's entry module: its source file marks dev mode (coprocessor/ is a link to the repo's iscp/), and the
# module runs from the dev venv's editable install (`pip install -e ../iss -e .`, iscp/dev.bat or `make -C iscp dev`).
_SOURCE_SCRIPT = "src/amt/dtp/iscp/coprocessor.py"
_MODULE = "amt.dtp.iscp.coprocessor"
# The bundle: `site-<os>-<arch>/` (the platform names of the record and the artifacts, spec §7.3) with the launcher
# the build copied in (ise/launch.py).
_SITE_PREFIX = "site-"
_LAUNCHER = "launch.py"
# Environment variables that would pull Kit's or Isaac's Python environment into the child. `-I` already ignores the
# PYTHON* ones for the bundle; the dev venv and the first-start venv get them removed explicitly, as before.
_SCRUBBED_ENV = ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE", "LD_PRELOAD")


def isaac_interpreter() -> Optional[Path]:
    """Isaac Sim's own Python interpreter, `kit/python/python.exe` (Windows) or `kit/python/bin/python3` (Linux),
    or None when it can't be found.

    Inside Kit, `sys.prefix` is `kit/python`, and the interpreter sits at `<prefix>/python.exe` or
    `<prefix>/bin/python3`: that is how Kit's own `omni.kit.pipapi` runs pip (V, read from its source in Isaac Sim
    6.2). Kit also resolves the `${python}` token to the same file (seen in a Kit log's token dump), which is the
    second candidate; `sys.executable` is the last (outside Kit, running the extension's code with Isaac's
    interpreter directly, it is that interpreter).
    """
    relative = "python.exe" if sys.platform == "win32" else os.path.join("bin", "python3")
    candidates = [Path(sys.prefix) / relative]
    try:
        import carb.tokens  # noqa: PLC0415 (Kit only)
        token = carb.tokens.get_tokens_interface().resolve("${python}")
        if token and "${" not in token:
            candidates.append(Path(token))
    except Exception:
        pass
    if sys.executable:
        candidates.append(Path(sys.executable))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


class CoProcessorApplication:

    @staticmethod
    def _child_environment() -> dict[str, str]:
        """This process's environment without the variables that would pull Kit's Python environment into a child
        (`_SCRUBBED_ENV`): the coprocessor, whichever launch path, and the first-start installer get this.

        Environment variables from Isaac Sim are passed to child processes and pollute the subprocess or venv, making
        it run in Isaac Sim's environment rather than the coprocessor's. The bundle runs under `-I`, which ignores
        the PYTHON* ones anyway; `LD_LIBRARY_PATH` and `LD_PRELOAD` matter for every path on Linux; the installer's
        `python3 -m venv` and pip would inherit all of them otherwise. `PATH` is kept: the installer finds the system
        Python through it.
        """
        env = os.environ.copy()
        for k in _SCRUBBED_ENV:
            env.pop(k, None)
        return env

    @staticmethod
    def _install_if_needed(installer_path: str, required_paths: list[str]) -> None:
        """Run the coprocessor installer (install.bat / install.sh) if any of `required_paths` is missing.

        The first-start install (ADR-0030, now the fallback of the unbundled zip, ADR-0037): the extension zip
        without a bundle ships no packages for the coprocessor, and a venv records the absolute path of the Python
        that created it, so it is created here, on this machine. The installer reuses an existing venv, so it also
        repairs a partial install. It runs synchronously and blocks Isaac Sim's start-up (~2 minutes the first
        time); moving it off the main loop is a follow-up.
        """
        if all(os.path.isfile(path) for path in required_paths):
            return
        if not os.path.isfile(installer_path):
            return
        if sys.platform == "win32":
            # A .bat file: CreateProcess runs it through cmd.exe
            args = [installer_path, "no_pause"]
        else:
            # Through `bash`, never as an executable: git records install.sh without the mode bit (100644), so a zip
            # built from a Linux checkout unpacks it as 0644 and exec() would fail with EACCES (found 2026-11-09).
            args = ["bash", installer_path, "no_pause"]
        _logger.info(f"Installing the coprocessor (first start): {' '.join(args)}")
        install_subprocess = subprocess.run(
            args=args,
            cwd=os.path.dirname(installer_path),
            env=CoProcessorApplication._child_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if install_subprocess.returncode != 0:
            _logger.error(f"coprocessor install return code:\n{install_subprocess.returncode}")
            _logger.error(f"coprocessor install stdout:\n{install_subprocess.stdout.decode()}")
            _logger.error(f"coprocessor install stderr:\n{install_subprocess.stderr.decode()}")
            raise Exception("Could not install coprocessor.")

    def _find_and_terminate_by_port(port: int, host: Optional[str] = None) -> None:
        # Only works on windows because it's a separate process
        # On linux, this kills isaac.
        # host = "0.0.0.0"
        if not isinstance(port, int):
            raise TypeError("port must be an int")
        if host is not None:
            if not isinstance(host, str):
                raise TypeError("host must be an Optional[str]")

        if host is not None:
            for conn in psutil.net_connections():
                if conn.laddr.port == port and conn.laddr.ip == host:
                    if conn.pid == 0:
                        return # This is a special case where the process is not running
                    try:
                        proc = psutil.Process(conn.pid)
                        proc.terminate()
                        proc.wait(timeout=5)
                    except (psutil.NoSuchProcess, psutil.TimeoutExpired):
                        proc.kill()
        else:
            for conn in psutil.net_connections():
                if conn.laddr.port == port:
                    if conn.pid == 0:
                        return # This is a special case where the process is not running
                    try:
                        psutil.Process(conn.pid).terminate()
                    except psutil.NoSuchProcess:
                        pass

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._port: Optional[int] = None
        self._log_threads: list[threading.Thread] = []
        self._command: list[str] = []

    @staticmethod
    def _command_line(app_directory: str, port: int) -> tuple[list[str], str]:
        """The command to run and a label for the log: the dev venv, the bundle, or the first-start install, in that
        order (the module docstring)."""
        if sys.platform == "win32":
            venv_python_path = f"{app_directory}/{_VENV_WINDOWS}/Scripts/python.exe"
            console_script_path = f"{app_directory}/{_VENV_WINDOWS}/Scripts/amt-dtp-iscp.exe"
            installer_path = f"{app_directory}/install.bat"
            dev_hint = f"run iscp\\dev.bat ({_VENV_WINDOWS})"
        elif sys.platform == "linux":
            venv_python_path = f"{app_directory}/{_VENV_LINUX}/bin/python"
            console_script_path = f"{app_directory}/{_VENV_LINUX}/bin/amt-dtp-iscp"
            installer_path = f"{app_directory}/install.sh"
            dev_hint = f"run `make dev` in iscp/ ({_VENV_LINUX})"
        else:
            raise Exception("Unsupported Platform")

        # 1. Development: coprocessor/ links to the repository's iscp/
        if os.path.isfile(f"{app_directory}/{_SOURCE_SCRIPT}"):
            if not os.path.isfile(venv_python_path):
                raise Exception(f"No coprocessor venv for development: {dev_hint}.")
            return [venv_python_path, "-m", _MODULE, "--port", f"{port}"], "development venv"

        # 2. The bundle for the running platform, on Isaac Sim's interpreter
        platform_name = running_platform()
        launcher = f"{app_directory}/{_SITE_PREFIX}{platform_name}/{_LAUNCHER}"
        if os.path.isfile(launcher):
            python = isaac_interpreter()
            if python is None:
                raise Exception(f"The coprocessor bundle for {platform_name} is present, but Isaac Sim's own Python"
                                f" interpreter was not found (expected under {sys.prefix}).")
            return [str(python), "-I", "-S", launcher, "--port", f"{port}"], f"bundle {_SITE_PREFIX}{platform_name} on Isaac Sim's interpreter"

        # 3. The first-start install (the unbundled zip)
        CoProcessorApplication._install_if_needed(installer_path, [venv_python_path, console_script_path])
        if os.path.isfile(console_script_path):
            return [console_script_path, "--port", f"{port}"], "first-start install (venv)"
        raise Exception(f"No coprocessor available to run: no development venv, no bundle for {platform_name}"
                        f" ({_SITE_PREFIX}{platform_name}/), and the installer left no console script.")

    def start(self, port: int = 8013) -> None:
        if self.is_running():
            raise RuntimeError("Process is already running.")

        _app_directory = f"{Path(__file__).parent.parent.parent.parent.parent.resolve()}/coprocessor"
        if not os.path.isdir(_app_directory):
            raise FileNotFoundError("_app_directory does not exist")

        args, source = self._command_line(_app_directory, port)
        # Whatever the launch path, the coprocessor watches this process and exits when it is gone, so a Kit that
        # ends without extension shutdown (fast shutdown, crash, kill) leaves no coprocessor behind holding the
        # port and the bundle's files (found in the first Tier 3 run, 2026-11-03).
        args = [*args, "--parent-pid", str(os.getpid())]
        self._command = args
        _logger.info(f"Starting the coprocessor from the {source}: {' '.join(args)}")

        env = CoProcessorApplication._child_environment()

        if sys.platform == "win32":
            # If Isaac Sim crashes or the user closes the app, this may leave
            #   rogue processes running.
            # Make sure a rogue instance isn't already running
            CoProcessorApplication._find_and_terminate_by_port(port)

            self._process = subprocess.Popen(
                args=args,
                cwd=_app_directory,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        elif sys.platform == "linux":
            # Tell the process to exit when isaac exits
            import ctypes, signal
            libc = ctypes.CDLL("libc.so.6", use_errno=True)
            PR_SET_PDEATHSIG = 1
            def _set_pdeathsig():
                # Runs in the child after fork, before exec
                libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)

            self._process = subprocess.Popen(
                args=args,
                cwd=_app_directory,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                preexec_fn=_set_pdeathsig,
                start_new_session=False,
            )
        else:
            raise Exception("Unsupported Platform")

        # Wait for uvicorn to start or fail and exit.
        for i in range(5):
            time.sleep(1.0)
            rc = self._process.returncode
            if self.has_exited():
                stdout = self.read_stdout()
                stderr = self.read_stderr()
                print(stderr)
                raise RuntimeError("Process exited unexpectedly.")

        self._port = port

        self._log_threads.clear()
        for label, stream in (("stdout", self._process.stdout), ("stderr", self._process.stderr)):
            t = threading.Thread(target=self._log, args=(stream, label), daemon=True, name=f"AMT DTP Cosim {label}")
            t.start()
            self._log_threads.append(t)

    def stop(self, timeout: float = 5.0) -> None:
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

        if sys.platform == "win32":
            # For good measure, try to terminate if still running
            if self._port is not None:
                CoProcessorApplication._find_and_terminate_by_port(self._port)

    def version(self, timeout: float = 2.0) -> Optional[str]:
        """The version the running coprocessor reports (`GET /api/application/version`), or None when it doesn't
        answer within `timeout` seconds. A short blocking call, made once after start (spec V3)."""
        if self._port is None:
            return None
        try:
            response = requests.get(f"http://127.0.0.1:{self._port}/api/application/version", timeout=timeout)
            response.raise_for_status()
            return response.text.strip().strip('"')
        except Exception as ex:
            _logger.warning(f"Could not read the coprocessor's version: {ex}")
            return None

    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def has_exited(self) -> bool:
        return self._process is not None and self._process.poll() is not None

    @property
    def exit_code(self) -> Optional[int]:
        if self._process is None:
            return None
        return self._process.poll()

    @property
    def pid(self) -> Optional[int]:
        if self._process is None:
            return None
        return self._process.pid

    def read_stdout(self) -> str:
        if self._process is None or self._process.stdout is None:
            return ""
        return self._process.stdout.read().decode()

    def read_stderr(self) -> str:
        if self._process is None or self._process.stderr is None:
            return ""
        return self._process.stderr.read().decode()

    def _log(self, stream, label):
        # Process logs sent from the coprocessor application
        for raw in stream:
            line = raw.decode(errors="replace").rstrip()
            if line:
                timestamp = datetime.now().astimezone(timezone.utc)
            frames = inspect.stack()
            _logger._log(LogEntry(timestamp, LogLevels.Trace, line, frames))

    def __repr__(self) -> str:
        status = "running" if self.is_running() else f"exited({self.exit_code})" if self.has_exited() else "not started"
        return f"BackgroundProcess(command={self._command}, status={status})"
