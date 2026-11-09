#!/usr/bin/env python3
"""Write the extension's shipped THIRD-PARTY-NOTICES.md: the tracked notices plus a generated section for the
coprocessor's bundled packages (build spec section 5.4 P2 and section 7.4, ADR-0037, ADR-0040).

Run by `make` in ise/ after the per-platform bundles are installed, and by the root `make check` with `--check`.

INPUTS
    ise/THIRD-PARTY-NOTICES.md      the tracked, hand-written notices: the extension's own third-party content
                                    (the prebundled packages, the docs site, what is referenced but not included)
    ise/notices-extra.toml          what the wheels' metadata doesn't say: the native libraries inside the wheels
                                    (OpenBLAS, the GCC runtime, FreeType, ..., the Microsoft runtime) and the
                                    attribution lines their licenses ask for
    coprocessor/site-<os>-<arch>/   each bundle, as `pip install --target` left it: one `*.dist-info/METADATA` per
                                    distribution (name, version, declared license, home page), one closure per
                                    platform

OUTPUT
    ise/exts/amt.dtp.ise/THIRD-PARTY-NOTICES.md (gitignored, inside every extension zip): the tracked file followed
    by one section, "Bundled coprocessor packages (platform zips only)", clearly marked as covering the platform
    zips and not the unbundled one. ONE file for all four zips (the platform zips are the unbundled zip plus one
    bundle folder, so the file is identical in each): a reader of the unbundled zip sees that section marked as not
    applying.

`--check` (the root `make check`): regenerates the text and fails unless the shipped file equals it (so the file is
exactly what this build would write), every distribution of every bundle is named, every [[native]] entry of the
extra file names a package that is in a bundle on each platform it claims, and every [[credit]] text is printed.

The declared-license logic is shared with check-licenses.py (imported from the file next to this one), so the
notices say the same thing the license check judged.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import tomllib
from email.parser import HeaderParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ISE = ROOT / "ise"
BASE = ISE / "THIRD-PARTY-NOTICES.md"
EXTRA = ISE / "notices-extra.toml"
EXT = ISE / "exts" / "amt.dtp.ise"
OUT = EXT / "THIRD-PARTY-NOTICES.md"
COPROCESSOR = EXT / "coprocessor"
SITE_PREFIX = "site-"
OURS = {"amt-dtp-iss", "amt-dtp-iscp"}

HEADING = "## Bundled coprocessor packages (platform zips only)"


def _licenses_module():
    spec = importlib.util.spec_from_file_location("check_licenses", Path(__file__).with_name("check-licenses.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_site(site: Path) -> list[dict]:
    """The distributions installed in one bundle folder, from their METADATA files."""
    dists = []
    for metadata in sorted(site.glob("*.dist-info/METADATA")):
        headers = HeaderParser().parsestr(metadata.read_text(encoding="utf-8", errors="replace"))
        urls = {}
        for value in headers.get_all("Project-URL") or []:
            label, _, url = value.partition(",")
            urls[label.strip().lower()] = url.strip()
        home = (headers.get("Home-page") or urls.get("homepage") or urls.get("home") or urls.get("source")
                or urls.get("repository") or urls.get("code") or next(iter(urls.values()), "") or "")
        dists.append({
            "name": headers["Name"], "version": headers["Version"],
            "expression": headers.get("License-Expression") or "",
            "license": (headers.get("License") or "").strip(),
            "classifiers": [c.split(" :: ")[-1] for c in (headers.get_all("Classifier") or []) if c.startswith("License ::")],
            "home": home,
        })
    if not dists:
        raise FileNotFoundError(f"{site} holds no *.dist-info: not an installed bundle (run `make` at the repository root)")
    return dists


def platform_of(site: Path) -> str:
    if not site.name.startswith(SITE_PREFIX):
        raise ValueError(f"{site}: a bundle folder is named {SITE_PREFIX}<os>-<arch>")
    return site.name[len(SITE_PREFIX):]


def render(sites: dict[str, list[dict]], extra: dict, declared) -> str:
    """The generated section, from the closures and the extra file."""
    platforms = list(sites)
    # name -> {version -> set(platforms)}, declared license, home
    packages: dict[str, dict] = {}
    for platform, dists in sites.items():
        for dist in dists:
            key = canonical(dist["name"])
            if key in OURS:
                continue
            entry = packages.setdefault(key, {"name": dist["name"], "versions": {}, "license": declared(dist), "home": dist["home"]})
            entry["versions"].setdefault(dist["version"], set()).add(platform)
    lines = [
        HEADING,
        "",
        "The **platform zips** (`amt_dtp_ise-<version>-<os>-<arch>.zip`) carry the coprocessor's Python packages, unpacked",
        "from their unmodified PyPI wheels into `coprocessor/site-<os>-<arch>/`, each with its own license files in its",
        "`*.dist-info/` folder. The **unbundled zip** (`amt_dtp_ise-<version>.zip`) carries none of them: its coprocessor",
        "installs the same packages from PyPI on first start, and this section does not apply to it. The coprocessor",
        "(`amt.dtp.iscp`) and the lib (`amt.dtp.iss`) in the bundle are AMT's own, Apache-2.0. This section is generated by",
        "the build (`.github/scripts/generate-notices.py`) from the wheels' metadata and `notices-extra.toml`; the",
        f"bundles it describes: {', '.join(f'`{p}`' for p in platforms)}.",
        "",
        "| Package | Version | License (as declared) | Bundles | Source |",
        "|---|---|---|---|---|",
    ]
    for key in sorted(packages):
        entry = packages[key]
        for version, where in sorted(entry["versions"].items()):
            bundles = "all" if set(where) == set(platforms) else ", ".join(f"`{p}`" for p in sorted(where, key=platforms.index))
            lines.append(f"| {entry['name']} | {version} | {entry['license'] or '?'} | {bundles} | {entry['home']} |")
    lines += [
        "",
        "### Native code inside the wheels",
        "",
        "Libraries compiled or copied into the wheels above, which their package metadata does not declare. Each wheel's",
        "own license file carries the texts noted in the last column; the attributions those licenses ask for follow.",
        "",
        "| Package | Library | License | Bundles | Files in the bundle | License text |",
        "|---|---|---|---|---|---|",
    ]
    for native in extra["native"]:
        where = native["platforms"]
        bundles = "all" if set(where) == set(platforms) else ", ".join(f"`{p}`" for p in where)
        lines.append(f"| {native['package']} | [{native['library']}]({native['source']}) | {native['license']} | {bundles} | `{native['files']}` | {native['text']} |")
    lines += ["", "### Attributions", ""]
    for credit in extra["credit"]:
        lines.append(f"- **{credit['name']}:** {credit['text']}")
    return "\n".join(lines) + "\n"


def generate(base: Path, extra_path: Path, sites: list[Path]) -> tuple[str, dict, dict[str, list[dict]]]:
    declared = _licenses_module().declared
    with extra_path.open("rb") as f:
        extra = tomllib.load(f)
    closures = {platform_of(site): read_site(site) for site in sites}
    text = base.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n") + "\n\n" + render(closures, extra, declared)
    return text, extra, closures


def check(text: str, extra: dict, closures: dict[str, list[dict]], out: Path) -> list[str]:
    problems = []
    if not out.is_file():
        return [f"{out} is missing: run `make` at the repository root"]
    shipped = out.read_text(encoding="utf-8").replace("\r\n", "\n")
    if shipped != text:
        problems.append(f"{out} differs from what this build would generate (stale notices: run `make` at the repository root)")
    for platform, dists in closures.items():
        for dist in dists:
            if canonical(dist["name"]) in OURS:
                continue
            if not re.search(rf"^\| {re.escape(dist['name'])} \| {re.escape(dist['version'])} \|", shipped, re.M):
                problems.append(f"{out} doesn't name {dist['name']} {dist['version']} (bundle {platform})")
    for native in extra["native"]:
        for platform in native["platforms"]:
            if platform not in closures:
                problems.append(f"notices-extra.toml: {native['library']} claims the bundle {platform}, which was not built")
            elif canonical(native["package"]) not in {canonical(d["name"]) for d in closures[platform]}:
                problems.append(f"notices-extra.toml: {native['package']} ({native['library']}) is not in the bundle {platform}")
        if f"| {native['package']} | [{native['library']}]" not in shipped:
            problems.append(f"{out} doesn't name the native library {native['library']} ({native['package']})")
    for credit in extra["credit"]:
        if credit["text"] not in shipped:
            problems.append(f"{out} doesn't carry the attribution for {credit['name']}")
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", type=Path, default=BASE, help="the tracked notices (default: ise/THIRD-PARTY-NOTICES.md)")
    parser.add_argument("--extra", type=Path, default=EXTRA, help="the native-code entries (default: ise/notices-extra.toml)")
    parser.add_argument("--out", type=Path, default=OUT, help="the shipped notices to write or check")
    parser.add_argument("--site", type=Path, action="append", help="a bundle folder (repeatable; default: every coprocessor/site-* folder)")
    parser.add_argument("--check", action="store_true", help="verify the shipped notices instead of writing them")
    args = parser.parse_args(argv)

    # Always in name order, whatever the argument order, so the build and the check write and expect the same text
    sites = sorted(args.site or [p for p in COPROCESSOR.glob(f"{SITE_PREFIX}*") if p.is_dir()], key=lambda p: p.name)
    if not sites:
        print(f"generate-notices: no {COPROCESSOR.relative_to(ROOT).as_posix()}/{SITE_PREFIX}* folder: run `make` at the repository root first", file=sys.stderr)
        return 1
    text, extra, closures = generate(args.base, args.extra, sites)
    if args.check:
        problems = check(text, extra, closures, args.out)
        for problem in problems:
            print(f"generate-notices: {problem}", file=sys.stderr)
        if problems:
            return 1
        print(f"generate-notices: OK ({args.out.relative_to(ROOT).as_posix()} names every bundled distribution and every entry of {args.extra.name})")
        return 0
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"generate-notices: wrote {args.out.relative_to(ROOT).as_posix()} ({', '.join(f'{p}: {len(d)} distributions' for p, d in closures.items())})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (FileNotFoundError, ValueError, KeyError) as ex:
        print(f"generate-notices: error: {ex}", file=sys.stderr)
        sys.exit(2)
