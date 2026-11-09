"""Start the coprocessor from the bundle folder this file sits in, on Isaac Sim's own interpreter.

The build copies this file into each per-platform bundle, `exts/amt.dtp.ise/coprocessor/site-<os>-<arch>/`, next to
the coprocessor's packages (the coprocessor wheel, the lib wheel and their dependencies, unpacked from wheels by
`pip install --target`; build spec `docs/agents/Specs/repository-and-build.md` §7.2 C1, ADR-0037). The extension
runs it as

    <isaac-sim>/kit/python/python.exe -I -S <site>/launch.py --port <n>      (Windows)
    <isaac-sim>/kit/python/bin/python3 -I -S <site>/launch.py --port <n>     (Linux)

`-I` ignores every PYTHON* environment variable and the user site, `-S` skips site-packages, so nothing from Kit's
environment or from Isaac's own `site-packages` leaks into the coprocessor (C2). Isolated mode also leaves the
script's folder OFF `sys.path`, so this file puts its own folder first and hands over to the coprocessor's entry
point (`amt.dtp.iscp.coprocessor:run`, the same function behind the `amt-dtp-iscp` console script), with the
command line untouched (`--host`, `--port`). Only the standard library is imported before the path is set.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from amt.dtp.iscp.coprocessor import run  # noqa: E402 (after the path is set, on purpose)

if __name__ == "__main__":
    run()
