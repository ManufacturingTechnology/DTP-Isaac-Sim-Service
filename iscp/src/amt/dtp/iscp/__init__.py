"""The AMT DTP Isaac Sim Co-Processor (ISCP). The version comes from the installed distribution's metadata
(`amt-dtp-iscp`, written by the build from the extension's `extension.toml`; ADR-0035); when the package isn't
installed it reports `0.0.0+unknown`."""
from importlib.metadata import PackageNotFoundError, version as _distribution_version

try:
    __version__ = _distribution_version("amt-dtp-iscp")
except PackageNotFoundError:
    __version__ = "0.0.0+unknown"
