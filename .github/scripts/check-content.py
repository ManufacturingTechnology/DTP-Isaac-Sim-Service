#!/usr/bin/env python3
"""Keep confidential material, NVIDIA-owned content, secrets and personal information out of the repository.

One policy, three callers:
  - the agent hook (`.claude/settings.json`, PreToolUse on Write/Edit/NotebookEdit): `--hook` reads the hook's
    JSON on stdin and blocks (exit 2) a write that would put a match into a tracked file;
  - `make content-check` (part of `make all`, so CI too): scans every tracked or to-be-tracked file;
  - the optional pre-commit hook (`.githooks/pre-commit`, enabled per clone with
    `git config core.hooksPath .githooks`): `--staged` scans the staged versions.

WHAT IT FLAGS
    Confidentiality stamps: generic document markings (the patterns in STAMPS below).
    Local denylist terms: `.claude/confidential-terms.txt` in this repo and `~/.claude/confidential-terms.txt`, both
        outside git. One term per line, `#` comments; a plain line matches case-insensitively as a literal, a line
        starting with `re:` is a regular expression. CI has neither file, so CI checks only the generic patterns.
    NVIDIA content: NVIDIA copyright notices and NVIDIA material files (`.mdl`) inside the repo. NVIDIA software and
        assets are referenced, never included (ADR-0025); a path or URL that points at them is fine and not flagged.
    Secrets (ADR-0052): private key blocks; the token formats of well-known services (AWS, GitHub, Slack, Google,
        Stripe, OpenAI and Anthropic keys, JWTs); a password in a URL; a literal value assigned to a secret-named key
        (`password`, `api_key`, `token`, ...). Placeholders (`<token>`, `${TOKEN}`, `changeme`, `example`, ...) pass.
        A matched secret is masked in the report, so a CI log doesn't repeat it.
    Transcripts (ADR-0052), in AGENTS.md, CLAUDE.md, CONTRIBUTING.md, docs/ and the skills: guidance attributed
        to a person ("the user said", "per the user", "live report") and first-person quotes, outside code; the
        patterns of MTConnectExplorer's tests/test_agent_docs.py. Reviewed exceptions: ALLOW_TRANSCRIPT.
    Machine paths (ADR-0052): any other absolute drive-letter, UNC or WSL `/mnt/<drive>/` path; reviewed allowances in
        ALLOWED_MACHINE_PATHS (exact strings) and MACHINE_PATH_EXEMPT (files). POSIX system paths are not flagged.
    Personal information (ADR-0052): absolute paths into a home folder (a drive's `Users`, `home`, macOS `Users`); email
        addresses, except reserved example domains, no-reply addresses and ORGANIZATION_ADDRESSES; and, outside CI,
        this machine's own identity: the OS username, the home folder's name, the hostname, and git's `user.name` and `user.email`
        (generic values such as `runner` are skipped).

WHAT IT DOESN'T CHECK
    Binary files (USD crate files, images, CAD): their strings can't be matched reliably; the agent rules in AGENTS.md
    cover them. Text written by shell commands rather than the Write/Edit tools: the hook doesn't see it, but
    `make` and the pre-commit hook do.

A finding that is reviewed and fine goes into ALLOW (path -> reason), like REVIEWED in check-licenses.py.

Usage: check-content.py [--hook | --staged]
"""
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Generic confidentiality markings. Case-sensitive where the marking is a stamp in capitals.
STAMPS = [
    ("confidentiality stamp", re.compile(r"\bCONFIDENTIAL\b")),
    ("confidentiality stamp", re.compile(r"(?i)\b(proprietary (and|&) confidential|confidential (and|&) proprietary)\b")),
    ("confidentiality stamp", re.compile(r"(?i)\binternal use only\b")),
    ("confidentiality stamp", re.compile(r"(?i)\bdo not (distribute|disclose|copy|reproduce)\b")),
    ("confidentiality stamp", re.compile(r"(?i)\b(under|subject to) (an? )?(NDA|non-disclosure agreement)\b")),
    ("confidentiality stamp", re.compile(r"(?i)\btrade secret\b")),
    ("export-control marking", re.compile(r"(?i)\bexport[- ]controlled\b|\bITAR\b")),
    ("paid standard's text", re.compile(r"(?i)\bcopyright protected document\b")),
]

