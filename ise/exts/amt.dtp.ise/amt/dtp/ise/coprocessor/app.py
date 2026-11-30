"""The coprocessor launcher configured for this extension (the launch paths and the supervision are the lib's
`amt.dtp.iss.coprocessor._launcher`, since 2026-11-10): the `coprocessor/` folder beside the extension, the running
platform from the environment record, Isaac Sim's own interpreter for the bundle, and, on Windows, the `psutil`
cleanup of a process left holding the port.

The setting that disables the launch altogether (`autostart_coprocessor`, read by `service/coprocessor.py`) is
unchanged: with it off, nothing here runs.
"""
import os
import sys
from pathlib import Path
from typing import Optional

import psutil

from amt.dtp.iss.coprocessor._launcher import CoProcessorLauncher

from ..isaac_record import running_platform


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


def terminate_by_port(port: int) -> None:
    """Terminate whatever process listens on ``port`` (a coprocessor left behind by an Isaac Sim that crashed or was
    closed). Windows only: on Linux the coprocessor dies with its parent (the launcher's death signal), and this
    would find Isaac Sim itself."""
    if not isinstance(port, int):
        raise TypeError("port must be an int")
    for connection in psutil.net_connections():
        if connection.laddr.port == port:
            if connection.pid == 0:
                return  # a special case where the process is not running
            try:
                psutil.Process(connection.pid).terminate()
            except psutil.NoSuchProcess:
                pass


def ready_client(timeout: float = 60.0):
    """A client for the coprocessor, returned once it can take a request (ADR-0053): the coprocessor starts in the
    background, so the code that needs it waits for it here, at most ``timeout`` seconds, and gets the lib's
    `CoProcessorNotReady` when it is still installing or starting then, or failed to start. With the autostart
    setting off there is nothing to wait for and the client is returned at once.

    Blocking: on Isaac Sim's main thread it holds the application for as long as it waits (only while a start is
    under way; afterwards it returns immediately). An API route uses `ready_client_async`.
    """
    from amt.dtp.iss.client.coprocessor import CoProcessorClient  # noqa: PLC0415
    from ..service.coprocessor import CoProcessorService  # noqa: PLC0415 (the service imports this module)
    CoProcessorService().wait_ready(timeout)
    return CoProcessorClient()


async def ready_client_async(timeout: float = 60.0):
    """`ready_client` for a coroutine: the wait runs on a worker thread, so the event loop stays free."""
    import asyncio  # noqa: PLC0415
    return await asyncio.to_thread(ready_client, timeout)


class CoProcessorApplication(CoProcessorLauncher):
    """The lib's launcher with this extension's folder, platform, interpreter and port cleanup."""

    def __init__(self):
        folder = Path(__file__).resolve().parents[4] / "coprocessor"
        super().__init__(
            folder,
            running_platform(),
            isaac_interpreter,
            terminate_port=terminate_by_port if sys.platform == "win32" else None,
        )
