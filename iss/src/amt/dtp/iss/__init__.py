"""The Python interface to the AMT DTP Isaac Sim Service (ISS): models, clients, the control APIs, packaging,
geometry, input devices and logging. Pure Python, no Isaac Sim dependency.

The version comes from the installed distribution's metadata (`amt-dtp-iss`, written by the build from the
extension's `extension.toml`; ADR-0035). An import from a source tree that isn't installed, such as the lib linked
into the extension's `pip_prebundle` for development, reports `0.0.0+unknown`.
"""
from importlib.metadata import PackageNotFoundError, distributions as _distributions, version as _distribution_version
from pathlib import Path as _Path

_DISTRIBUTION = "amt-dtp-iss"


def _version() -> str:
    try:
        return _distribution_version(_DISTRIBUTION)
    except PackageNotFoundError:
        pass
    # Inside Isaac Sim, Kit's fast importer serves extension modules itself and takes their folders off `sys.path`,
    # so importlib's metadata finders never see the `.dist-info` that `pip install --target` wrote next to this
    # package in `pip_prebundle` (found in the first Tier 3 run, 2026-11-03). Look there explicitly: this file is
    # `<site>/amt/dtp/iss/__init__.py`, so the site folder is three levels up. A development link has no
    # `.dist-info` beside it and keeps reporting the unknown version, as documented.
    site = _Path(__file__).parents[3]
    for distribution in _distributions(name=_DISTRIBUTION, path=[str(site)]):
        found = distribution.version
        if found:
            return found
    return "0.0.0+unknown"


__version__ = _version()