NVIDIA = [
    ("NVIDIA copyright notice", re.compile(r"(?i)(copyright|SPDX-FileCopyrightText)[^\n]{0,80}\bnvidia\b")),
    ("NVIDIA copyright notice", re.compile(r"(?i)\bNVIDIA CORPORATION\b[^\n]{0,40}all rights reserved")),
]
NVIDIA_FILE_SUFFIXES = {".mdl": "NVIDIA material file (reference built-in MDLs by name, e.g. @OmniPBR.mdl@)"}

# Secrets. Each rule is (name, pattern) or (name, pattern, accept); accept(match) is False for a placeholder.
PLACEHOLDER = re.compile(r"(?i)^[<${%*]|example|placeholder|changeme|change[-_]me|your[-_]|xxx|dummy|fake|redacted|"
                         r"test|sample|^secret$|^password$|^token$|^none$|^null$")


def _literal_value(match):
    return not PLACEHOLDER.search(match.group("value"))


SECRETS = [
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[0-9A-Za-z]{20,}")),
    ("OpenAI or Anthropic key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("password in a URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@'\"<>]+:(?P<value>[^\s/@'\"<>]+)@"), _literal_value),
    ("secret assigned a literal", re.compile(
        r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|access[_-]?token|token|"
        r"client[_-]?secret)\b[\"']?\s*[:=]\s*[\"'](?P<value>[^\"'\s]{8,})[\"']"), _literal_value),
]
SECRET_NAMES = {rule[0] for rule in SECRETS}

# Personal information.
EXAMPLE_DOMAIN = re.compile(r"(?i)(^|\.)(example\.(com|org|net)|[a-z0-9-]+\.(example|test|invalid|localhost))$")
# Published organizational contact addresses: address -> where it is published.
ORGANIZATION_ADDRESSES = {"technology@amtonline.org": "the authors field of iss/ and iscp/ pyproject.toml"}
# "Domains" that are really file names (`asset@file.usda` in a test of the USD path parser).
FILE_SUFFIXES = {"usd", "usda", "usdc", "usdz", "py", "md", "json", "toml", "yaml", "yml", "txt", "png", "jpg"}


def _personal_address(match):
    address = match.group(0)
    local, _, domain = address.rpartition("@")
    if address.lower() in ORGANIZATION_ADDRESSES or EXAMPLE_DOMAIN.search(domain):
        return False
    if domain.rsplit(".", 1)[-1].lower() in FILE_SUFFIXES:
        return False
    return not re.search(r"(?i)no-?reply", address)


