"""Private (the leading underscore, ADR-0049): the extension's launcher, in the lib to be tested. Launch and supervise the coprocessor process (ADR-0037, build spec §7.2 C2–C4).

Where the coprocessor comes from is decided in :meth:`CoProcessorLauncher.command_line`, in this order:

1. **Development:** the application folder is a link to the repository's `iscp/` (detected by its source file being
   there), and the coprocessor runs as `python -m amt.dtp.iscp.coprocessor` from the per-OS venv that `iscp/dev.bat`
   or `make -C iscp dev` created (`venv-windows/` or `venv-linux/`, ADR-0029; an editable install of the lib and the
   coprocessor).
2. **The bundle** (a platform zip): `site-<os>-<arch>/` for the platform exists, and the coprocessor runs on the
   **host application's own interpreter** (Isaac Sim's `kit/python`, supplied by the caller), as
   `<python> -I -S <site>/launch.py --port <n>`: isolated from the host's environment and site-packages, with the
   bundle's packages first on its path. No install, no network, no system Python.
3. **The first-start install** (the unbundled zip, ADR-0030, the fallback while the bundles are new): `install.bat` /
   `install.sh` create a venv from the system Python and install the coprocessor wheel into it, then the venv's
   `amt-dtp-iscp` console script runs. Minutes the first time, and it needs network access.

Everything that is the host application's (where the folder is, which platform this is, where its interpreter is,
and how a process holding the port is found) is passed in, so the launcher runs and is tested on plain Python. The
extension's `amt.dtp.ise.coprocessor.app.CoProcessorApplication` is the launcher configured for Isaac Sim. Moved
from the extension on 2026-11-10 (the lib/extension refactor).

**Two ways to start** (ADR-0053). :meth:`CoProcessorLauncher.start_background` is what the extension uses: it returns
at once, and a worker thread installs if needed, launches the process and asks it for its version until it answers,
so the host application's main thread never waits (the first start of a freshly unpacked bundle takes about 12 s,
the first-start install minutes). The launcher is then in one **state**: ``stopped``, ``installing`` (the first-start
install is running), ``starting`` (the process is launched and has not answered yet), ``ready`` (it answered its
version route) or ``failed`` (the install failed or ran out of time, the process exited, or it never answered);
listeners are told every change, and :meth:`CoProcessorLauncher.wait_ready` is how a caller that needs the
coprocessor waits for it, up to a limit. The worker keeps watching a ``ready`` process: when it exits without a
stop, the state becomes ``failed`` with :attr:`CoProcessorLauncher.lost` set, so a coprocessor that died is never
reported as ready. :meth:`CoProcessorLauncher.start` is the blocking form (launch, then watch
for an early exit), kept for callers without a main loop to protect.
"""
import inspect
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import requests

from amt.dtp.iss.logging import LogEntry, LogLevels, _logger


class CoProcessorNotReady(RuntimeError):
    """The coprocessor cannot take a request: it is still installing or starting after the caller's limit, it
    failed to start, or it is stopped. ``state`` is the launcher's state then, ``error`` what a failed start
    reported (None otherwise)."""

    def __init__(self, message: str, state: str, error: Optional[str] = None):
        super().__init__(message)
        self.state = state
        self.error = error


