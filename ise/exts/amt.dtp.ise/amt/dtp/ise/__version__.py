"""The extension's version, read from its own `config/extension.toml` (the one place the repository's version is
set, ADR-0035); nothing is stamped into this file by the build.

Kit parses that file when it loads the extension and exposes the result through the extension manager; it is
used when this module is imported inside Kit, and the file is parsed directly otherwise (offline harnesses, tests),
with the same result.
"""
import re
from pathlib import Path

_CONFIG = Path(__file__).resolve().parent.parent.parent.parent / "config" / "extension.toml"
_UNKNOWN = "0.0.0+unknown"


def _from_kit() -> str | None:
    """The version from Kit's extension manager, when running inside Kit; None otherwise."""
    try:
        import omni.kit.app  # noqa: PLC0415 (Kit only)
        manager = omni.kit.app.get_app().get_extension_manager()
        ext_id = manager.get_extension_id_by_module(__name__.rsplit(".", 1)[0] + ".extension")
        return str(manager.get_extension_dict(ext_id)["package"]["version"]) if ext_id else None
    except Exception:
        return None


def _from_file() -> str:
    """The `version` of `[package]` in extension.toml, parsed with tomllib, else with the same one-line rule as
    `.github/scripts/read-version.sh` (an anchored `version = "..."` line)."""
    try:
        text = _CONFIG.read_text(encoding="utf-8")
    except OSError:
        return _UNKNOWN
    try:
        import tomllib  # noqa: PLC0415 (Python 3.11+)
        return str(tomllib.loads(text)["package"]["version"])
    except Exception:
        match = re.search(r'^version\s*=\s*"([^"]*)"', text, re.MULTILINE)
        return match.group(1) if match else _UNKNOWN


__version__: str = _from_kit() or _from_file()


def pep440(version: str) -> str:
    """The PEP 440 form of a repository version (`0.1.0-alpha.4` -> `0.1.0a4`), which is how the lib and the
    coprocessor report theirs (their metadata is normalized by setuptools); other strings are returned unchanged."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:-(alpha|beta|rc)\.(\d+))?", version)
    if match is None:
        return version
    base, stage, number = match.groups()
    return base if stage is None else f"{base}{ {'alpha': 'a', 'beta': 'b', 'rc': 'rc'}[stage] }{number}"


def same_version(a: str, b: str) -> bool:
    """Whether two version strings name the same version, whichever spelling each uses."""
    return pep440(a) == pep440(b)
