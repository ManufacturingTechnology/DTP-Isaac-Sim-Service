"""The coprocessor exits when the process named by `--parent-pid` ends (no orphans after a Kit fast shutdown).

Starts a throwaway "parent" (a sleeping Python), starts the coprocessor on a free port watching that parent's PID,
waits until the server answers, kills the parent, and asserts the coprocessor process ends by itself.
"""
import socket
import subprocess
import sys
import time
import urllib.request

import pytest


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_http(url: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return True
        except Exception:
            time.sleep(0.2)
    return False


def test_coprocessor_exits_when_parent_dies():
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    coprocessor = None
    try:
        port = _free_port()
        coprocessor = subprocess.Popen(
            [sys.executable, "-m", "amt.dtp.iscp.coprocessor", "--host", "127.0.0.1", "--port", str(port),
             "--parent-pid", str(parent.pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        assert _wait_http(f"http://127.0.0.1:{port}/api/application/ping", timeout=60), "the coprocessor did not start"
        assert coprocessor.poll() is None

        parent.kill()
        parent.wait(timeout=10)

        deadline = time.monotonic() + 20
        while coprocessor.poll() is None and time.monotonic() < deadline:
            time.sleep(0.2)
        assert coprocessor.poll() is not None, "the coprocessor outlived its parent"
    finally:
        for process in (coprocessor, parent):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=10)
