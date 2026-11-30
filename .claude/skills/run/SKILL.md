---
name: run
description: Run this project's app, Isaac Sim with the extension, to see a change working for real. Covers the Tier 3 test (`make isaac-test` / `ise\isaac-test.bat`: Isaac Sim headless with the extension, the record, the APIs and the coprocessor checked, Kit's log collected) and what to do instead when the user hasn't asked for an Isaac Sim run.
---

# Run the app (Isaac Sim with the extension)

The app is NVIDIA Isaac Sim with the extension `amt.dtp.ise` loaded from this checkout's `ise/exts`. It needs a GPU,
minutes to start, and ports 8011-8014; so an agent starts it **only when asked** (AGENTS.md, Rules: Tier 3 is a
developer's or an on-request run, never a routine check). Everything that can be checked without it (Tiers 1 and 2,
`make test`, the offline harnesses) comes first.

## The Tier 3 test: `make isaac-test` / `ise\isaac-test.bat`

One command runs Isaac Sim headless, checks it and exits with a status (ADR-0042; details:
`docs/agents/Reference/dev-environment.md`, "Tests" › Tier 3; user docs: Extension Development › Build and Release):

- **Windows:** `ise\isaac-test.bat` at the repository root (Isaac Sim's own Python runs it; no system Python). Pass an
  argument to keep it from pausing at the end (`isaac-test.bat --timeout 900`).
- **Linux:** `make isaac-test` (`ZIP=dist/<platform zip>` to test a built zip). Not from WSL against a Windows
  install: Isaac Sim is a Windows program there, so use `ise\isaac-test.bat`.
- **A built zip instead of the checkout:** `isaac-test.bat dist\amt_dtp_ise-<v>-windows-x86_64.zip` (unzipped into
  `ise/build/isaac-test/exts/`). From the checkout, what runs is what `dev` or `build` last left in `ise/exts`
  (after `dev` the coprocessor is the development venv; after `build` the bundle); the summary says which.

**Before launching, every time:** no Isaac Sim or Kit is running (`tasklist | grep -i "kit.exe\|isaac-sim"` on
Windows, `pgrep -f kit` on Linux) and ports 8011-8014 are free (`netstat -ano | grep -E ':801[1-4]\s'`); the script
refuses when a port is taken, but a running Isaac Sim with the extension disabled would not be caught. When testing
the **checkout**, confirm the lib in the extension is the development link, not a wheel copy left by a build:
`pip_prebundle/amt/dtp/iss` must be a junction or symlink (Windows: `dir /AL ise\exts\amt.dtp.ise\pip_prebundle\amt\dtp`
lists it; Linux: `ls -l`), and it must show the lib's current modules (`ls ise/exts/amt.dtp.ise/pip_prebundle/amt/dtp/iss`).
A build (`make`, `build.bat`) replaces the link with the wheel it installs, so a run after a build loads a stale lib
and the extension fails to start with `No module named 'amt.dtp.iss.<a module added since>'`; re-run `ise\dev.bat`
(`make -C ise dev`) first. The script also refuses to start when `ise/build/isaac-test/` is left from a previous run
(`FileExistsError`): remove that folder (build output, gitignored) and launch again. Run it
**once**, with a hard timeout (the script's own default is 900 s and it kills the process tree), and never two at a
time.

**Afterwards:** read the one-screen summary (PASS/FAIL/SKIP per check; the coprocessor's launch path and its
answer time against the budget; the environment warnings), then Kit's log at `ise/build/isaac-test/kit.log` for any
FAIL. Everything under `ise/build/isaac-test/` is gitignored; **redact paths and usernames** before quoting any of
it in a report or a doc (AGENTS.md, privacy rule). A green run is recorded nowhere in the repository (ADR-0047):
tell the user the platform and the result, so they can state it in the PR or the release notes.

## Running Isaac Sim interactively

For anything the headless test can't show (rendering, the UI, a testbed scene), the user runs Isaac Sim
themselves from the install (`isaac-sim.bat` / `isaac-sim.sh`) with the Extension Manager's search path at this
checkout's `ise/exts` (`Reference/dev-environment.md`, "Isaac Sim"). An agent describes what to look for and reads
the Kit log the user points it at; it does not drive the UI.

## Not Isaac Sim

- The lib's and the coprocessor's tests: `make test` (Linux), `iss\test.bat` (Windows); quick loop
  `PYTHONPATH=iss/src pytest iss/tests`.
- The coprocessor alone: `make -C iscp dev` / `iscp\dev.bat`, then its venv's `amt-dtp-iscp --port 8013`
  (Swagger at `/api/docs`).
- The docs site: `make -C docs dev` / `docs\dev.bat` (served locally).
- The offline harnesses (Isaac's interpreter, no Isaac Sim running): `Reference/dev-environment.md`, "Tests".