PERSONAL = [
    ("absolute path into a home folder", re.compile(
        r"\b[A-Za-z]:[\\/][Uu]sers[\\/](?![<%$])[^\\/\s]+|/(?:home|Users)/(?![<$])[^/\s]+/|/mnt/[a-z]/[Uu]sers/")),
    # Not after ':' or '/': that is a URL's credentials or user, which the secret rules cover (and mask).
    ("email address", re.compile(r"(?<![:/])\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), _personal_address),
]
# Any other absolute machine path: a drive letter, a UNC share, or WSL's /mnt/<drive>/ (home folders are reported by the
# rule above). Machine-specific even when it names no person; write a repo-relative path, an environment variable or
# a placeholder (`<install-dir>`). The same rule as CellSmith's content check; MTConnectExplorer's test flags them too.
# Reviewed allowances: the exact strings below (text at the match), and the files of MACHINE_PATH_EXEMPT.
ALLOWED_MACHINE_PATHS = {
    "C:\\Applications\\": "the recommended Isaac Sim install folder (user docs, Install; Manipulator Robots)",
    "C:\\Program Files\\": "the folder the Install page says to avoid",
    "C:/Testbeds/complex-environment/": "the Environments page's example of an absolute path that is not allowed",
    "C:/old/machine1.usd": "the Environments page's example of an absolute path left in a delete list",
}
MACHINE_PATH_EXEMPT = {
    "iss/tests/test_validation.py": "tests of the absolute-path checks need absolute paths",
    "iss/tests/test_environment.py": "tests of the absolute-path checks need absolute paths",
    "iss/tests/test_packaging_scripts.py": "tests the module name derived from an absolute script path",
}


def _not_allowed_machine_path(match):
    return not match.string.startswith(tuple(ALLOWED_MACHINE_PATHS), match.start())


PERSONAL.append(("absolute machine path (drive letter / UNC)", re.compile(
    r"(?i)(?<![A-Z0-9_])[A-Z]:[\\/]{1,2}(?!Users[\\/])(?=[A-Z0-9._~ -])"
    r"|(?<![\\\w])\\\\[A-Z0-9][A-Z0-9.-]*\\[A-Z0-9$]"
    r"|/mnt/[a-z]/(?!Users/)[A-Z0-9._-]"), _not_allowed_machine_path))

GENERIC_IDENTITIES = {"user", "users", "admin", "administrator", "root", "runner", "ubuntu", "vscode", "dev",
                      "developer", "default", "guest", "public", "github-actions", "github actions", "localhost"}


def load_identity():
    """This machine's own identity, matched as whole words. Skipped on CI, whose identity is the runner's."""
    if os.environ.get("CI"):
        return []
    values = {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), Path.home().name,
              socket.gethostname().split(".")[0]}
    for key in ("user.name", "user.email"):
        values.add(git("config", "--get", key).stdout.decode(errors="replace").strip())
    rules = []
    for value in sorted(v for v in values if len(v) >= 4 and v.lower() not in GENERIC_IDENTITIES):
        pattern = re.compile(r"(?<![\w.-])" + re.escape(value) + r"(?![\w-])", re.IGNORECASE)
        rules.append(("this machine's identity", pattern))
    return rules


# Instructions, not transcripts (AGENTS.md, ADR-0052): attributions of guidance to a person and first-person quotes,
# in the agent-facing docs. The same patterns as MTConnectExplorer's tests/test_agent_docs.py. Code spans and fenced
# blocks are skipped; a pattern may wrap across lines.
AGENT_DOCS = re.compile(r"^(AGENTS\.md|CLAUDE\.md|CONTRIBUTING\.md|docs/.*\.md|\.claude/skills/.*\.md)$")
_S = r"\s+"
TRANSCRIPT = [
    ("guidance attributed to a person", re.compile(
        rf"\b(?:the{_S})?(?:user|maintainer|owner|customer|client)(?:'s)?{_S}"
        r"(?:said|says|asked|asks|reported|reports|wants|wanted|requested|complained|felt|feels|"
        r"prefers|preferred|insisted|told)\b", re.IGNORECASE)),
    ("guidance attributed to a person", re.compile(rf"\b(?:user|customer){_S}feedback\b|\blive{_S}report\b",
                                                   re.IGNORECASE)),
    ("guidance attributed to a person", re.compile(rf"\b(?:per|as){_S}(?:the{_S})?user(?:{_S}(?:asked|requested))?\b",
                                                   re.IGNORECASE)),
    ("first-person quote", re.compile(rf"(?<![\w`'\"-])I(?:{_S}|'(?:m|ve|d){_S})"
                                      r"(?:want|wanted|don't|do\s+not|need|prefer|asked|said|think|feel|like|expect)\b")),
    ("first-person quote", re.compile(rf"\b[Mm]y{_S}(?:preference|feedback|machine|laptop|files?|account|workload)\b")),
]
# Reviewed transcript-rule exceptions: (path, matched text, whitespace collapsed) -> reason.
ALLOW_TRANSCRIPT = {
    ("docs/agents/Reference/decisions.md", "the user asked"):
        "ADR-0050's who-decided marker, \"Decision (the user asked for the implementation; the shape by Claude)\"; "
        "ADR-0052 keeps those markers",
}


def _outside_code(text):
    """The text with fenced blocks and code spans blanked, keeping every offset (so line numbers stay right)."""
    text = re.sub(r"^```.*?^```", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.MULTILINE | re.DOTALL)
    return re.sub(r"`[^`\n]*`", lambda m: " " * len(m.group(0)), text)


def scan_transcript(rel, text):
    if not AGENT_DOCS.match(rel):
        return []
    found = []
    for line, name, excerpt in scan_text(_outside_code(text), TRANSCRIPT):
        excerpt = " ".join(excerpt.split())
        if (rel, excerpt) not in ALLOW_TRANSCRIPT:
            found.append((line, name, excerpt))
    return found


def all_rules():
    return STAMPS + NVIDIA + SECRETS + PERSONAL + load_denylist() + load_identity()


# Reviewed exceptions: repo-relative path -> reason. Keep this list short and explain each entry.
ALLOW = {}

# Files that spell the patterns themselves.
EXEMPT = {".github/scripts/check-content.py"}

DENYLISTS = [ROOT / ".claude" / "confidential-terms.txt", Path.home() / ".claude" / "confidential-terms.txt"]


def load_denylist():
    rules = []
    for path in DENYLISTS:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pattern = line[3:].strip() if line.startswith("re:") else re.escape(line)
            if not pattern:
                continue  # an empty pattern would match every write
            try:
                rules.append(("denylisted term", re.compile(pattern, re.IGNORECASE)))
            except re.error as error:
                print(f"check-content: skipping invalid denylist pattern in {path}: {error}", file=sys.stderr)
    return rules


def scan_text(text, rules):
    """Yield (line number, rule name, excerpt) for every match."""
    for name, pattern, *accept in rules:
        for match in pattern.finditer(text):
            if accept and not accept[0](match):
                continue
            line = text.count("\n", 0, match.start()) + 1
            excerpt = match.group(0)
            if name in SECRET_NAMES:
                excerpt = excerpt[:4] + "..."  # never repeat a secret in a log
            yield line, name, excerpt


def scan_file(rel, text, rules):
    if rel in EXEMPT or rel in ALLOW:
        return []
    findings = [(0, NVIDIA_FILE_SUFFIXES[s], "") for s in NVIDIA_FILE_SUFFIXES if rel.lower().endswith(s)]
    if text is not None:
        findings += [f for f in scan_text(text, rules)
                     if not (f[1] == "absolute machine path (drive letter / UNC)" and rel in MACHINE_PATH_EXEMPT)]
        findings += scan_transcript(rel, text)
    return findings


def decode(data):
    """Text, or None for a binary file."""
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def git(*args, cwd=ROOT):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)


