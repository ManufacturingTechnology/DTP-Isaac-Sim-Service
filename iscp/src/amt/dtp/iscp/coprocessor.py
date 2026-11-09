import os
import sys
import asyncio
import signal
import argparse
import threading
import uvicorn
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from . import __version__

from .routers import routers

app = FastAPI(
    title="AMT Digital Testbed Platform (DTP) Isaac Sim Co-Processor (ISCP)",
    version=__version__,
#    description="A Simple Co-Processor",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
for router in routers:
    app.include_router(router, prefix="/api")

server: uvicorn.Server | None = None

@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, ex: Exception):
    print(f"Unhandled exception on {request.method} {request.url}, exception: {ex}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
        content={"detail": f"Internal server error: {ex}"}
    )

def handle_signal(signum, frame):
    print(f"Received signal {signum}, shutting down...")
    if server:
        server.should_exit = True

async def main(host: str = "0.0.0.0", port: int = 8013):
    global server
    config = uvicorn.Config(app, host=host, port=port)
    server = uvicorn.Server(config)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    print("starting!")

    await server.serve()

def _wait_for_process_exit(pid: int) -> None:
    """Block until the process `pid` no longer exists."""
    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes
        SYNCHRONIZE = 0x00100000
        INFINITE = 0xFFFFFFFF
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.wintypes.HANDLE
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            return  # already gone (or not ours to watch: treat as gone, the safe side for an orphan)
        try:
            kernel32.WaitForSingleObject(handle, INFINITE)
        finally:
            kernel32.CloseHandle(handle)
        return
    import time
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            pass  # exists, owned by someone else: alive
        if os.getppid() != pid and os.getppid() == 1:
            return  # we were the direct child and got re-parented to init
        time.sleep(1.0)


def _watch_parent(pid: int) -> None:
    """Exit when the parent process dies, so no coprocessor outlives the Isaac Sim that launched it.

    Kit can end without running extension shutdown (a fast shutdown, a crash, a killed process), in which case the
    extension never calls `stop()` and the coprocessor would keep running, holding its port and its bundle's files
    open (found 2026-11-03, the first Tier 3 run). The extension passes its own PID with `--parent-pid`; a daemon
    thread waits for that process to end, asks the server to stop, and after a short grace exits the process.
    """
    _wait_for_process_exit(pid)
    print(f"Parent process {pid} is gone, shutting down...")
    if server:
        server.should_exit = True
    threading.Timer(5.0, lambda: os._exit(0)).start()


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8013)
    parser.add_argument("--parent-pid", type=int, default=None,
                        help="exit when this process ends (the extension passes its own PID)")
    args = parser.parse_args()
    if args.parent_pid is not None:
        threading.Thread(target=_watch_parent, args=(args.parent_pid,), name="parent-watchdog", daemon=True).start()
    asyncio.run(main(host=args.host, port=args.port))

if __name__ == "__main__":
    run()
