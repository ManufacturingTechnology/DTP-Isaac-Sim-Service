#!/usr/bin/env python3
"""The artifact privacy check: nothing in dist/ may identify the machine or the person that built it.

    python3 .github/scripts/check-artifacts.py [dist-folder ...]      (default: dist/ at the repository root)

It opens every .zip and .whl in the folder (and the wheels inside the zips) and fails when it finds

  * a `direct_url.json` member: pip writes it into a distribution's .dist-info when the distribution was installed
    from a path or a URL instead of by name (PEP 610, https://peps.python.org/pep-0610/), and it then holds the
    absolute path of the wheel on the build host. The build installs its own wheels by name (`--no-index
    --find-links`), so the file is never written; this check keeps it that way.
  * the build host's own locations anywhere in a member's bytes: the repository's absolute path, the home folder,
    and, under WSL, the Windows forms of both (the drive mount and the drive-letter spelling, and the Windows home
    folder the checkout sits in).

Third-party wheels carry their own builders' paths (compiled modules, `__config__.py`); those are not ours and are
not looked for. The check prints member names and counts, never the matched text. Standard library only; the root
`make check` runs it after a build (`artifact-check`), and CI with it.
"""
from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERIC_ACCOUNTS = {"user", "runner", "runneradmin", "root", "ubuntu", "build", "builder", "vsts", "circleci",
                    "docker", "admin", "administrator", "work", "dev", "ci"}


def needles() -> dict[str, bytes]:
    """The build host's locations, lowercased, by label. Short or generic paths are left out (a bare root folder)."""
    found: dict[str, bytes] = {}

    def add(label: str, path: str) -> None:
        text = path.rstrip("/\\")
        if len(text) >= 8 and text.count("/") + text.count("\\") >= 2:
            found[label] = text.lower().encode("utf-8")

    places = [("the repository's path", str(ROOT))]
    # A generic account's home folder (a CI runner's, a container's, WSL's default) identifies nobody and appears in
    # third-party files on its own: in documentation examples, and in wheels that were built on the same kind of
    # runner (found 2026-11-30: fastapi's README and numpy's docstrings name such a folder). Only a personal home
    # folder is looked for.
    if Path.home().name.lower() not in GENERIC_ACCOUNTS:
        places.append(("the home folder", str(Path.home())))
    for label, path in places:
        add(label, path)
        add(label + " (forward slashes)", path.replace("\\", "/"))
        # Under WSL a checkout on a Windows drive is under the drive's mount: the Windows form of the same path,
        # and the Windows home folder it sits in, identify the person as well
        mount = re.match(r"^/mnt/([a-z])/(.*)$", path)
        if mount:
            drive, rest = mount.group(1), mount.group(2)
            windows = f"{drive}:\\" + rest.replace("/", "\\")
            add(label + " (Windows form)", windows)
            add(label + " (Windows form, forward slashes)", windows.replace("\\", "/"))
            parts = rest.split("/")
            if len(parts) >= 2 and parts[0].lower() == "users":
                add("the Windows home folder (WSL mount)", f"/mnt/{drive}/{parts[0]}/{parts[1]}")
                add("the Windows home folder", f"{drive}:\\{parts[0]}\\{parts[1]}")
                add("the Windows home folder (forward slashes)", f"{drive}:/{parts[0]}/{parts[1]}")
    return found


def scan(name: str, data: bytes, wanted: dict[str, bytes], problems: list[str], depth: int = 0) -> int:
    """Check one member; a wheel or zip inside is opened too. Returns the number of members looked at."""
    if name.endswith("direct_url.json"):
        problems.append(f"{name}: a direct_url.json (the installed wheel's path on the build host)")
    if depth < 2 and name.lower().endswith((".whl", ".zip")) and data[:2] == b"PK":
        count = 0
        with zipfile.ZipFile(io.BytesIO(data)) as inner:
            for member in inner.infolist():
                if not member.is_dir():
                    count += scan(f"{name}!{member.filename}", inner.read(member), wanted, problems, depth + 1)
        return count
    lowered = data.lower()
    for label, needle in wanted.items():
        hits = lowered.count(needle)
        if hits:
            problems.append(f"{name}: {label}, {hits} time(s)")
    return 1


def main(argv: list[str]) -> int:
    folders = [Path(a) for a in argv] or [ROOT / "dist"]
    wanted = needles()
    archives = sorted(p for folder in folders for p in folder.glob("*") if p.suffix in (".zip", ".whl"))
    if not archives:
        print(f"artifact-check: no .zip or .whl in {', '.join(str(f) for f in folders)}; run `make build` first",
              file=sys.stderr)
        return 1
    failed = False
    for archive in archives:
        problems: list[str] = []
        members = 0
        with zipfile.ZipFile(archive) as outer:
            for member in outer.infolist():
                if not member.is_dir():
                    members += scan(member.filename, outer.read(member), wanted, problems)
        if problems:
            failed = True
            print(f"artifact-check: {archive.name}: {len(problems)} problem(s) in {members} files")
            for line in problems[:20]:
                print(f"  {line}")
            if len(problems) > 20:
                print(f"  ... and {len(problems) - 20} more")
        else:
            print(f"artifact-check: {archive.name}: clean ({members} files; no direct_url.json, none of the build"
                  f" host's {len(wanted)} location forms)")
    if failed:
        print("artifact-check: FAILED. Install the build's own wheels by name (--no-index --find-links), and keep"
              " absolute paths out of generated files; do not publish these artifacts.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
