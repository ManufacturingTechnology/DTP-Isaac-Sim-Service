---
title: 'Build and Release'
---

# Build and Release

One build, on Linux, produces every artifact; the tests run in tiers so that most of them need nothing but Python;
a release is a version bump merged into a release branch.

!!! note "Status"
    Built: `make` (always rebuilding every artifact, in the order given below, writing no tracked file: the platform
    zips with the coprocessor's per-platform packages, the unbundled zip, the docs zip, both wheels), `make test`
    (Tiers 1 and 2), `make check` (the license check on everything we depend on, extras included, and on each
    platform's packages, the generated notices, the content check and a strict docs build; the code-quality tools
    exist as `make quality` but are not enforced yet, [Code Quality](08-Code-Quality.md)), `make clean`,
    `make distclean`, `make isaac-record` and
    `ise\isaac-record.bat`, `make dev` and `dev.bat` at the root (the development setup,
    [Repository Structure](03-Repository-Structure.md#setting-up-for-development)), CI's `build-linux` running
    `make build`, asserting the full artifact list and running `make check`, the container installing the Linux
    x86_64 platform zip with its base image from the record, the version flowing from `extension.toml` into the
    wheels' metadata, the coprocessor's version check at start, and `make isaac-test` / `ise\isaac-test.bat` (Tier 3,
    below). On Windows it passes every check, from the checkout and from the Windows platform zip (its versioned
    root folder included), with the coprocessor started from the platform's packages inside Isaac Sim and the
    running Isaac Sim equal to the record. The Linux and DGX Spark packages are built the same way but have not
    been run; the record carries no per-platform tested status (which platforms a release's Tier 3 covered is said
    in its notes). [Contributing](05-Contributing.md) describes today's branch and release process, which stays as
    it is. The table [What is checked, and where](#what-is-checked-and-where) is the one-page view of every kind
    of check, today and as planned.

## The build

The build runs on Linux (on Windows, in WSL). At the repository root:

| Command | What it does |
|---|---|
| `make` | Builds everything, in dependency order (lib → coprocessor → docs → extension), always from clean inputs, into `dist/`. |
| `make test` | Runs the lib's and the coprocessor's tests in throwaway virtual environments (Tiers 1 and 2 below). |
| `make check` | The license check on everything we depend on, extras included (the lib with every extra, the coprocessor, the prebundled packages, the docs tooling) and on each platform's coprocessor packages as unpacked; the check that the generated third-party notices name everything bundled; the content check; the artifact check (nothing in `dist/` carries the build host's paths); and a strict docs build. Plus the code-quality tools named in `QUALITY_ENFORCE` (none by default). |
| `make quality` | Runs every code-quality tool over the three code trees and reports their finding counts; never fails. `make quality-<tool>` runs one tool and fails on findings; `make lint` is `quality-ruff` and `quality-mypy`. See [Code Quality](08-Code-Quality.md). |
| `make clean` | Removes build outputs; keeps virtual environments and the wheel cache (`ise/build/wheels/`), so the next build needs no network for the coprocessor's packages. |
| `make distclean` | Also removes every virtual environment, both OSes', and the wheel cache. |
| `make dev` | Sets up every subproject for development (see [Repository Structure](03-Repository-Structure.md)). |
| `make isaac-record` | Regenerates the Isaac Sim environment record from the local install (Windows: `ise\isaac-record.bat`, which uses Isaac Sim's own Python; WSL can run `make isaac-record` against a Windows install too). |
| `make isaac-test` | Tier 3: runs Isaac Sim headless with the extension from `ise/exts` (or from a built zip: `make isaac-test ZIP=dist/amt_dtp_ise-<version>-<os>-<arch>.zip`) and checks it (below); needs a GPU machine with the `ise/isaac-sim` link and ports 8011-8014 free. Windows: `isaac-test.bat [dist\<zip>]`, with Isaac Sim's own Python. Kit's log goes to `ise/build/isaac-test/`. |

Each subproject has the same targets for itself (`make -C iss`, `make -C iscp test`, …), but only the root
makefile builds a subproject's dependencies: `make -C ise` expects the lib and coprocessor wheels and the docs site
to exist, and `make -C iscp test` expects the lib wheel.

Windows has `dev.bat`, `clean.bat` and `distclean.bat` for development; there is no Windows build. The Windows
*artifact* is built on Linux, like the Linux one: the build never compiles anything, it packages wheels, which pip
downloads and unpacks for any platform from any host.

### What `make` produces

| Artifact | Contents |
|---|---|
| `dist/amt_dtp_ise-<version>-linux-x86_64.zip` | The extension for Isaac Sim on Linux x86_64 (a **platform zip**): its code, the lib in `pip_prebundle/`, the coprocessor with its packages for that platform, the docs site, the environment record, the third-party notices. It unpacks to one folder, `amt.dtp.ise-<version>/`, so several versions can sit side by side in an extension search path (Isaac Sim enables one of them at a time). Unzip it into an extension search path. |
| `dist/amt_dtp_ise-<version>-windows-x86_64.zip` | The same for Windows. |
| `dist/amt_dtp_ise-<version>-linux-aarch64.zip` | The same for Isaac Sim on DGX Spark. Shipped from the first release, built exactly like the others, but nobody on the team has the hardware: a release's notes say whether its Tier 3 ran there ([Contributing](05-Contributing.md#before-a-pr)). |
| `dist/amt_dtp_ise-<version>.zip` | The **unbundled zip**: the same without the coprocessor's packages; the coprocessor installs its own environment on first start with the `install` and `run` scripts, as today (minutes, needs network). Works on any platform Isaac Sim runs on; the fallback if a platform zip gives trouble. |
| `dist/amt_dtp_ise_docs-<version>.zip` | The documentation site. |
| `dist/amt_dtp_iss-<version>-py3-none-any.whl` | The lib, for `pip install`. |
| `dist/amt_dtp_iscp-<version>-py3-none-any.whl` | The coprocessor, for a standalone install with `pip` (it pulls in the lib). |

The release workflow uploads **everything in `dist/`**, so this table is the allowlist, and CI asserts that `dist/`
holds exactly it. Platform names are `<os>-<arch>` as `uname` and the wheel tags spell them (`linux`, `windows`;
`x86_64`, `aarch64`); the platform list lives in one place, `.github/scripts/isaac-record.py` (`--platforms`), which
the makefiles and CI read, and the environment record's platform table has one row per entry.

### How the coprocessor is packaged

The coprocessor's packages (numpy, scipy, trimesh, manifold3d, scikit-image, FastAPI, …) are compiled for an OS, a
CPU architecture and a Python version, and they can't be installed into Isaac Sim's own environment. The build
downloads their wheels for each platform and for Isaac Sim's Python version (from the environment record, with its
constraints file, so the packages Isaac Sim also bundles come at Isaac Sim's versions) into a cache,
`ise/build/wheels/<os>-<arch>/`, and unpacks them with `pip install --target` into a per-platform folder inside the
extension, `coprocessor/site-<os>-<arch>/`, next to a small launcher, `launch.py`. Nothing is compiled, so one Linux
host builds every platform's folder. At runtime the extension starts the coprocessor with **Isaac Sim's own Python
interpreter** (`kit/python`, found from the running Kit's `sys.prefix`), in isolated mode (`-I -S`: no environment
variables, no site-packages), with that folder first on its path: no virtual environment, no install on first start,
no network access, no system Python. The extension logs which of the three sources it started the coprocessor from
(the development venv, the bundle, or the first-start install), logs the coprocessor's version, and warns if it
differs from its own (it can't, from a release zip; it can in development).

This is why a platform zip is about 80 MB (Linux x86_64 86 MB, Windows 81 MB, DGX Spark 80 MB, measured 2026-11-03)
where the unbundled one is 4 MB: it carries those packages (215 to 247 MB unpacked), with their license files. A platform zip is exactly the unbundled zip plus one `coprocessor/site-<os>-<arch>/`
folder: the extension folder is zipped once and each platform zip is a copy with its bundle added, so the `install`
and `run` scripts are in every zip too (the first-start install is a platform zip's fallback when its bundle folder is
deleted). The extension's `THIRD-PARTY-NOTICES.md` is generated by the build: the tracked notices (the prebundled
packages, the docs site, what is referenced but not included) followed by a section, marked "platform zips only",
that lists every package of every bundle with its declared license and source, and the native libraries inside the
wheels (OpenBLAS and the GCC runtime libraries in numpy and scipy, FreeType and the other image libraries in Pillow,
Clipper2, oneTBB and nanobind in manifold3d, the Microsoft Visual C++ runtime on Windows) with their licenses and the
attribution lines those licenses ask for, from the tracked `ise/notices-extra.toml`. One notices file serves all four
zips; `make check` fails when it is stale or incomplete.

The three bundles are the same 29 third-party distributions at the same versions (the Windows one needs no extra
package since click 8.2 dropped colorama); only the wheels differ. The unbundled zip is the older behavior kept as a
fallback while the platform zips are new; it will be dropped after the platform zips have been through several
releases without trouble. Its install and run scripts are per OS, not per architecture, so the same `install.sh`
serves Linux on x86_64 and on DGX Spark.

### The version

The `version` field in `ise/exts/amt.dtp.ise/config/extension.toml` is the single source. One script,
`.github/scripts/read-version.sh`, reads it for the makefiles and the workflows; the build writes it into the wheels'
metadata (through a build-time `VERSION` file that is not tracked) and the artifact names, and rewrites no tracked
file. At runtime the lib and the coprocessor read their version from their package metadata
(`amt.dtp.iss.__version__`, `amt.dtp.iscp.__version__`; `0.0.0+unknown` when not installed), the extension from its
`extension.toml`; the extension logs the coprocessor's version when it starts and warns if the two differ. Python
spells a prerelease differently from semver (`0.1.0-alpha.4` becomes `0.1.0a4` in a wheel's name and metadata); the
comparison allows for that. Versions follow [semver](https://semver.org/):
`MAJOR.MINOR.PATCH[-PRERELEASE]`; a `-` suffix (`0.2.0-rc.1`) makes a prerelease, a bare `X.Y.Z` a stable release.

### The Isaac Sim version

The build and the tests read the Isaac Sim environment record (`config/isaac-sim.toml`,
[Repository Structure](03-Repository-Structure.md#the-isaac-sim-environment-record)): the lib's `usd-core` pin and
the coprocessor's pins for packages Isaac Sim bundles must equal it, the lib's dependency ranges must include it,
the container's base image is taken from it, and this site renders it. The build renders a pip constraints file from
the record (`config/isaac-constraints.txt`, not tracked), and the test environments and the license check install
with it, so pip itself refuses a version that disagrees with Isaac Sim's. A test fails when a pin or a tracked page
disagrees with the record. Moving to a new Isaac Sim version is the checklist in
[Upgrading Isaac Sim](06-Upgrading-Isaac-Sim.md).

## What is checked, and where

Every kind of check the repository has, what runs it today, and what is planned for it. "Every PR" means a required
status check of CI (`ci.yml`, [below](#ci)) on pull requests into `main`, `dev/*` and `release/*`; the same
commands run locally.

| Check | What it proves | Command | Today | Planned |
|---|---|---|---|---|
| **Tier 1** tests | The lib and the coprocessor on plain Python: models, control APIs, segment engine, clients, codegen, packaging, the package boundaries, consistency with the environment record | `make test` (`iss/test.bat`, `make -C iscp test`) | every PR (job `test`) and locally | stays |
| **Tier 2** tests | The tests that read USD, on `usd-core` from PyPI pinned to the record's OpenUSD version | part of `make test` | every PR and locally | stays |
| **Tier 3** test | Isaac Sim itself, headless, with the extension: it loads, the lib and the coprocessor answer at the right versions, the running Isaac Sim equals the record ([Tests](#tests)) | `make isaac-test` / `ise\isaac-test.bat` | **by hand, best effort**, on a developer machine with a GPU: before a PR into `main`, from the checkout, on the platforms the contributor has, stated in the PR; before a release, from each platform zip someone can run, stated in the release notes ([Contributing](05-Contributing.md#before-a-pr)). Agents ask for it when their change touches the extension and never run it unasked | a CI job only if the organization gets GPU runners; cloud GPU runners were costed and set aside |
| Hanging-test guard | A test that hangs fails after 300 s instead of blocking the run | part of `make test` (`pytest-timeout`) | every PR and locally | stays |
| Artifact list | `dist/` holds exactly the release artifacts ([The build](#the-build)) | CI's `build-linux` job after `make build` | every PR | stays |
| Version check | The version parses as semver, is not already tagged, and matches the `release/X.Y` line | CI's `version-check` job | every PR | stays |
| License check | Everything we depend on (the lib with every extra, the coprocessor, the prebundled packages, the docs tooling) and everything we redistribute (each platform's coprocessor packages) is permissively licensed, with the reviewed exceptions listed in `check-licenses.py` | `make check` | every PR (job `build-linux`) and locally | stays |
| Notices check | The shipped `THIRD-PARTY-NOTICES.md` is what the build generates and names everything bundled | `make check` | every PR and locally | stays |
| Content check | No confidentiality marking, locally denylisted term or NVIDIA-owned content in any file git would commit | `make check`; also a pre-write hook for Claude Code and the opt-in pre-commit hook | every PR and locally | stays |
| Binary check | Every image, archive, font, PDF and USD crate file git would commit is intact: a PNG's chunk checksums, a ZIP's member checksums, the other formats' signatures and end markers. A file copied as text (its line endings converted) fails here instead of on the docs site. `.gitattributes` marks these formats `binary`, so git itself never converts them | `make check`; also the opt-in pre-commit hook | every PR and locally | stays |
| Artifact check | Nothing in `dist/` identifies the machine or the person that built it: no `direct_url.json` (pip's record of a wheel installed from a path, [PEP 610](https://peps.python.org/pep-0610/), which holds that path) and none of the build host's own locations (the checkout's path, a personal home folder) in any zip or wheel, the wheels inside the zips included. The build installs its own wheels by name so that file is never written | `make check` (`artifact-check`), after a build | every PR and locally | stays |
| Docs check | The public site builds strictly (no broken link or anchor) | `make check`; the developer site by hand with `make -C docs dev-check` | every PR and locally | stays |
| VS Code settings check | The generated editor settings are current (a warning, never a failure: CI has no Isaac Sim) | `make check` | locally | stays |
| Code-quality tools | Lint and format (ruff), types (mypy), dead code, security patterns, docstring coverage, complexity, known vulnerabilities, declared dependencies, import contracts, test coverage ([Code Quality](08-Code-Quality.md)) | `make quality` (report), `make quality-<tool>` (fails) | **report only, by hand**: none is enforced, `QUALITY_ENFORCE` is empty | each tool joins `QUALITY_ENFORCE` once its findings are fixed (ruff first, after the coding-style decisions); from then on `make check`, and so every PR, fails on it. The two thresholds (docstrings, coverage) are placeholders until decided |
| Rendering and the UI | What no headless run shows: the viewport, the model editor, the windows | a look in the real app | by hand | no automation planned |

## Tests

| Tier | What | Needs | Runs |
|---|---|---|---|
| 1 | The lib's and the coprocessor's tests: models, control APIs, segment engine, clients, codegen, packaging, consistency with the environment record | Python | every PR (CI) and `make test` |
| 2 | The tests that read USD, using `usd-core` from PyPI pinned to Isaac Sim's OpenUSD version | Python | every PR (CI) and `make test` |
| 3 | Isaac Sim itself, headless (`--no-window`), with the extension enabled: the extension starts; the lib imports from `pip_prebundle` at the extension's version; the running Isaac Sim, its Python and its OpenUSD equal the environment record; the platform is one the extension ships for; Isaac Sim's own API, the Management API, the coprocessor and the kinematics service answer on their ports (8011-8014), the two version routes with the extension's version (the coprocessor's is not compared when it runs from the development venv, whose editable install carries no version); the coprocessor, which the extension starts in the background, becomes ready within the budget of the way it was started (from a platform zip's packages, where nothing is installed and no network is used: 30 s on the first start after unzipping, 10 s on a second start, which the test measures by restarting it; 180 s from the development venv; 15 minutes for the first-start install), a co-processor whose process is killed is reported lost and comes back after a restart, and the Management API reports its state | a developer machine with a GPU, Isaac Sim and the `ise/isaac-sim` link | `make isaac-test` (Linux) or `ise\isaac-test.bat` (Windows), by the contributor, best effort: before a PR into `main` from the checkout on the platforms they have, before a release from each platform zip someone can run, the platforms named in the PR or the release notes; agents only when asked |

Tiers 1 and 2 are what keeps the lib pure Python and the extension thin: every line that can live outside Isaac Sim
is tested on every PR without it. Tier 3 is deliberate and slow (minutes, and a GPU), and it runs on a developer's
machine, not in CI: there are no GPU runners, and cloud ones were judged not worth their cost for now. So it is asked
of contributors as a best effort, never as a gate: run it on the platforms you have and say so in the PR, and for a
release, from the zips, in the release notes ([Contributing](05-Contributing.md#before-a-pr)). Not everyone has
every platform, and nothing waits for a platform nobody can run.

**Running Tier 3.** Close Isaac Sim first (the test owns ports 8011-8014 and refuses when one is taken), then
`ise\isaac-test.bat` (Windows) or `make isaac-test` (Linux) at the repository root tests the extension as it is in
`ise/exts`: after `dev.bat` / `make dev` that is the development setup (the coprocessor from its venv), after a
build it is what the zips carry. To test a release artifact itself, pass the zip: `isaac-test.bat
dist\amt_dtp_ise-<version>-windows-x86_64.zip` or `make isaac-test ZIP=dist/amt_dtp_ise-<version>-linux-x86_64.zip`;
it is unzipped into `ise/build/isaac-test/exts/` (as `amt.dtp.ise-<version>/`) and loaded from there. The run starts Isaac Sim's full app without
a window, with the user's own Kit settings and extension folders left out (so another copy of the extension on
the Extension Manager's search path can't be the one tested, and nothing is written to Isaac Sim's user
configuration), with a fresh default configuration for the extension (so the coprocessor autostarts and the
kinematics service is on 8014 whatever your own configuration says), and with Kit's log written to
`ise/build/isaac-test/kit.log`. It prints one line per check (`PASS`, `FAIL`, or `SKIP` when a check doesn't apply:
the lib's version isn't compared when the lib is the development link), the environment warnings the extension
logged, the coprocessor's start path and answer time, and the log's path; it exits non-zero on any failure, or
after a 15-minute timeout (`--timeout`). A first headless start can take minutes while the shader cache builds.
What it never proves: rendering and the UI, which stay a manual look in the real app.

**Saying what you ran.** A pass is recorded nowhere in the repository: the PR says which platforms the run
covered and the result, and a release's notes say which platform zips were run. The environment record only lists
the platforms the extension ships for, and the extension warns at start on any other
([Upgrading Isaac Sim](06-Upgrading-Isaac-Sim.md) has the same step for a new Isaac Sim version).

## CI

`.github/workflows/ci.yml` runs on every pull request into `main`, `dev/*` and `release/*`:

| Job | What it does |
|---|---|
| `version-check` | The version parses as semver; for PRs into protected branches, it is not one that is already tagged; for PRs into `release/X.Y`, its line is `X.Y`. |
| `test` | `make test` (Tiers 1 and 2). |
| `build-linux` | `make build`, then the assertion that `dist/` holds exactly the artifacts above (one platform zip per platform in the list, the unbundled zip, the docs zip, the two wheels, nothing else), then `make check` (the license checks, the generated notices, the content check, a strict docs build). |

All three are required status checks on the protected branches. The release workflow is not a check: it runs after
a merge into `release/*`.

## Branching and releases

| Branch | Lifetime | Purpose |
|---|---|---|
| `main` | long-lived, protected | Staging for the next minor release; features land here first. |
| `release/X.Y` | long-lived, protected | The published line `X.Y`; every push runs the release workflow, which ships `vX.Y.Z` unless that tag exists. |
| `dev/X.Y` | long-lived, protected | Staging for `X.Y.Z` patches; created by the workflow when the first stable `X.Y.0` ships. |
| `feature/*`, `bugfix/*`, `forwardport/*` | short-lived | Work branches, merged by PR into `main` or `dev/X.Y`. |

A release is a version bump landed on `main` (or `dev/X.Y`) and forwarded into `release/X.Y` with a merge commit.
The workflow validates the version, builds, tags `v<version>`, publishes a GitHub Release with everything in `dist/`
(a prerelease when the version has a `-` suffix), and creates `dev/X.Y` after the first stable release of a line.

The full procedures (cutting a new line, patch releases, forward-porting fixes, the branch rulesets and their
settings, what to verify) are on the [Contributing](05-Contributing.md) page.

## The container

`container/` builds a Docker image from NVIDIA's Isaac Sim image (the version from the environment record) with one
released extension zip installed (the Linux x86_64 platform zip); `make -C container` takes the release tag as an
argument and defaults to the version the checkout carries. It is the reference Linux deployment; see
[Deploy](../Getting%20Started/900-Deploy.md).
