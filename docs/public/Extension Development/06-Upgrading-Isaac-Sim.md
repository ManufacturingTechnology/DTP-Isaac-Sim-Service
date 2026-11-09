---
title: 'Upgrading Isaac Sim'
---

# Upgrading Isaac Sim

The service is developed and tested against **one** Isaac Sim version, stated in the environment record
(`ise/exts/amt.dtp.ise/config/isaac-sim.toml`, see
[Repository Structure](03-Repository-Structure.md#the-isaac-sim-environment-record)). Moving to a new Isaac Sim
version is a deliberate change with a checklist, below. Committing the new record is the decision; everything else
follows from it.

## Before you start

1. **Read NVIDIA's release notes** for every version between the current record and the target: new
   requirements (driver, CUDA, OS), deprecated or removed Kit and Isaac Sim APIs, changed asset paths, changed
   bundled packages (Python, OpenUSD, pydantic, …). The release notes are at
   `https://docs.isaacsim.omniverse.nvidia.com/<version>/overview/release_notes.html`.
2. **Check that the pieces exist for the target:** the NGC container image for that version (the container's base
   image); wheels for the coprocessor's compiled packages for Isaac Sim's new Python version, on every platform the
   extension ships for (`pip download --python-version <new> --only-binary=:all:` for each platform); a `usd-core`
   release on PyPI matching the new OpenUSD version (for the tests).
3. **Check the testbeds.** Asset references in the testbeds repository (`DTP-Isaac-Sim-Service-Alpha-Testbeds`) point
   at NVIDIA's asset server by version path; a new Isaac Sim version usually moves that path.

## Procedure

1. **Install the new Isaac Sim** and point the `ise/isaac-sim` symlink at it.
2. **Regenerate the record:** `make isaac-record` (Linux, or WSL on Windows) or `ise\isaac-record.bat` (Windows). Read
   the diff (`git diff ise/exts/amt.dtp.ise/config/isaac-sim.toml`): the version line, Python, OpenUSD, and every
   package under `[bundled]`. Each changed line is a pin to update somewhere else; the tests below tell you where.
3. **Update the pins the record drives:** `python3 .github/scripts/isaac-record.py --pins` lists them with a verdict
   each: the lib's `usd` extra (`usd-core==<usd>` in `iss/pyproject.toml`), the lib's dependency ranges for the
   packages under `[bundled]` (they must include the new versions), and the coprocessor's pins for those same
   packages (`DEPENDENCIES` in `iscp/setup.py`, pinned exactly). `--apply-pins` rewrites the exact (`==`) pins to the
   record's versions and reports each change; a lib range it only reports, since widening one is a judgment call:
   edit it by hand, then run `--pins` again until everything agrees. (On Windows, run the script with Isaac Sim's
   own interpreter, `ise\isaac-sim\kit\python\python.exe -I .github\scripts\isaac-record.py --pins`, as
   `isaac-record.bat` does.) Nothing else in the coprocessor changes unless Isaac Sim's Python version did (then the
   bundle is simply rebuilt by `make`).
4. **Refresh the development setup:** `make dev` or `dev.bat`. It regenerates the VS Code settings from the new
   Isaac Sim's import paths and reports the record as up to date.
5. **Run the tests without Isaac Sim:** `make test` (Tiers 1 and 2). The record-consistency tests fail on every pin
   you have not updated yet, and the test environments install with the record's constraints, so pip refuses a pin
   that disagrees with the new Isaac Sim before the tests even run.
6. **Audit the extension against the release notes:** search the extension for every API the notes deprecate or
   remove (Kit, `omni.*`, `isaacsim.*`, cuMotion, PhysX schema changes), and fix what they name. Then start Isaac
   Sim with the extension and read the startup log: the extension warns when the running version differs from the
   record, and Kit warns on deprecated APIs.
7. **Run Tier 3 from each platform zip someone can run:** `make isaac-test ZIP=dist/amt_dtp_ise-<version>-<os>-<arch>.zip`
   (Linux) or `isaac-test.bat dist\amt_dtp_ise-<version>-windows-x86_64.zip` (Windows), on a machine of that
   platform with a GPU and the `ise/isaac-sim` link pointing at the new Isaac Sim (`make` first, for the zips). It
   runs Isaac Sim headless with the extension and checks that the extension starts, that the running Isaac Sim,
   Python and OpenUSD equal the new record, that the four APIs answer and that the coprocessor runs from the
   platform's packages ([Build and Release](04-Build-and-Release.md#tests)). Say in the upgrade PR, and in the
   release notes, which platforms it ran on; a platform nobody can run ships as built
   ([Contributing](05-Contributing.md#before-a-pr)).
8. **Rebuild the container** with the new base image (`make -C container`) and smoke-test it.
9. **Check the user docs:** the Install page renders the versions from the record; read it once for anything the
   record doesn't cover (new driver requirements, new platform limits such as features NVIDIA doesn't support on a
   platform).
10. **Commit and release:** the record diff, the pin updates and the fixes go in one pull request titled for the
    Isaac Sim version; the change is at least a minor version bump, and the release notes name the new Isaac Sim
    version and anything users must do (driver, asset paths).

## What the record does not cover

The record pins versions; it doesn't know behavior. Physics, rendering, cuMotion and asset changes between Isaac Sim
versions are found by running the testbeds, which is why step 7 runs the real thing and step 6 reads the notes.
Supporting two Isaac Sim versions at once is not something this procedure provides: one record, one version.
