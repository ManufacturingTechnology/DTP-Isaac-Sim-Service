#!/usr/bin/env python3
"""Fail the build when something we ship, or install by default, carries a license we haven't cleared.

Run by the root makefile (`make license-check`, part of `make all`), so a local build and CI both catch it.

WHAT IT CHECKS
    Two scopes (build spec section 5.4, P1 and P2; ADR-0040), as the root makefile passes them:
    P1, everything we depend on, extras included, one closure per run (each run is one pip install into a
    throwaway venv):
      - the lib wheel with every extra (`server`, `usd`, `dev`), the coprocessor wheel with its `dev` extra (the
        opt-in `step` extra is excluded on purpose: cascadio) and the extension's prebundled packages
        (ise/exts/amt.dtp.ise/config/requirements.txt), held to the Isaac Sim environment record's versions with
        its constraints file (`-c`);
      - the docs tooling (docs/requirements.txt), a separate environment with its own frozen pins.
    P2, everything we redistribute: each coprocessor bundle the build unpacked into
    ise/exts/amt.dtp.ise/coprocessor/site-<os>-<arch>/ (`--installed DIR`, one run per platform), read from the
    `*.dist-info/METADATA` files in the folder (or the `*.whl` files in a wheel folder), with nothing installed.
    Every distribution's declared license is read from its metadata (License-Expression, else License, else the
    "License ::" classifiers). A dependency that is not redistributed still needs a license we can use: "not
    redistributed" is part of a REVIEWED reason, never a reason to skip.

WHAT IT DOESN'T CHECK
    NVIDIA's runtime (Isaac Sim, Omniverse Kit, cuMotion): required, never shipped, users accept NVIDIA's terms.
    Non-Python assets bundled in the built docs site (see the extension's THIRD-PARTY-NOTICES.md). Native libraries a
    wheel bundles without declaring them: reviewed in REVIEWED and REVIEWED_NATIVE below, and named in the shipped
    notices by generate-notices.py from ise/notices-extra.toml (P2; the review itself is spec section 7.4).

POLICY
    A license expression passes when every AND-term has at least one OR-alternative in ALLOWED. Anything else
    (GPL, AGPL, LGPL, SSPL, proprietary, unknown) fails, unless the package is in REVIEWED with a reason.
    Packages in FORBIDDEN fail whatever they declare (their metadata understates what the wheel contains).

Usage: check-licenses.py WHEEL_OR_REQUIREMENT... [-r REQUIREMENTS_FILE]... [-c CONSTRAINTS_FILE]
    (every argument is passed to `pip install`)
       check-licenses.py --installed DIR
    (DIR holds `*.dist-info` folders, as `pip install --target` leaves them, or `*.whl` files; nothing is installed)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from email.parser import HeaderParser
from pathlib import Path

# Permissive licenses (SPDX ids, plus the classifier/free-text spellings packages actually use).
ALLOWED = {
    "MIT", "MIT-0", "MIT-CMU", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Apache-2.0", "PSF-2.0",
    "Python-2.0", "CNRI-Python", "Zlib", "CC0-1.0", "Unlicense", "HPND",
    "MIT License", "The MIT License (MIT)", "BSD License", "Apache Software License", "Apache 2.0",
    "Python Software Foundation License", "ISC License (ISCL)", "zlib/libpng License",
}

# Reviewed exceptions: package -> reason. Keep this list short and explain each entry.
REVIEWED = {
    "certifi": "MPL-2.0 (weak, file-level copyleft): used unmodified, so no obligation reaches our code.",
    "pathspec": "MPL-2.0, the same weak, file-level copyleft as certifi: a dependency of mypy (the lib's and the "
                "coprocessor's `dev` extras) and of mkdocs (the docs tooling), used unmodified and never shipped; "
                "its obligations reach only its own files, so none reaches our code (found 2026-11-03 when the "
                "check was extended to every extra, ADR-0040 P1).",
    "numpy": "Its wheels bundle OpenBLAS with LAPACK (BSD-3-Clause), libgfortran (GPL-3.0-or-later WITH "
             "GCC-exception-3.1; a separate .so on Linux, linked into the OpenBLAS DLL on Windows) and, on Linux "
             "x86_64, libquadmath (LGPL-2.1-or-later, a separate .so). We REDISTRIBUTE the unmodified wheels in the "
             "coprocessor's platform bundles (ADR-0037): the wheel's LICENSE.txt enumerates each bundled library "
             "with its license and includes the GCC Runtime Library Exception and the LGPL text, so the exception's "
             "and the LGPL's (separate, replaceable shared library) obligations are met by shipping the wheel as it "
             "is; our notices name them too (ise/notices-extra.toml). The Windows wheel also carries msvcp140.dll: "
             "REVIEWED_NATIVE. Reviewed 2026-11-03 against the cp312 wheels (build spec section 7.4).",
    "scipy": "The same OpenBLAS / libgfortran / libquadmath set as numpy (Windows: only the OpenBLAS DLL), "
             "redistributed unmodified in the platform bundles with the same enumeration and texts in its "
             "LICENSE.txt, so the same reasoning applies. Reviewed 2026-11-03 (build spec section 7.4).",
    "usd-core": "LicenseRef-TOST-1.0 (Tomorrow Open Source Technology License 1.0), reviewed 2026-11-03 against the "
                "wheel's LICENSE.txt: the Apache-2.0 text with one change, a narrower section 6 (trademarks: use of "
                "the licensor's names only as section 4(c) and the NOTICE file require); copyright and patent grants "
                "and the redistribution conditions are Apache-2.0's. Permissive; no SPDX id because it is not an "
                "OSI-approved text, so it can't go into ALLOWED (LicenseRef- ids are not stable identifiers). Test "
                "and `usd`-extra dependency of the lib only, pinned to the Isaac Sim environment record; not "
                "redistributed in any artifact (Isaac Sim provides pxr). If it ever is, the attribution obligations "
                "are Apache-2.0's and its LICENSE.txt travels with the wheel. Re-read the wheel's license when the "
                "record's usd version changes (ADR-0040, build spec section 5.4).",
}

# Native code inside wheels that is not open source and is not a distribution of its own, so it has no row of its
# own: library -> (the distributions whose wheels carry it, the platforms, the reason). Printed as a reviewed note
# when a `--installed` bundle on one of those platforms contains one of those distributions. The shipped notices
# carry the same facts and the link (ise/notices-extra.toml, a [[credit]] entry).
REVIEWED_NATIVE = {
    "msvcp140.dll": {
        "in": ("numpy", "manifold3d"),
        "platforms": ("windows-x86_64",),
        "reason": "the Microsoft Visual C++ runtime library, copied unmodified into the numpy and manifold3d Windows "
                  "wheels by delvewheel when their maintainers repaired them (the wheels' DELVEWHEEL files record "
                  "it; numpy 2.3.1: numpy.libs/msvcp140-*.dll, manifold3d 3.4.1: next to its extension module, V "
                  "2026-11-03). Proprietary, not open source; Microsoft lists the Visual C++ runtime files among "
                  "the Distributable Code of Visual Studio 2022, which licensed users may copy and distribute with "
                  "their programs unmodified (https://learn.microsoft.com/en-us/visualstudio/releases/2022/"
                  "redistribution; https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files). "
                  "We redistribute the wheels as their maintainers published them, the position of every Python "
                  "application that ships numpy on Windows; Isaac Sim's Kit does not ship msvcp140.dll itself, so "
                  "the bundled copy is what the coprocessor loads. Named in the shipped notices with the link. "
                  "Reviewed 2026-11-03 (build spec section 7.4, ADR-0040).",
    },
}

# Fail whatever the metadata says: the wheel bundles copyleft code its metadata doesn't declare.
FORBIDDEN = {
    "cascadio": "Its wheel bundles OpenCASCADE (LGPL-2.1 with an exception) but declares only MIT. Keep it behind "
                "the coprocessor's opt-in `step` extra.",
}

# Our own packages and the venv's tooling.
SKIP = {"amt-dtp-iss", "amt-dtp-iscp", "pip", "setuptools", "wheel"}

INSPECT = r"""
import importlib.metadata as md, json
out = []
for d in md.distributions():
    m = d.metadata
    out.append({
        "name": m["Name"], "version": d.version,
        "expression": m.get("License-Expression") or "",
        "license": (m.get("License") or "").strip(),
        "classifiers": [c.split(" :: ")[-1] for c in (m.get_all("Classifier") or []) if c.startswith("License ::")],
    })
