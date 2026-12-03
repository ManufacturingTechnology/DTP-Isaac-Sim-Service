#!/usr/bin/env python3
"""The binary integrity check: every image, archive, font, PDF and USD crate file git would commit is still the
format its name says.

    python3 .github/scripts/check-binaries.py [--staged]

A binary file that passed through a tool treating it as text (a text-mode copy, a line-ending conversion, an
encoding round trip) is damaged silently: the file is still there, about the same size, and nothing fails until
something tries to show it. That is how the docs' banner and icon broke in the docs restructure (every CRLF became
LF; found 2026-12-03). This check reads each file by its extension and fails when its structure is broken:

  * PNG: the signature, then chunks whose CRCs match, IHDR first and IEND last
    (PNG specification, https://www.w3.org/TR/png-3/, sections 5.2 and 5.3). The signature holds a CRLF and an LF
    on purpose, so that a line-ending conversion is detected.
  * ZIP and the formats built on it (.zip, .whl, .usdz, .docx, .xlsx, .pptx): `zipfile.testzip()` reads every
    member and checks its CRC.
  * JPEG, GIF, WebP, ICO, PDF, WOFF, WOFF2, TrueType, OpenType, USD crate (.usdc, and .usd when it is not text):
    the format's magic bytes at the start, and where the format has one, its end marker (JPEG's EOI, GIF's
    trailer, PDF's %%EOF) or its stated length (WebP's RIFF size).

Other files are not read. The same file list as the content check: every tracked or to-be-tracked file (`make
binary-check`, part of `make check`, so CI too), or with `--staged` the staged versions (the opt-in pre-commit hook,
`.githooks/pre-commit`). Standard library only.
"""
import io
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    staged = "--staged" in sys.argv[1:]
    checkers = _checkers()
    if staged:
        names = _git(root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").decode().split("\0")
    else:
        names = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    checked = 0
    findings = []
    for rel in filter(None, names):
        checker = checkers.get(Path(rel).suffix.lower())
        if checker is None:
            continue
        if staged:
            data = _git(root, "show", f":{rel}")
        else:
            path = root / rel
            if not path.is_file():
                continue  # deleted in the working tree
            data = path.read_bytes()
        checked += 1
        problem = checker(data)
        if problem:
            findings.append((rel, problem))
    if findings:
        print("Binary check FAILED: files git would commit are damaged:", file=sys.stderr)
        for rel, problem in findings:
            print(f"  {rel}: {problem}", file=sys.stderr)
        print("Restore each file from its source (the original export, an earlier commit that `git show` reads "
              "intact, or a fresh render), and copy binary files with a tool that keeps their bytes: one that "
              "converts line endings or re-encodes text damages them.", file=sys.stderr)
        return 1
    print(f"Binary check passed ({checked} files).")
    return 0


def _checkers() -> dict:
    zip_family = {suffix: _check_zip for suffix in (".zip", ".whl", ".usdz", ".docx", ".xlsx", ".pptx")}
    return {
        ".png": _check_png,
        ".jpg": _check_jpeg,
        ".jpeg": _check_jpeg,
        ".gif": _check_gif,
        ".webp": _check_webp,
        ".ico": lambda data: _check_magic(data, (b"\0\0\1\0",), "ICO"),
        ".pdf": _check_pdf,
        ".woff": lambda data: _check_magic(data, (b"wOFF",), "WOFF"),
        ".woff2": lambda data: _check_magic(data, (b"wOF2",), "WOFF2"),
        ".ttf": lambda data: _check_magic(data, (b"\0\1\0\0", b"true"), "TrueType"),
        ".otf": lambda data: _check_magic(data, (b"OTTO", b"\0\1\0\0"), "OpenType"),
        ".usdc": lambda data: _check_magic(data, (b"PXR-USDC",), "USD crate"),
        ".usd": _check_usd,
        **zip_family,
    }


def _check_png(data: bytes):
    signature = b"\x89PNG\r\n\x1a\n"
    if data[:8] != signature:
        if data.startswith(b"\x89PNG\n\x1a\n"):
            return "PNG signature lost its CR: line endings were converted (CRLF to LF)"
        return f"not a PNG: starts with {data[:8]!r}"
    position, first, last = 8, None, None
    while position < len(data):
        if position + 12 > len(data):
            return f"truncated in a chunk header at byte {position}"
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        end = position + 12 + length
        if end > len(data):
            return f"chunk {kind!r} at byte {position} runs past the end of the file"
        (crc,) = struct.unpack(">I", data[end - 4:end])
        if zlib.crc32(data[position + 4:end - 4]) & 0xFFFFFFFF != crc:
            return f"chunk {kind!r} at byte {position} has a wrong CRC"
        first = first or kind
        last = kind
        position = end
        if kind == b"IEND":
            break
    if first != b"IHDR":
        return f"the first chunk is {first!r}, not IHDR"
    if last != b"IEND":
        return "no IEND chunk: the file is truncated"
    return None


def _check_zip(data: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            bad = archive.testzip()
    except Exception as ex:  # noqa: BLE001 (whatever a damaged archive raises, it is damaged)
        return f"not a readable ZIP archive: {type(ex).__name__}: {ex}"
    return f"member {bad!r} is damaged (CRC mismatch)" if bad else None


def _check_jpeg(data: bytes):
    if not data.startswith(b"\xff\xd8\xff"):
        return f"not a JPEG: starts with {data[:4]!r}"
    if b"\xff\xd9" not in data[-1024:]:
        return "no JPEG end marker (EOI) near the end: the file is truncated or damaged"
    return None


def _check_gif(data: bytes):
    if data[:6] not in (b"GIF87a", b"GIF89a"):
        return f"not a GIF: starts with {data[:6]!r}"
    if not data.rstrip(b"\0").endswith(b";"):
        return "no GIF trailer at the end: the file is truncated or damaged"
    return None


def _check_webp(data: bytes):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return f"not a WebP: starts with {data[:12]!r}"
    (size,) = struct.unpack("<I", data[4:8])
    if size + 8 != len(data):
        return f"its RIFF header says {size + 8} bytes, the file has {len(data)}"
    return None


def _check_pdf(data: bytes):
    if not data.startswith(b"%PDF-"):
        return f"not a PDF: starts with {data[:5]!r}"
    if b"%%EOF" not in data[-1024:]:
        return "no %%EOF near the end: the file is truncated or damaged"
    return None


def _check_usd(data: bytes):
    if data.startswith(b"#usda"):
        return None  # a text layer
    return _check_magic(data, (b"PXR-USDC",), "USD crate (or a #usda text layer)")


def _check_magic(data: bytes, magics: tuple, name: str):
    if any(data.startswith(magic) for magic in magics):
        return None
    return f"not a {name} file: starts with {data[:8]!r}"


def _git(root: Path, *args) -> bytes:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout


if __name__ == "__main__":
    sys.exit(main())