class CoProcessorLauncher:
    """Starts the coprocessor from ``application_folder`` for ``platform`` (a record platform name,
    ``windows-x86_64`` / ``linux-x86_64`` / ``linux-aarch64``), supervises the process, and relays its output to
    the log.

    :param interpreter: Returns the host application's own Python interpreter (the bundle runs on it), or None when
        it can't be found; called only when a bundle is present.
    :param terminate_port: Terminates whatever process holds a port (a rogue coprocessor from an earlier host that
        ended without a shutdown); called before a start and after a stop when given. The extension passes its
        `psutil`-based one on Windows only.
    :param startup_wait: How long a blocking start watches the new process for an early exit, in seconds.
    :param install_timeout: How long the first-start install may run before the start fails, in seconds (15 minutes:
        the install downloads the coprocessor's packages, so its duration is the network's; the user, 2026-11-30).
    :param ready_timeout: How long a background start waits for the launched process to answer before it fails
        and the process is terminated, in seconds.
    :param poll_interval: The pause between two questions to a process that has not answered yet, in seconds.
    :param watch_interval: The pause between two looks at a process that is ready, to notice that it exited, in
        seconds.
    """

    # The states, in the order a successful background start passes through them, then the failure
    STATES = ("stopped", "installing", "starting", "ready", "failed")

    def __init__(
        self,
        application_folder: Path | str,
        platform: str,
        interpreter: Callable[[], Optional[Path]],
        *,
        terminate_port: Optional[Callable[[int], None]] = None,
        startup_wait: float = 5.0,
        install_timeout: float = 900.0,
        ready_timeout: float = 180.0,
        poll_interval: float = 0.2,
        watch_interval: float = 1.0,
    ):
        self._folder = Path(application_folder)
        if not isinstance(platform, str) or platform.split("-")[0] not in ("windows", "linux"):
            raise ValueError(f"platform must be a record platform name (windows-… or linux-…), not {platform!r}")
        self._platform = platform
        self._os = platform.split("-")[0]
        if not callable(interpreter):
            raise TypeError("interpreter must be a callable returning the host interpreter's path or None")
        self._interpreter = interpreter
        self._terminate_port = terminate_port
        self._startup_wait = float(startup_wait)
        self._install_timeout = float(install_timeout)
        self._ready_timeout = float(ready_timeout)
        self._poll_interval = float(poll_interval)
        self._watch_interval = float(watch_interval)

        self._process: Optional[subprocess.Popen] = None
        self._port: Optional[int] = None
        self._log_threads: list[threading.Thread] = []
        self._command: list[str] = []

        # The state (see the module docstring), written by the worker thread and by stop(), read from any thread
        self._lock = threading.RLock()
        self._state = "stopped"
        self._error: Optional[str] = None
        self._source: Optional[str] = None
        self._version: Optional[str] = None
        self._launched_at: Optional[float] = None
        self._ready_after: Optional[float] = None
        self._lost = False
        self._listeners: list[Callable[[str, "CoProcessorLauncher"], None]] = []
        self._worker: Optional[threading.Thread] = None
        self._stop_requested = threading.Event()

    @property
    def state(self) -> str:
        """One of :attr:`STATES`."""
        with self._lock:
            return self._state

    @property
    def error(self) -> Optional[str]:
        """What a failed start reported (None in every other state)."""
        with self._lock:
            return self._error

    @property
    def source(self) -> Optional[str]:
        """The launch path of the last start, as the log names it (None before the first launch)."""
        with self._lock:
            return self._source

    @property
    def reported_version(self) -> Optional[str]:
        """The version the coprocessor answered with when it became ready (None until then)."""
        with self._lock:
            return self._version

    @property
    def ready_after_s(self) -> Optional[float]:
        """Seconds from the launch of the process to its first answer (None until it is ready)."""
        with self._lock:
            return self._ready_after

    @property
    def lost(self) -> bool:
        """Whether the state is ``failed`` because a coprocessor that was ready exited on its own (False for a
        start that never became ready, and in every other state)."""
        with self._lock:
            return self._lost

    def status(self) -> dict:
        """The state and what goes with it, as one consistent snapshot (the Management API serves it)."""
        with self._lock:
            return {"state": self._state, "source": self._source, "error": self._error, "version": self._version,
                    "ready_after_s": self._ready_after, "lost": self._lost}

    def add_state_listener(self, listener: Callable[[str, "CoProcessorLauncher"], None]) -> None:
        """Call ``listener(state, launcher)`` on every state change, **on the thread that made the change** (the
        worker thread of a background start, or the caller of stop()): a listener that touches the host
        application hands over to its main loop itself. A listener that raises is logged and skipped."""
        if not callable(listener):
            raise TypeError("listener must be callable")
        with self._lock:
            self._listeners.append(listener)

    def _set_state(self, state: str, error: Optional[str] = None, lost: bool = False) -> None:
        """Change the state; ``lost`` is set with it, in the same step, so a snapshot never pairs ``lost`` with
        another state than the ``failed`` of a loss (every other change clears it)."""
        with self._lock:
            if state == self._state and error == self._error and lost == self._lost:
                return
            self._state, self._error, self._lost = state, error, lost
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(state, self)
            except Exception as ex:  # noqa: BLE001 (a listener must not break the start)
                _logger.warning(f"A coprocessor state listener failed on '{state}': {ex}")

    @property
    def application_folder(self) -> Path:
        return self._folder

    @property
    def platform(self) -> str:
        return self._platform

    @property
    def command(self) -> list[str]:
        """The command line of the last start (empty before the first)."""
        return list(self._command)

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

    @staticmethod
    def child_environment() -> dict[str, str]:
        """This process's environment without the variables that would pull the host's Python environment into a
        child: the coprocessor, whichever launch path, and the first-start installer get this.

        Environment variables from Isaac Sim are passed to child processes and pollute the subprocess or venv, making
        it run in Isaac Sim's environment rather than the coprocessor's. The bundle runs under `-I`, which ignores
        the PYTHON* ones anyway; `LD_LIBRARY_PATH` and `LD_PRELOAD` matter for every path on Linux; the installer's
        `python3 -m venv` and pip would inherit all of them otherwise. `PATH` is kept: the installer finds the system
        Python through it.
        """
        env = os.environ.copy()
        for key in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE", "LD_PRELOAD"):
            env.pop(key, None)
        return env

    def _paths(self) -> tuple[Path, Path, Path, str]:
        """The per-OS venv interpreter, console script and installer, and the hint for a missing dev venv."""
        if self._os == "windows":
            return (self._folder / "venv-windows" / "Scripts" / "python.exe",
                    self._folder / "venv-windows" / "Scripts" / "amt-dtp-iscp.exe",
                    self._folder / "install.bat", "run iscp\\dev.bat (venv-windows)")
        return (self._folder / "venv-linux" / "bin" / "python", self._folder / "venv-linux" / "bin" / "amt-dtp-iscp",
                self._folder / "install.sh", "run `make dev` in iscp/ (venv-linux)")

    def install_needed(self) -> bool:
        """Whether the next start will run the first-start install: no development source, no bundle for the
        platform, an installer present, and its venv incomplete."""
        venv_python, console_script, installer, _ = self._paths()
        if (self._folder / "src" / "amt" / "dtp" / "iscp" / "coprocessor.py").is_file():
            return False
        if (self._folder / f"site-{self._platform}" / "launch.py").is_file():
            return False
        return installer.is_file() and not (venv_python.is_file() and console_script.is_file())

    def command_line(self, port: int) -> tuple[list[str], str]:
        """The command to run and a label for the log: the dev venv, the bundle, or the first-start install, in that
        order (the module docstring). The first-start install runs the installer when its venv is missing."""
        venv_python, console_script, installer, dev_hint = self._paths()

        # 1. Development: the folder links to the repository's iscp/ (the editable install's source file is there)
        if (self._folder / "src" / "amt" / "dtp" / "iscp" / "coprocessor.py").is_file():
            if not venv_python.is_file():
                raise Exception(f"No coprocessor venv for development: {dev_hint}.")
            return [str(venv_python), "-m", "amt.dtp.iscp.coprocessor", "--port", str(port)], "development venv"

        # 2. The bundle for the platform, on the host's interpreter
        site = f"site-{self._platform}"
        launcher = self._folder / site / "launch.py"
        if launcher.is_file():
            python = self._interpreter()
            if python is None:
                raise Exception(f"The coprocessor bundle for {self._platform} is present, but the host application's"
                                f" own Python interpreter was not found (expected under {sys.prefix}).")
            return ([str(python), "-I", "-S", str(launcher), "--port", str(port)],
                    f"bundle {site} on the host application's interpreter")

        # 3. The first-start install (the unbundled zip)
        self._install_if_needed(installer, [venv_python, console_script])
        if console_script.is_file():
            return [str(console_script), "--port", str(port)], "first-start install (venv)"
        raise Exception(f"No coprocessor available to run: no development venv, no bundle for {self._platform}"
                        f" ({site}/), and the installer left no console script.")

    def start(self, port: int = 8013) -> None:
        """Start the coprocessor on ``port`` and watch it for ``startup_wait`` seconds; an early exit raises with
        what it wrote to stderr. Blocking (the first-start install included): a host with a main loop to keep free
        uses :meth:`start_background`. The state is ``starting`` afterwards, until :meth:`wait_ready` sees it
        answer."""
        if self.is_running() or self._worker_alive():
            raise RuntimeError("Process is already running.")
        self._begin()
        try:
            self._launch(port)
            # Wait for the server to start, or fail and exit.
            deadline = time.monotonic() + self._startup_wait
            while True:
                time.sleep(min(1.0, max(0.0, deadline - time.monotonic())))
                if self.has_exited():
                    stderr = self.read_stderr()
                    _logger.error(f"The coprocessor exited with code {self.exit_code} during start-up:\n{stderr}")
                    raise RuntimeError(f"The coprocessor exited unexpectedly (exit code {self.exit_code}):\n{stderr}")
                if time.monotonic() >= deadline:
                    break
        except Exception as ex:
            self._set_state("failed", str(ex))
            raise
        self._start_log_threads()

    def start_background(self, port: int = 8013) -> None:
        """Start the coprocessor on ``port`` without waiting: returns at once, and a worker thread runs the
        first-start install if it is needed (state ``installing``, at most ``install_timeout`` seconds), launches
        the process (``starting``) and asks it for its version until it answers (``ready``) or ``ready_timeout``
        passes, the process exits, or the install fails (``failed``, with :attr:`error`). Nothing is raised here
        for a failed start: the state, its listeners and :meth:`wait_ready` carry it."""
        if self.is_running() or self._worker_alive():
            raise RuntimeError("Process is already running.")
        stop = self._begin()
        self._set_state("installing" if self.install_needed() else "starting")
        self._worker = threading.Thread(target=self._run, args=(port, stop), daemon=True,
                                        name="AMT DTP coprocessor start")
        self._worker.start()

    def wait_ready(self, timeout: float = 60.0) -> str:
        """Block until the coprocessor is ready and return the version it reported; raise
        :class:`CoProcessorNotReady` when it failed, is stopped, is being installed, or is still starting after
        ``timeout`` seconds. For the code that is about to send it a request. An install is not waited for: it
        takes minutes, so the caller is told at once (the user, 2026-11-30)."""
        deadline = time.monotonic() + float(timeout)
        while True:
            state = self.state
            if state == "ready":
                return self.reported_version or ""
            if state == "failed":
                what = "is not running" if self.lost else "failed to start"
                raise CoProcessorNotReady(f"The coprocessor {what}: {self.error}", state, self.error)
            if state == "stopped":
                raise CoProcessorNotReady("The coprocessor is not started.", state)
            if state == "installing":
                raise CoProcessorNotReady("The coprocessor is being installed (the first start downloads its "
                                          "packages, which takes several minutes); try again when it is ready.", state)
            if not self._worker_alive():
                # A blocking start() left it 'starting' and nothing is asking: ask here
                if self.has_exited():
                    self._set_state("failed", f"The coprocessor exited (exit code {self.exit_code}).")
                    continue
                version = self.version(timeout=1.0, quiet=True)
                if version is not None:
                    self._mark_ready(version)
                    continue
            if time.monotonic() >= deadline:
                raise CoProcessorNotReady(f"The coprocessor is still starting after {float(timeout):.0f} s; "
                                          f"try again when it is ready.", state)
            time.sleep(0.05)

    def _worker_alive(self) -> bool:
        worker = self._worker
        return worker is not None and worker.is_alive()

    def _begin(self) -> threading.Event:
        """Reset what a previous start left and return this start's stop flag."""
        with self._lock:
            self._stop_requested = threading.Event()
            self._version = None
            self._ready_after = None
            self._launched_at = None
            self._lost = False
            return self._stop_requested

    def _run(self, port: int, stop: threading.Event) -> None:
        """The worker of a background start (see :meth:`start_background`)."""
        try:
            self._launch(port)  # runs the first-start install before, when it is needed
            deadline = (self._launched_at or time.monotonic()) + self._ready_timeout
            while not stop.is_set():
                if self.has_exited():
                    stderr = self.read_stderr()
                    raise RuntimeError(f"The coprocessor exited unexpectedly (exit code {self.exit_code}):\n{stderr}")
                version = self.version(timeout=1.0, quiet=True)
                if version is not None:
                    self._mark_ready(version)
                    self._watch(stop)
                    return
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"The coprocessor did not answer within {self._ready_timeout:.0f} s of its launch.")
                stop.wait(self._poll_interval)
        except Exception as ex:  # noqa: BLE001 (every failure becomes the 'failed' state)
            if stop.is_set():
                return
            _logger.error(f"The coprocessor could not be started: {ex}")
            self._terminate_process()
            self._set_state("failed", str(ex))
            return
        self._terminate_process()  # stopped while it was starting

    def _watch(self, stop: threading.Event) -> None:
        """Until a stop: notice that the ready process exited on its own, and say so (state ``failed``, ``lost``).
        Its output went to the log while it ran (the relay threads), which is where its last words are."""
        while not stop.wait(self._watch_interval):
            if self.has_exited():
                if stop.is_set():
                    return
                message = (f"The coprocessor stopped unexpectedly (exit code {self.exit_code}) after it had been "
                           f"running; its last output is in the log.")
                _logger.error(message)
                self._set_state("failed", message, lost=True)
                return

    def _mark_ready(self, version: str) -> None:
        with self._lock:
            if self._state == "ready":
                return
            self._version = version
            if self._launched_at is not None:
                self._ready_after = time.monotonic() - self._launched_at
            after = self._ready_after
        self._start_log_threads()
        _logger.info(f"Coprocessor ready {after:.1f} s after its launch (from the {self.source})" if after is not None
                     else "Coprocessor ready")
        self._set_state("ready")

    def _launch(self, port: int) -> None:
        """Resolve the launch path (installing first when the unbundled zip needs it) and start the process."""
        if not self._folder.is_dir():
            raise FileNotFoundError(f"The coprocessor folder does not exist: {self._folder}")

        args, source = self.command_line(port)
        if self._stop_requested.is_set():
            raise RuntimeError("The start was cancelled.")
        with self._lock:
            self._source = source
        self._set_state("starting")
        # Whatever the launch path, the coprocessor watches this process and exits when it is gone, so a host that
        # ends without a shutdown (fast shutdown, crash, kill) leaves no coprocessor behind holding the port and the
        # bundle's files (found in the first Tier 3 run, 2026-11-03).
        args = [*args, "--parent-pid", str(os.getpid())]
        self._command = args
        _logger.info(f"Starting the coprocessor from the {source}: {' '.join(args)}")

        # A host that crashed or was closed may have left a coprocessor running on the port.
        if self._terminate_port is not None:
            self._terminate_port(port)

        options: dict = {}
        if sys.platform == "linux":
            # Tell the kernel to kill the child when this process exits (runs in the child after fork, before exec).
            import ctypes  # noqa: PLC0415 (Linux only)
            import signal  # noqa: PLC0415
            libc = ctypes.CDLL("libc.so.6", use_errno=True)
            pr_set_pdeathsig = 1

            def set_parent_death_signal():
                libc.prctl(pr_set_pdeathsig, signal.SIGKILL, 0, 0, 0)

            options = {"preexec_fn": set_parent_death_signal, "start_new_session": False}

        self._process = subprocess.Popen(
            args=args,
            cwd=str(self._folder),
            env=self.child_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **options,
        )
        with self._lock:
            self._launched_at = time.monotonic()
        self._port = port

    def _start_log_threads(self) -> None:
        """Relay the process's output to the log from now on. Started only once the process is up: until then its
        stderr stays unread, so that an early exit can be reported with what it wrote."""
        if self._process is None:
            return
        self._log_threads.clear()
        for label, stream in (("stdout", self._process.stdout), ("stderr", self._process.stderr)):
            thread = threading.Thread(target=self._log, args=(stream, label), daemon=True,
                                      name=f"AMT DTP coprocessor {label}")
            thread.start()
            self._log_threads.append(thread)

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the coprocessor, or a background start that is under way. A first-start install that is running is
        not interrupted (the installer is one blocking call); its worker ends without launching once it returns."""
        self._stop_requested.set()
        installing = self.state == "installing"
        self._terminate_process(timeout)
        # Let the worker of a background start finish: it may have been about to launch, and it terminates what it
        # launched once it sees the stop. Not during an install, whose one blocking call may run for minutes.
        worker = self._worker
        if worker is not None and worker is not threading.current_thread() and not installing:
            worker.join(timeout=timeout)
            self._terminate_process(timeout)

        # For good measure: whatever still holds the port
        if self._process is not None and self._terminate_port is not None and self._port is not None:
            self._terminate_port(self._port)
        self._set_state("stopped")

    def _terminate_process(self, timeout: float = 5.0) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    def version(self, timeout: float = 2.0, quiet: bool = False) -> Optional[str]:
        """The version the running coprocessor reports (`GET /api/application/version`), or None when it doesn't
        answer within `timeout` seconds. A short blocking call (spec V3); ``quiet`` leaves the warning out, for the
        repeated question of a start that is waiting for the first answer."""
        if self._port is None:
            return None
        try:
            response = requests.get(f"http://127.0.0.1:{self._port}/api/application/version", timeout=timeout)
            response.raise_for_status()
            return response.text.strip().strip('"')
        except Exception as ex:
            if not quiet:
                _logger.warning(f"Could not read the coprocessor's version: {ex}")
            return None

    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def has_exited(self) -> bool:
        return self._process is not None and self._process.poll() is not None

    def read_stdout(self) -> str:
        if self._process is None or self._process.stdout is None:
            return ""
        return self._process.stdout.read().decode()

    def read_stderr(self) -> str:
        if self._process is None or self._process.stderr is None:
            return ""
        return self._process.stderr.read().decode()

    def _install_if_needed(self, installer: Path, required: list[Path]) -> None:
        """Run the coprocessor installer (install.bat / install.sh) if any of ``required`` is missing.

        The first-start install (ADR-0030, now the fallback of the unbundled zip, ADR-0037): the extension zip
        without a bundle ships no packages for the coprocessor, and a venv records the absolute path of the Python
        that created it, so it is created here, on this machine. The installer reuses an existing venv, so it also
        repairs a partial install. It is one blocking call (minutes the first time: it downloads the packages), so
        a host runs it on the worker thread of :meth:`start_background`, in the state ``installing`` (ADR-0053), and
        it is given ``install_timeout`` seconds.
        """
        if all(path.is_file() for path in required):
            return
        if not installer.is_file():
            return
        if self._os == "windows":
            # A .bat file: CreateProcess runs it through cmd.exe
            args = [str(installer), "no_pause"]
        else:
            # Through `bash`, never as an executable: git records install.sh without the mode bit (100644), so a zip
            # built from a Linux checkout unpacks it as 0644 and exec() would fail with EACCES (found 2026-11-09).
            args = ["bash", str(installer), "no_pause"]
        _logger.info(f"Installing the coprocessor (first start): {' '.join(args)}")
        try:
            completed = subprocess.run(
                args=args,
                cwd=str(installer.parent),
                env=self.child_environment(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self._install_timeout,
            )
        except subprocess.TimeoutExpired as ex:
            _logger.error(f"The coprocessor install did not finish within {self._install_timeout:.0f} s")
            raise Exception(f"Could not install coprocessor: the installer did not finish within "
                            f"{self._install_timeout:.0f} s (it downloads the coprocessor's packages; check the "
                            f"network, then start again: it resumes with what is already installed).") from ex
        if completed.returncode != 0:
            _logger.error(f"coprocessor install return code:\n{completed.returncode}")
            _logger.error(f"coprocessor install stdout:\n{completed.stdout.decode()}")
            _logger.error(f"coprocessor install stderr:\n{completed.stderr.decode()}")
            raise Exception("Could not install coprocessor.")

    def _log(self, stream, label: str) -> None:
        # Relay the coprocessor's output lines to the log, as they arrive
        for raw in stream:
            line = raw.decode(errors="replace").rstrip()
            if not line:
                continue
            timestamp = datetime.now().astimezone(timezone.utc)
            frames = inspect.stack()
            _logger._log(LogEntry(timestamp, LogLevels.Trace, line, frames))

    def __repr__(self) -> str:
        status = "running" if self.is_running() else f"exited({self.exit_code})" if self.has_exited() else "not started"
        return f"{type(self).__name__}(command={self._command}, status={status}, state={self.state})"