print(json.dumps(out))
"""


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def declared(dist: dict) -> str:
    """The license as declared: the SPDX expression if there is one, else a short License field when it is a
    license we recognize, else the classifiers joined with OR (a package listing several license classifiers offers
    each of them; some put only a label such as "Dual License" or "UNKNOWN" in the License field, seen 2026-11-03
    with python-dateutil and mergedeep, whose classifiers and license files say BSD/Apache-2.0 and MIT), else the
    first line of a long License field."""
    if dist["expression"]:
        return dist["expression"]
    lic = dist["license"]
    short = lic if lic and len(lic) <= 80 and "\n" not in lic else ""
    if short and passes(short):
        return short
    classifiers = [c for c in dist["classifiers"] if c != "OSI Approved"]
    if classifiers:
        return " OR ".join(classifiers)
    return short or (lic.splitlines()[0][:80] if lic else "")


def passes(expression: str) -> bool:
    if not expression:
        return False
    text = expression.replace("(", " ").replace(")", " ")
    for term in re.split(r"\s+AND\s+", text):
        alternatives = [a.strip() for a in re.split(r"\s+OR\s+", term) if a.strip()]
        if not any(a in ALLOWED for a in alternatives):
            return False
    return True


def from_metadata(text: str) -> dict:
    """One distribution's record, in INSPECT's shape, from the text of its METADATA file."""
    m = HeaderParser().parsestr(text)
    return {
        "name": m["Name"], "version": m["Version"],
        "expression": m.get("License-Expression") or "",
        "license": (m.get("License") or "").strip(),
        "classifiers": [c.split(" :: ")[-1] for c in (m.get_all("Classifier") or []) if c.startswith("License ::")],
    }


def installed(folder: Path) -> list:
    """The distributions in a folder: `*.dist-info/METADATA` as `pip install --target` leaves them, and the METADATA
    inside any `*.whl` file (a wheel cache). Nothing is installed or imported."""
    dists = []
    for metadata in sorted(folder.glob("*.dist-info/METADATA")):
        dists.append(from_metadata(metadata.read_text(encoding="utf-8", errors="replace")))
    if not dists:  # a wheel folder, not an installed one
        for wheel in sorted(folder.glob("*.whl")):
            with zipfile.ZipFile(wheel) as z:
                name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
                dists.append(from_metadata(z.read(name).decode("utf-8", "replace")))
    if not dists:
        raise FileNotFoundError(f"{folder} holds no *.dist-info folder and no *.whl file (run `make build` first)")
    return dists


def in_venv(argv: list) -> list:
    workdir = tempfile.mkdtemp(prefix="license-check-")
    try:
        venv.create(workdir, with_pip=True)
        python = os.path.join(workdir, "Scripts", "python.exe") if os.name == "nt" else os.path.join(workdir, "bin", "python")
        print(f"license-check: installing {' '.join(argv)}", flush=True)
        subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *argv], check=True)
        return json.loads(subprocess.run([python, "-c", INSPECT], check=True, capture_output=True, text=True).stdout)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main(argv: list) -> int:
    if not argv:
        print(__doc__)
        return 2
    platform = None
    if argv[0] == "--installed":
        if len(argv) != 2:
            print(__doc__)
            return 2
        folder = Path(argv[1])
        platform = folder.name.removeprefix("site-")
        print(f"license-check: reading the metadata in {folder.as_posix()}", flush=True)
        dists = installed(folder)
    else:
        dists = in_venv(argv)

    failures, notes = [], []
    rows = []
    for dist in sorted(dists, key=lambda d: canonical(d["name"])):
        name = canonical(dist["name"])
        if name in SKIP:
            continue
        license_ = declared(dist)
        if name in FORBIDDEN:
            verdict = "FORBIDDEN"
            failures.append(f"{dist['name']} {dist['version']}: {FORBIDDEN[name]}")
        elif name in REVIEWED:
            verdict = "reviewed"
            notes.append(f"{dist['name']}: {REVIEWED[name]}")
        elif passes(license_):
            verdict = "ok"
        else:
            verdict = "NOT CLEARED"
            failures.append(f"{dist['name']} {dist['version']}: '{license_ or 'no license declared'}'")
        rows.append((dist["name"], dist["version"], license_ or "?", verdict))
    if platform:
        present = {canonical(d["name"]) for d in dists}
        for library, review in REVIEWED_NATIVE.items():
            carriers = [name for name in review["in"] if name in present]
            if carriers and platform in review["platforms"]:
                notes.append(f"{library} (inside {', '.join(carriers)}, {platform}): {review['reason']}")

    width = max(len(r[0]) + len(r[1]) for r in rows) + 2
    for name, version, license_, verdict in rows:
        print(f"  {name + ' ' + version:<{width}} {verdict:<12} {license_}")
    for note in notes:
        print(f"license-check: reviewed: {note}")
    if failures:
        print("\nlicense-check: FAILED. These would ship, or be installed by default, under a license that isn't cleared:",
              file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        print("Make the dependency optional, replace it, or (after review) add it to REVIEWED in "
              ".github/scripts/check-licenses.py with the reason.", file=sys.stderr)
        return 1
    print(f"license-check: OK ({len(rows)} distributions)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