def report(findings):
    for rel, line, name, excerpt in findings:
        where = f"{rel}:{line}" if line else rel
        print(f"  {where}: {name}" + (f": {excerpt!r}" if excerpt else ""), file=sys.stderr)


GUIDANCE = ("Confidential material: keep it in docs/scratch/ (gitignored) or write only a generalized conclusion "
            "without names, formats or quotes (AGENTS.md, 'Vendor-confidential material stays out'). Secrets: use a "
            "placeholder (<token>), an environment variable or gitignored local config; a real secret that reached a "
            "tracked file must be rotated, so tell the user. Personal information: use a repo-relative path, "
            "user@example.com, or a role instead of a name (AGENTS.md, 'Secrets and personal identifiers').")


def check_repo(staged):
    rules = all_rules()
    if staged:
        names = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").stdout.decode().split("\0")
    else:
        names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout.decode().split("\0")
    findings = []
    for rel in filter(None, names):
        if staged:
            data = git("show", f":{rel}").stdout
        else:
            path = ROOT / rel
            if not path.is_file():
                continue  # deleted in the working tree
            data = path.read_bytes()
        findings += [(rel, *f) for f in scan_file(rel, decode(data), rules)]
    if findings:
        print("Content check FAILED: confidential, NVIDIA-owned, secret or personal material in files git would "
              "commit:", file=sys.stderr)
        report(findings)
        print(GUIDANCE + " A reviewed false positive goes into ALLOW in .github/scripts/check-content.py with a "
              "reason.", file=sys.stderr)
        return 1
    print("Content check passed.")
    return 0


def check_hook():
    """PreToolUse: block a Write/Edit/NotebookEdit that would put a match into a tracked file of this repo."""
    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    tool_input = event.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return 0
    path = Path(event.get("cwd") or os.getcwd(), target).resolve()
    # The repository the file belongs to: this one, or a sibling (the testbeds repository) written from this session.
    parent = next((p for p in path.parents if p.is_dir()), None)
    top = git("rev-parse", "--show-toplevel", cwd=parent).stdout.decode().strip() if parent else ""
    if not top:
        return 0  # not in a git repository: the scratchpad, Claude's memory
    repo = Path(top).resolve()
    rel = path.relative_to(repo).as_posix()
    if git("check-ignore", "-q", "--no-index", rel, cwd=repo).returncode == 0:
        return 0  # gitignored (docs/scratch/, local settings): private material may live there
    if repo != ROOT:
        rel = f"{repo.name}/{rel}"  # EXEMPT and ALLOW hold paths of this repository only
    texts = [tool_input.get(key) for key in ("content", "new_string", "new_source")]
    texts += [edit.get("new_string") for edit in tool_input.get("edits") or [] if isinstance(edit, dict)]
    text = "\n".join(t for t in texts if isinstance(t, str))
    findings = scan_file(rel, text, all_rules())
    if not findings:
        return 0
    print(f"Blocked by the content check: this write would put confidential, NVIDIA-owned, secret or personal "
          f"material into the tracked file {rel}:", file=sys.stderr)
    report([(rel, *f) for f in findings])
    print(GUIDANCE + " If you believe it's a false positive, stop and ask the user; a reviewed exception goes into "
          "ALLOW in .github/scripts/check-content.py.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    if "--hook" in sys.argv[1:]:
        sys.exit(check_hook())
    sys.exit(check_repo(staged="--staged" in sys.argv[1:]))
