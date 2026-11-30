---
title: 'Repository structure and build'
audience: both
---

# Repository structure and build

> **Abstract.** How the repository is organized, what each subproject produces, the dependency direction between
> them, the naming and namespace rules, where the version and the supported Isaac Sim version live and how they
> flow, how the coprocessor is packaged and launched, what the build and the tests guarantee, and how CI is tiered.
> Written ahead of the code (ADR-0019) from the review and interview of 2026-11-02/03 (four rounds); names are
> decided, the implementation is not started. Every claim from outside the repo is cited; **V** marks what was
> verified by a probe on 2026-11-03, **❓** what is still unverified.

**Status:** **implemented** (phases 2–8 built 2026-11-03; Tier 3 passed on windows-x86_64, 11 of 11 checks; Tier 3 on linux-x86_64 and linux-aarch64 pending, their bundles are built and license-checked but never executed). The decisions are ADR-0031 to ADR-0043 in `Reference/decisions.md`; `Reference/dev-environment.md` is the as-built description; the implementation record is the user's local `Scratch/build/plan-9-implementation.md`. Where a section below says "as built", that wins over the design text.

## 1. Terms

| Term | Meaning |
|---|---|
| **ISS**, Isaac Sim Service | The product: everything this repository ships. |
| **ISE**, the extension | The Isaac Sim (Kit) extension `amt.dtp.ise` in `ise/`. The only subproject that runs inside Isaac Sim. |
| **ISCP**, the coprocessor | The sidecar application in `iscp/`, launched by the extension, for capabilities whose packages can't run inside Isaac Sim. |
| **the lib** | The pure-Python library in `iss/`: the Python interface to the service (models, clients, control APIs, logging, devices). |
| **Isaac's interpreter** | The CPython that Isaac Sim ships (`kit/python/`), reached through the `ise/isaac-sim` symlink in a checkout and from the running process in Isaac. |
| **the record** | The repository's one statement of which Isaac Sim version (and what it bundles) the service is built and tested against (§6). |
| **a platform** | An `<os>-<arch>` pair Isaac Sim runs on: `linux-x86_64`, `windows-x86_64`, `linux-aarch64` (§7.3). |
| **bundled / unbundled** | A *bundled* extension zip carries the coprocessor's packages for one platform; the *unbundled* zip carries none and the coprocessor installs its own environment on first start (§7.3). |

The acronyms ISL, ISPL and ISDD in older files are retired; "the lib" and "the container" are the names.

## 2. Subprojects and the dependency direction

```
lib  ──▶  coprocessor  ──▶  extension  ──▶  container
 │                            ▲
 └────────────────────────────┘        docs ──▶ extension (the built site is embedded)
```

| Subproject | Produces | Depends on | Tested by |
|---|---|---|---|
| `iss/` | the wheel `amt_dtp_iss-<v>-py3-none-any.whl` | nothing in the repo; third-party packages declared in its `pyproject.toml` | `iss/tests/` (Tier 1 and 2, §11) |
| `iscp/` | the wheel `amt_dtp_iscp-<v>-py3-none-any.whl` | the lib (a declared dependency, `amt-dtp-iss==<v>`) | `iscp/tests/` (Tier 1) |
| `docs/` | the site zip `amt_dtp_ise_docs-<v>.zip`, built from `docs/public/` alone (`docs/agents/`, the knowledge base, and `docs/scratch/`, local working docs, are siblings rendered only by the developer build; `documentation-structure.md`, ADR-0045) | nothing (reads the record for rendering, §6) | `mkdocs build --strict` |
| `ise/` | the extension zips: one per platform, `amt_dtp_ise-<v>-<os>-<arch>.zip`, and the unbundled `amt_dtp_ise-<v>.zip` (§7.3) | the lib wheel (in `pip_prebundle`), the coprocessor wheel and its per-platform bundle, the docs site | Tier 3 (§11), by hand or on request |
| `container/` | a Docker image (never a release artifact) | one released extension zip | Tier 3 |

**Folder names (decided, round 6; done in phase 3, 2026-11-03):** the subproject folders are named by the package
acronyms, `iss/`, `iscp/`, `ise/` (§3, folder names); before phase 3 they were `lib/`, `coprocessor/`, `extension/`.

Rules:

- **R1. Dependencies point one way**, as drawn. A subproject never reads a sibling's source tree: it consumes the
  sibling's *artifact* (a wheel, a zip) at build time, or its *installed package* in development. The copied subtrees
  and the cross-subproject symlinks of the former layout went away in phase 3 (findings S1 and S2 of the review); the
  one remaining link is the lib's source package linked into `pip_prebundle` by `dev` (D1).
- **R2. Only the root makefile orchestrates.** It builds in dependency order (lib → coprocessor → docs → extension)
  and always rebuilds; a subproject makefile builds its own subproject from its own inputs and never calls a
  sibling's makefile (before phase 2, `extension/makefile` ran `make` in `../coprocessor` and `clean` reached into
  `../lib`).
- **R3. The lib has no dependency on the rest of the repository**, and no import of `omni`, `isaacsim`, `pxr`,
  `carb` or `warp` outside optional, clearly named extras (§5.1).

## 3. Packages and names

| Subproject | Distribution name (pip) | Import package | Kit extension id |
|---|---|---|---|
| the lib | `amt-dtp-iss` | `amt.dtp.iss` | – |
| the coprocessor | `amt-dtp-iscp` | `amt.dtp.iscp` | – |
| the extension | – (not a distribution) | `amt.dtp.ise` | `amt.dtp.ise` |

- **N1. `amt.dtp.*` is one namespace for the organization's DTP services**, not an Isaac convention: `amt` is the
  organization, `dtp` the platform, each service a package under it. Three dotted levels is ordinary Python; the
  debt in the current layout is the *fourth* level (`amt.dtp.ise.lib`, `amt.dtp.iscp.lib`), which R1 removes.
- **N2. `amt` and `amt/dtp` are PEP 420 namespace packages in every distribution.** No distribution may ship
  `amt/__init__.py` or `amt/dtp/__init__.py`. Python merges every `amt/dtp/` folder it finds on `sys.path` only when
  none of them is a regular package; one `__init__.py` anywhere turns that folder into a regular package and hides
  every other `amt.dtp.*` on the path ([PEP 420](https://peps.python.org/pep-0420/)). This is what lets several
  `amt-dtp-*` distributions share one venv, and what lets the extension folder provide `amt.dtp.ise` while
  `pip_prebundle` provides `amt.dtp.iss`. **State (V, phase 3, 2026-11-03):** no distribution ships either file:
  the lib's and the coprocessor's were removed, `namespaces = true` set, and each wheel's test checks it. Before
  phase 3 the lib and the coprocessor shipped both (the extension never did).
  - setuptools finds namespace packages with `[tool.setuptools.packages.find] namespaces = true`, the default for
    `pyproject.toml` configuration ([setuptools: package discovery](https://setuptools.pypa.io/en/latest/userguide/package_discovery.html#namespace-packages)).
  - **Test:** each wheel's test (`iss/tests/test_namespace.py`, `iscp/tests/test_namespace.py`) opens the built wheel
    and the installed RECORD and asserts that neither file is in them; the extension's Tier 3 run asserts `amt.dtp.iss`
    and `amt.dtp.ise` both import.
- **N3. The lib is named for what it is**: the Python interface to the *Isaac Sim* Service. It is not
  platform-neutral and doesn't pretend to be. If a platform-neutral core (domain model and interfaces that an Unreal
  or Unity adapter could share) ever exists, it is extracted *then* into its own package, probably its own
  repository, and `amt.dtp.iss` depends on it. What keeps that extraction cheap is §5 (the lib/extension rule and a
  domain layout), not the name; a rename then costs what a rename now costs (interview, 2026-11-02).
- **N4. Imports are absolute** (`from amt.dtp.iss.control import …`) in every consumer, including behavior scripts,
  which get the lib because `pip_prebundle` is on `sys.path`, not by reaching through the extension.
- Kit's dotted id convention applies to the extension id; Python's conventions apply to the packages. They coincide
  for `amt.dtp.ise`, which is why the question looked harder than it is.
- **N5. The extension's id and import package stay `amt.dtp.ise`; they do not become `amt.dtp.iss`** (round 5).
  The lib and the extension can't share one import name: two *regular* packages called `amt.dtp.iss` on `sys.path`
  don't merge (only namespace packages do, N2), so one would hide the other; making both namespace packages would
  make every module-name collision between them silent. Nesting the extension inside the lib's package
  (`amt.dtp.iss.ext`) doesn't work either: Kit loads the extension from its own folder, and the lib is a regular
  package that owns its folder. Nor is there a gain: what users see in the Extension Manager is the `title` of
  `extension.toml`, not the id. Today that title is "AMT DTP Isaac Sim Extension" (V); it changes to name the
  product, "AMT DTP Isaac Sim Service (ISS)", one line in phase 2, so the product name is what users see and the id
  stays the technical name, like the distribution names. So: the product is ISS; its Python interface is `amt.dtp.iss`; its Isaac Sim extension is
  `amt.dtp.ise`; its coprocessor is `amt.dtp.iscp`. The *Repository Structure* page says so in one paragraph.
- **Folder names (proposed round 5, decided round 6: rename all three).** `lib/` is the least informative of the three subproject
  folders: "lib" names a kind, collides with the meaning "libraries folder" (Isaac's `Lib`, `*.libs`), and says
  nothing about what the library is. The consistent convention is **folder = package acronym**, the vocabulary the
  names table already uses: `iss/`, `iscp/`, `ise/` (with `docs/` and `container/` unchanged), which is the usual
  monorepo shape of a folder named after its distribution. Renaming only `lib/` would leave an asymmetry
  (`iss/`, `coprocessor/`, `extension/`), so it is all three or none. Cost: the makefiles, both workflows, the
  AGENTS.md map, the docs, the symlink location (`ise/isaac-sim`), the VS Code workspace, and every developer's
  configured extension search path (`ise/exts`), once. Done, if at all, in phase 3 with the import rename, which
  touches the same files. The alternative, keeping the descriptive names, was considered and rejected (the user,
  2026-11-03). Alternatives also rejected: `amt-dtp-iss/` (the distribution name: unambiguous, long in every
  path); `python/`, `library/` (still a kind, not a name); `client/`, `sdk/` (wrong: the lib holds the control
  APIs too); `service/` (the service is the whole repository).

## 4. Version

- **V1. One version for the whole repository**, in `ise/exts/amt.dtp.ise/config/extension.toml`
  (`[package] version`), read by exactly one reader, `.github/scripts/read-version.sh`, for the makefiles and both
  workflows. Kit's Extension Manager reads the file statically, so it is the one place that can't be dynamic; a root
  version file would be a second copy (setuptools' dynamic version must sit inside the project directory anyway,
  [setuptools: dynamic metadata](https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html#dynamic-metadata)).
  The tag is `v<version>`, created by the release workflow (unchanged; `CONTRIBUTING.md` today, the Build and
  Release page after §13).
- **V2. No tracked file is rewritten by the build.** The build writes the version into each wheel's metadata through
  a build-time `VERSION` file that is gitignored (`[tool.setuptools.dynamic] version = { file = "VERSION" }`,
  already the mechanism); the `0.0.0` stamp-and-reset of `__init__.py` / `__version__.py` goes away. At runtime the
  lib and the coprocessor read their version with `importlib.metadata.version("amt-dtp-iss")` (works in
  `pip_prebundle` because `pip install --target` writes the `.dist-info`), and the extension reads its own
  `extension.toml` (Kit exposes the parsed config through the extension manager, else parse the file with
  `tomllib`).
- **V3. The extension logs the coprocessor's version at start and warns when it differs from its own.** The
  coprocessor already reports its version on `GET /application/version` (V, `iscp/src/amt/dtp/iscp/routers.py`);
  with V2 that value comes from the package metadata, so in every shipped configuration the two versions are equal
  *by construction*: the bundle (§7.2) is built from the same checkout as the extension, and the unbundled artifact
  installs `amt-dtp-iscp==<version>` (§7.3). A mismatch can only happen in development (a venv from another
  checkout), where refusing would get in the way, so the extension warns rather than refuses. Today nothing checks
  it (finding S5); the check is what V2 makes possible, not a separate mechanism (round 4, closes the former open
  question).

## 5. What goes where

### 5.1 The lib: pure Python, by domain

- **L1. The lib is pure Python** (one `py3-none-any` wheel, `requires-python >= 3.11`), as an invariant: that is what
  lets it live in `pip_prebundle` (which Kit loads as plain folders, no compiler, no platform tag) and install
  anywhere. Anything that needs compiled code goes to the coprocessor, which exists for that, or into an **optional
  extra** of the lib that the extension never installs (the extension installs the lib with `--no-deps`; extras are
  for client programs). trimesh itself is pure Python; its heavy operations come from manifold3d and scipy, which is
  why booleans run in the coprocessor. A real need for compiled code *inside Isaac* is a new decision at that time;
  the invariant makes its cost visible then.
- **L2. Organized by domain, not by consumer.** Once nothing is copied (R1), "what gets included" stops being a
  question: every consumer imports what it uses. Top-level modules: `models`, `control` (host, component, core,
  segment, robot, motion, codegen, transducer models), `client` (service, coprocessor), `packaging` (environment,
  validation, cleanup), `geometry`, `devices`, `logging`. The coprocessor's request and response models are a domain
  (`geometry`), not a consumer folder. **As built (phase 3):** the modules were moved onto those names as pure moves
  (`apiclient` -> `client.management`, `coprocessorclient` -> `client.coprocessor`, `environment` / `validation` /
  `asset` -> `packaging.*`, `package_cleanup` -> `packaging.cleanup`, `model_editing` -> `models._editing`), so the
  coprocessor's request and response models still live with its client in `client.coprocessor`, not in `geometry`;
  splitting them out is a later, non-pure change. **As built (2026-11-10, plan 10, ADR-0048):** two domains added
  from the extension, `iiot` (`mqtt`, `mtconnect`: the adapters behavior scripts use) and `coprocessor` (`_launcher`, private:
  the process side; the client stays in `client.coprocessor`); `packaging.scripts` (the behavior script model; the
  loader is the private `packaging._loader`) and `control.transducer.declarations` (the transducer interfaces and the declarative layer) hold
  the pure parts split out of Isaac-bound extension modules.
- **L3. Extras:** `usd` (`usd-core==<record.usd>`, §6, for client programs and the Tier 2 tests), `dev` (pytest,
  ruff, mypy, build). `usd-core` is never a hard dependency of the lib: it would pull a ~12 MB compiled wheel into
  every `pip install amt-dtp-iss`, and inside Isaac it would shadow Isaac's own `pxr`. Its license is permissive and
  passes the policy with a reviewed entry (§5.4); the extra is never shipped in an artifact because Isaac provides
  `pxr`.

### 5.2 The extension: only what needs Isaac Sim

- **E1.** A module belongs in the extension iff it imports `omni`, `isaacsim`, `pxr`, `carb`, `warp`, or must run
  on Kit's loop; otherwise it belongs in the lib (where CI can test it with plain Python). The extension is the
  Isaac adapter of the service; the lib is its interface.
- **E2. The audit is deferred to its own phase** (§18, phase 4): first-pass inventory (V, `grep -L` on the Isaac
  modules) found five extension modules with no direct Isaac import (`coprocessor/app.py`, `iiot/core.py`,
  `iiot/mtconnect.py`, `service/management.py`, `service/core.py`); the real audit reads each file for indirect use. It
  runs after the lib is a dependency (phase 3), because moves across a boundary that is itself being redefined
  double the diff; and the lib is audited the other way (things that migrated there against E1).
  **As built (phase 7, 2026-11-03):** every extension module (46) was audited (V, `ast` over imports at module level
  and inside functions, each candidate read, consumers found in this repository and in the testbeds' behavior
  scripts); the lib the other way. **Nothing moved.** Of the first pass's five, `coprocessor/app.py` now imports
  `carb.tokens` inside a function (phase 5) and `service/management.py` imports only Isaac modules; `service/core.py`
  (the services' start/stop interface, driven by `on_startup` / `on_shutdown`) stays as the extension's lifecycle
  frame. The two IIoT adapters, `iiot/mtconnect.py` and `iiot/core.py`, are pure Python and belong in the lib by
  E1, but stay until three things the user decides are settled: a lib domain for them (L2 names none), `paho-mqtt`
  as a lib dependency or extra (`iiot/core.py`), and the testbeds' behavior scripts, which import both from
  `amt.dtp.ise.iiot`. Seven modules import Isaac only inside functions and are extension-bound anyway (Kit's
  extension manager and version API, the record and `extension.toml` beside the extension, cuMotion). The lib has
  no violation: the two in-function `pxr` uses are the accepted optional ones, and the wheel test keeps it so.
  Verdicts and reasons: `Reference/dev-environment.md`, "Lib/extension boundary". **As built (2026-11-10, plan 10,
  phases A–C, ADR-0048):** the two IIoT adapters moved (`amt.dtp.iss.iiot`, `paho-mqtt` a lib dependency), the
  launcher's pure core moved (`amt.dtp.iss.coprocessor._launcher`, the Isaac side injected by the extension's
  `coprocessor/app.py`), the script loader and the declarative layer moved (`packaging.scripts`,
  `control.transducer.declarations`, the extension's `Transducer` / `Sensor` / `Actuator` / `AutomationComponent`
  on their bases), each with tests. The services stay (the user, 2026-11-10). The testbeds' imports follow in
  phase D. Details: `Reference/dev-environment.md`, "The refactor of 2026-11-10".

### 5.3 The coprocessor

- Holds what can't run in Isaac's process: today boolean operations (manifold3d, scipy, scikit-image via trimesh).
  Depends on the lib as a declared dependency (`amt-dtp-iss==<version>`, exact, since they are released together).
  Its wheel is pure Python; its *environment* is not, which is §7.
- **C5. The coprocessor's boundary is engine-neutral, and a rule keeps it so** (round 5). Its HTTP API is what any
  engine adapter would call (lib as client → engine adapter → coprocessor is already the shape: the adapter launches
  it, the lib's client talks to it). Its own code imports from the lib only the coprocessor client, `geometry` and
  `models` (V, `grep` over `iscp/src`: `client.coprocessor`, `geometry`, `models`). The rule:
  **the coprocessor imports from the lib only the `geometry` domain, the models it serves, the coprocessor client
  types and `logging`; never `control`, `packaging`, `devices`, and never `pxr`**, enforced by a test like the lib's
  Isaac-import test. The name ISCP is Isaac-specific and stays so until a second engine exists (the same rule as
  the lib's N3); on that day the shared models (`geometry`) are extracted into a neutral package that the lib and
  the coprocessor both depend on, and the coprocessor is renamed. A neutral package *now* is rejected for the reason
  N3 gives: a third distribution to version and release for a consumer that doesn't exist; C5 is what keeps the
  extraction a move of one domain. **Built (phase 3):** `iscp/tests/test_boundary.py`.

### 5.4 License policy for what is shipped

`.github/scripts/check-licenses.py` is the policy (ADR-0025): every distribution in a closure must carry an
SPDX identifier from `ALLOWED`, or a `REVIEWED` entry that records why it is acceptable. The policy is restated
with two scopes, and the script follows:

- **P1. Everything we depend on passes the check**, extras included: `make check` runs the script over the lib's
  closure with every extra (`amt-dtp-iss[usd,dev]`), the coprocessor's closure, and the docs tooling. A dependency
  that is not redistributed still needs a license we can *use*; a `REVIEWED` entry may say "not redistributed" as
  part of its reasoning, never as a reason to skip the check.
- **P2. Everything we redistribute also gets its notices**: the per-platform bundle closures (§7.4) are checked from
  the downloaded wheels' `METADATA` (the Windows closure differs: it adds `colorama`, BSD-3-Clause, V), and the
  build writes `THIRD-PARTY-NOTICES.md` from the same metadata plus the bundled-native-code entries of §7.4.

**`usd-core` (the question of round 3 and 4): legally clear, and acceptable under the policy with a reviewed entry.**

- *Legally.* The `usd_core-25.11` wheel declares `License: LicenseRef-TOST-1.0`, and its `LICENSE.txt` (V, read
  from the wheel) is the *Tomorrow Open Source Technology License 1.0*: the Apache License 2.0 text, sections 1–9,
  with one change that the file states up front: section 6 (Trademarks). Apache's §6 allows use of the licensor's
  names "as required for reasonable and customary use in describing the origin of the Work"
  ([Apache-2.0 §6](https://www.apache.org/licenses/LICENSE-2.0)); TOST's §6 allows it only "as required to comply
  with Section 4(c) of the License and to reproduce the content of the NOTICE file" (V, the wheel). That is a
  *narrower* trademark permission and nothing else: the copyright grant, the patent grant, the redistribution
  conditions (keep notices, include the license) are Apache-2.0's. It is permissive, commercial use and
  redistribution are allowed, and the obligations are attribution. It is not an OSI-approved license text, which is
  why it has no SPDX identifier and appears as a `LicenseRef-`.
- *Policy.* The script refuses it only because `LicenseRef-TOST-1.0` is not in `ALLOWED`, and it must not be added
  there: `ALLOWED` holds SPDX identifiers, which are stable, and a `LicenseRef-` is whatever its project says it is
  (a different project may reuse the same string for a different text). The script's existing mechanism for exactly
  this case is a `REVIEWED` entry, keyed by distribution: `usd-core`, reviewed 2026-11-03 against the wheel's
  `LICENSE.txt`, "Apache-2.0 with a narrower §6 (trademarks); test and `usd`-extra dependency; not redistributed in
  any artifact; if it ever is, the attribution obligations are Apache-2.0's and its `LICENSE.txt` travels with the
  wheel". The entry is version-independent (the license has been TOST since OpenUSD 24.08 ❓ per the project's
  own relicensing note; re-read the wheel when the record's `usd` changes).
- *Where it lives.* The lib's `usd` extra (L3), pinned to the record (`usd-core==<record.usd>`), and the Tier 2
  test dependency. Never a hard dependency, never in `pip_prebundle`, never in an artifact.
- *Tooling changes.* (1) the `REVIEWED` entry above; (2) `make check` runs the license check with extras (P1);
  (3) the lib's Tier 1 test asserts the pin equals `record.usd` (I3); (4) Tier 2 installs the extra (§11). No
  change to `ALLOWED`. **Built (phase 4, 2026-11-03):** all four; `make check` runs the script over
  `amt-dtp-iss[server,usd,dev]`, `amt-dtp-iscp[dev]` (never `step`) and the prebundle requirements with the
  record's constraints file (`-c`), so the checked versions are Isaac's, and over the docs requirements in a second
  run (a separate environment with its own frozen pins, which the constraints would refuse). P2 (the notices) is
  phase 5.

## 6. The Isaac Sim environment record

**Problem (V):** the supported Isaac Sim version is stated in about fifteen tracked places and three of them
disagree (6.0.1, 6.0.0, 5.1.0), while the install behind the symlink is 6.2 (Isaac Sim 6.2 is a public release:
[release notes](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/overview/release_notes.html)). Several of our pins
exist only to match what Isaac bundles (`pydantic`, `click`, `requests` in the coprocessor's `pyproject.toml`, the
`usd-core` pin of §5.1), and nothing checks them.

**Design:**

- **I1. One machine-readable record**, `ise/exts/amt.dtp.ise/config/isaac-sim.toml`, shipped with the
  extension (so the extension can read it at runtime), next to `extension.toml` (so the build reads it the way it
  reads the version, through one reader, `.github/scripts/isaac-record.py`):

  ```toml
  [isaac_sim]
  version = "6.2.0"        # the release line the service is developed and tested against
  python = "3.12"          # Isaac's bundled interpreter
  usd = "25.11"            # Isaac's bundled OpenUSD, as usd-core numbers it

  [bundled]                # versions of packages Isaac ships that our pins must equal
  pydantic = "2.11.7"
  click = "8.1.7"
  requests = "2.32.5"

  [platforms]              # the platforms the extension ships for, and whether Tier 3 has passed there
  linux-x86_64 = "tested"
  windows-x86_64 = "tested"
  linux-aarch64 = "untested"   # flipped by the commit that records a Tier 3 pass on a DGX Spark
  ```

  **As built since 2026-11-09 (ADR-0047):** no `[platforms]` table and no tested status; the record has a top-level
  `platforms = ["linux-x86_64", "windows-x86_64", "linux-aarch64"]` list written from the generator's `PLATFORMS`,
  and nothing in it is hand-edited. Which platforms a Tier 3 run covered is stated in the PR or the release notes.

  (values illustrative; `make isaac-record` fills them. Whether `extension.toml` itself could carry extra
  `[package]` keys is ❓ and irrelevant once the record is its own file.)
- **I2. The record is generated from the install, never typed:** `make isaac-record` reads `isaac-sim/VERSION`,
  runs Isaac's interpreter for its version and for `pxr`'s, and reads the bundled package versions from Isaac's
  extension cache with `importlib.metadata`, and **writes** the file. `make dev` / `dev.bat` only **compare** the
  installed Isaac with the committed record and print the diff; they never overwrite it, so a developer with a
  different Isaac doesn't commit a record change by accident. Committing the diff *is* the decision to support a
  new Isaac version. The build suffix of the installed Isaac (`-rc.14+release…`, V) is dropped; the record carries
  the release line (`6.2.0`).
  - **Scope of `[bundled]` (decided, round 4):** exactly the lib's runtime dependencies that the extension does
    *not* ship in `pip_prebundle` (today `pydantic`, `requests`, `click` ❓ the exact set comes from the lib's
    `pyproject.toml` minus `requirements.txt`). That is a derivable definition, so a test can assert it: every lib
    dependency is either in `pip_prebundle` or in the record. Packages Isaac ships that we don't import are not
    listed; the coprocessor's own pins don't need to match Isaac at all (it runs on its own bundle, §7) and are
    listed only where they are shared with the lib.
  - **The record also renders as a pip constraints file**, `isaac-constraints.txt` (generated next to the TOML,
    gitignored), so the test venvs and the bundle build pass `-c` and pip itself refuses a pin that disagrees with
    Isaac, in addition to the tests of I3. Constraints files are pip's documented way to hold versions to what an
    environment has without adding dependencies
    ([pip user guide: constraints files](https://pip.pypa.io/en/stable/user_guide/#constraints-files)).
- **I3. Everything else derives from the record or is checked against it** in Tier 1 (no Isaac needed):
  - the lib's `usd-core` pin equals `isaac_sim.usd` (test in `iss/tests`);
  - the coprocessor's pins for `[bundled]` packages equal the record (test in `iscp/tests`);
  - the container's base image tag is `isaac_sim.version` (the makefile reads the record);
  - the user docs render the version from the record (a small docs hook substitutes `{{ isaac_sim.version }}`
    from the file; no new plugin), so the install page, the readme pointers and the notices stop carrying their own
    numbers; what can't be rendered (`ise/readme.md`, `THIRD-PARTY-NOTICES.md`) is checked by a test that
    greps them for a version string and compares.
  - The extension logs a warning at start when the running Isaac's version line differs from the record.
- **I4. Tier 3 closes the loop:** the on-purpose Isaac run asserts that the running Isaac, its Python and
  `Usd.GetVersion()` equal the record.
- **I5. The upgrade procedure is a user docs page** (approved, round 4/5): *Extension Development › Upgrading Isaac
  Sim* is the checklist (read NVIDIA's notes, check the container image / wheels / `usd-core` exist for the
  target, check the testbeds' asset paths; install, repoint the symlink, `make isaac-record`, update the pins the
  diff names, `make dev`, `make test`, audit the extension against the deprecations, Tier 3 per platform and
  record the pass in `[platforms]`, rebuild the container, read the Install page, one PR with a minor bump). The
  `[platforms]` table is written by hand *only* for the tested status (the generator keeps the existing statuses
  and adds new platforms as `untested`): it records a human act, a Tier 3 run, which no generator can know.
  **Superseded 2026-11-09 (ADR-0047):** the status was dropped (not everyone can run every platform, and a status
  nobody flips misleads the other way); the run is stated in the PR or the release notes instead.

**As built (phase 4, 2026-11-03; as-built detail in `Reference/dev-environment.md`, "The Isaac Sim environment
record"):** I1, I2, I3 and I5 are built as designed; I4 is built in phase 8 (`make isaac-test`'s `record-isaac`,
`record-python`, `record-usd` checks; first run 2026-11-03 on Windows: all three equal the record). The first committed
record says `6.2.0` / `3.12` / `25.11`, `[bundled]` = click 8.3.3, numpy 2.3.1, pydantic 2.11.10, requests 2.33.0
(the exact set the scope rule derives: the lib's four dependencies, none in `requirements.txt`), every platform
`untested`. Deviations and details: (1) `[bundled]` versions are read from the `pip_prebundle` folders in a fixed
order that approximates Kit's load order (Kit appends module paths as extensions start, V), because several Isaac
extensions bundle the same package at different versions (requests: four); the generator prints every version it
finds and names the chosen extension in a comment; Tier 3 (I4) is what confirms the choice in the running app.
(2) The generator runs Isaac's interpreter with code that finds the install from `sys.executable`, so no path
crosses the process boundary, and that is why `make isaac-record` works from WSL against the Windows install
(the ❓ of §7.2 and §16, closed V). (3) Windows has `ise\isaac-record.bat` at the root, running the script with
Isaac's own interpreter; the Linux `dev` and `dev.bat` of `ise/` run `--check`. (4) The lib's pins became ranges
that include the record (`click>=8.1,<9`, …), and the coprocessor's three shared pins were changed to the record's
versions. (5) The constraints file is rendered by a make rule in the root, `iss/` and `ise/` makefiles, used by the
lib's test venv and the license check (`-c`), and excluded from the zip. (6) The container reads the record through
`isaac-record.py --get` into a gitignored `.env` for `docker compose` (tag and major.minor line; the tracked
`user.config.json` carries a `@ISAAC_SIM_LINE@` placeholder). (7) The extension reads the running version with
`isaacsim.core.version.get_version()` (added to `extension.toml`'s dependencies), falling back to Kit's
`get_app_version()`; the warning is seen offline, not yet in Kit's log. (8) 2026-11-09: the pin update of I5 (step 3 of the procedure) has a helper: `isaac-record.py --pins` prints the pins the committed record implies with a verdict each (the lib's `usd-core==` pin, the lib's ranges by containment, the coprocessor's `==` pins of the `[bundled]` packages; exit 1 on a disagreement, the dry run) and `--apply-pins` rewrites the disagreeing `==` literals in place (never a lib range, which it reports for a hand edit; idempotent; `--root DIR` for a copy). Stdlib only, regexes on the literal strings; as built: `Reference/dev-environment.md`, "The Isaac Sim environment record".

**Is this a good path, and is it ordinary practice? (round 4)** Yes, on both counts, with three caveats. It is the
*lockfile* pattern: one generated statement of the environment, hand edits forbidden, drift caught by a check. pip's
constraints files, `uv.lock` / `poetry.lock`, `.python-version`, and Isaac's own `VERSION` file in the install (V,
the build it was made from, down to the commit) are all the same idea; what is unusual here is only that the
environment is a vendor's application rather than a package index, which is why the generator reads the install
instead of resolving. Generated files that a test compares against a committed copy are also how projects keep
generated code and API snapshots honest. The caveats: (1) the record states what the service was *tested against*,
one Isaac line, not a compatibility range; supporting two lines at once would need two records and a matrix, which
is a decision for that day; (2) the record is only as true as the install it was generated from, which is why `dev`
compares and never writes (I2); (3) `[bundled]` must stay small and derivable (the scope rule above), or it becomes
a second `requirements.txt` that drifts. The alternatives are worse: reading Isaac at test time needs Isaac in CI
(§11, rejected), and prose pins in several places is the status quo that produced three disagreeing versions.

## 7. The coprocessor: packaging and launch

### 7.1 Why not a venv

A venv is not relocatable by design: `pyvenv.cfg` records the absolute path of the interpreter that created it and
the launcher resolves it on every start ([venv docs](https://docs.python.org/3/library/venv.html)); the
`venv-windows` in this checkout points at this machine's Store Python (V). That is why ADR-0030 moved creation to
first start, at the cost of a ~2-minute install that blocks Isaac's start-up and needs network access.

### 7.2 The bundle on Isaac's interpreter (decided design)

The coprocessor needs an isolated interpreter with its packages, not a venv, and Isaac ships an interpreter on every
machine the extension runs on. So:

- **C1. The build assembles a per-platform package folder** from wheels, **on the one Linux x86_64 build host, for
  every platform**: `pip download -r <coprocessor deps> --platform <tags> --python-version <record.python>
  --only-binary=:all:` then `pip install --no-index --find-links … --platform <tags> --python-version … 
  --only-binary=:all: --target exts/amt.dtp.ise/coprocessor/site-<os>-<arch>/` with the coprocessor and lib wheels.
  Nothing is compiled: a wheel is an archive, and installing one into `--target` unpacks it, so the host's own OS
  and CPU never matter. pip documents `--platform` as "only use wheels compatible with <platform>", given
  "multiple times to specify multiple platforms supported by the target interpreter"
  ([pip install options](https://pip.pypa.io/en/stable/cli/pip_install/)); the `<tags>` are therefore a list per
  platform, because a wheel tagged `manylinux_2_17` does not match a bare `--platform manylinux_2_28` (V: a first
  attempt with the single tag failed on `pydantic_core`'s `manylinux_2_17` wheel; the list of
  `manylinux_2_28`, `manylinux_2_17`, `manylinux2014` resolved everything).
  **V (2026-11-03), the cross-platform case in both directions:** from Windows, Isaac's own pip (26.2.1, present in
  `kit/python`) downloaded the complete cp312 closure for `win_amd64` (30 wheels, 74 MB), `manylinux_2_28_x86_64`
  (30 wheels, 78 MB) and `manylinux_2_28_aarch64` (30 wheels, 74 MB), and **installed the Linux x86_64 closure into
  a target folder on Windows** (67 entries, 313 MB, `numpy.libs`/`scipy.libs` with their `.so` files in place).
  Building the Windows folder on Linux is the same operation with the tags swapped. **So: no Windows runner, no
  Arm runner** (B1).
- **C2. The extension launches the coprocessor with Isaac's interpreter**, fully isolated:
  `<kit/python> -I -S <site>/launch.py --port <n>`; the launcher inserts its own folder at `sys.path[0]` and runs
  `amt.dtp.iscp`. `-I` ignores environment variables and the user site, `-S` skips site-packages, so nothing from
  Kit's environment or Isaac's `site-packages` (which holds only pip, V) leaks in. **V:** on Isaac's interpreter
  (Python 3.12.14) the Windows folder imports numpy, scipy, trimesh, manifold3d, scikit-image, fastapi, uvicorn,
  pydantic; a manifold boolean difference returns the right volume; the coprocessor's `--help` runs under `-I -S`
  with `PYTHONPATH` deliberately set to garbage.
- **C3. Development mode is unchanged in kind:** `iscp/` keeps `venv-<os>` (ADR-0029) created by `make dev`
  / `dev.bat` with `pip install -e ../iss -e .` (built, phase 3), and the extension in dev mode launches that venv's Python, as
  today. The record's Python version is advisory there.
- **C4. The first-start install stays as the fallback (round 4, amends ADR-0030 instead of superseding it).** The
  launcher in `app.py` picks, in this order: the dev venv when the dev setting is on (C3); the bundle
  `coprocessor/site-<os>-<arch>/` for the running platform when the folder exists (C2); otherwise today's path, a
  venv created on first start from the coprocessor wheel with its dependencies from PyPI (ADR-0030, `install.sh` /
  `install.bat`, the `_install_if_needed` logic, unchanged). The third path is what the *unbundled* artifact (§7.3)
  uses; it is removed, with ADR-0030, when the bundles have been through enough releases (§7.3). The experimental
  `package-prebuilt-venv` tooling goes now; the setting that disables the launch stays.
- **Is this research or known to work?** Known: `pip download --platform` and `pip install --target` are
  documented, and the whole chain ran end to end on the OS that caused the problem (C1, C2), plus the cross-platform
  install in the other direction (C1). What remains is implementation plus one runtime check per Linux platform
  (the manylinux folder running on Isaac's interpreter there, Tier 3): the wheels resolve and install (V) but
  weren't executed on Linux. **Approved 2026-11-03** (round 5), on the assumption that the Linux build also runs
  under WSL on a Windows machine: it does for `make` itself, which needs only the committed record and the
  network; `make isaac-record` from WSL has to read the Windows install through the `isaac-sim` symlink, which is
  ❓ (a Windows directory symlink on a mounted drive) and is verified in phase 4, with `dev.bat` writing the record
  natively as the fallback. No other blocker is known; the one failure met during the probes (Windows' path-length
  limit on a long wheel name) can't happen on the Linux build host.
- **Why not a PyInstaller executable instead of, or next to, the wheel? (round 5)** The pip-library use is already in
  the plan: the coprocessor wheel is a release artifact (B3), `pip install amt-dtp-iscp` works anywhere, and the
  bundle is that same wheel installed with its dependencies. A PyInstaller build would add an interpreter to the
  bundle, remove the dependency on Isaac's interpreter and simplify the launch to running one executable; it is
  rejected for now because: PyInstaller bundles only on the OS it runs on ("you must install PyInstaller on each
  platform and bundle your app separately on each", [PyInstaller: usage](https://pyinstaller.org/en/stable/usage.html)),
  which ends the one-Linux-build (B1) and needs a Windows and an Arm runner (GitHub hosts both, `windows-latest`
  and `ubuntu-24.04-arm`, the latter in private repositories since January 2026 ❓
  [GitHub changelog](https://github.blog/changelog/2025-01-16-linux-arm64-hosted-runners-now-available-for-free-in-public-repositories-public-preview/));
  numpy, scipy and scikit-image need PyInstaller's hooks and break on upgrades more often than wheels do; Windows
  antivirus heuristics flag PyInstaller executables ❓ (widely reported, no primary source); and it is a second
  packaging path next to the wheel, with its own notices and its own Tier 3. PyInstaller's license is not the
  obstacle: GPL-2.0 with an exception under which the bundles "can be shipped with whatever license you want"
  ([PyInstaller: license](https://pyinstaller.org/en/stable/license.html)). Revisit if Isaac's interpreter proves
  unusable on a platform, or if the coprocessor is ever shipped without Isaac.

**As built (phase 5, 2026-11-03; as-built detail in `Reference/dev-environment.md`, "The coprocessor bundles and the
zips" and "The coprocessor in the extension"):** C1, C2 and C4 as designed, with these specifics. (1) `ise/makefile`
`bundle-%`: `pip download` of the coprocessor wheel's closure (the lib pin resolved with `--find-links ../iss/dist`,
`-c isaac-constraints.txt`, `--python-version 3.12 --implementation cp --only-binary=:all:`, the platform's tag
list) into the gitignored cache `ise/build/wheels/<platform>/`, tried offline from the cache first; then `pip
install --no-index --find-links <cache> --no-compile --target coprocessor/site-<platform>/`, the console-script
folder removed, every RECORD entry verified present, and the tracked `ise/launch.py` copied in. The three bundles
are built in parallel under `make -j` (a sub-make). The constraints file is used: numpy comes at the record's 2.3.1
(the unconstrained probe had 2.5.4); the coprocessor's own pins already equal the record. (2) The closure is the
same 29 third-party distributions at the same versions on all three platforms (V): click 8.3.3 no longer pulls
colorama on Windows, so the P2 note above about `colorama` is historical. (3) The launcher: `launch.py` puts its own
folder at `sys.path[0]` and calls `amt.dtp.iscp.coprocessor.run`; `app.py` finds Isaac's interpreter as
`sys.prefix` + `python.exe` / `bin/python3`, which is how Kit's own `omni.kit.pipapi` runs pip (V, its source),
with the `${python}` token and `sys.executable` as fallbacks, and logs which of the three sources it starts from.
(4) Verified here: the Windows bundle from the built zip, on Isaac's `python.exe -I -S` outside Kit (`--help`, a start
on a port, `GET /api/application/version`). Not verified: the Linux and aarch64 bundles were built and never run
(the user's Tier 3; whether Isaac's Linux interpreter needs `LD_LIBRARY_PATH` for its own `libpython` is ❓ until
then), and the precedence inside Kit (the same Tier 3). (5) `build-prebuilt-venv.bat` and `package-prebuilt-venv` are
deleted, as C4 says.

### 7.3 Platforms and artifacts (decided, round 4)

| Artifact | Suffix | Carries | Status |
|---|---|---|---|
| `amt_dtp_ise-<v>-linux-x86_64.zip` | `linux-x86_64` | the bundle for Isaac on Linux x86_64 (the container too) | built and shipped |
| `amt_dtp_ise-<v>-windows-x86_64.zip` | `windows-x86_64` | the bundle for Isaac on Windows | built and shipped |
| `amt_dtp_ise-<v>-linux-aarch64.zip` | `linux-aarch64` | the bundle for Isaac on DGX Spark | built and shipped from the first release (decided, round 5), **marked untested in the record** until someone records a Tier 3 pass there |
| `amt_dtp_ise-<v>.zip` | none | no bundle; the coprocessor wheel and the `install` / `run` scripts, so the coprocessor installs its own environment on first start (C4, today's behavior) | shipped **as the fallback** while the bundles are new (decided, round 5); also what an unsupported platform uses |

Four extension zips, then (decided, round 5), plus the docs zip and the two wheels.

- **Naming:** `<os>-<arch>`, the names `uname` and the wheel tags use: `linux`, `windows`; `x86_64`, `aarch64`.
  `aarch64` rather than `arm64` because Linux, manylinux, NVIDIA's requirements page and DGX OS all say `aarch64`
  (`arm64` is Apple's and Windows' name for the same thing). The bundle folder inside the zip follows the same
  convention, `coprocessor/site-<os>-<arch>/`, and the makefile has one `PLATFORMS` list that drives the download,
  the folders and the zips, so adding a platform is one line.
- **Venvs stay per OS (ADR-0029 unchanged): no `venv-aarch64`.** A venv is development-only and is created on the
  machine that uses it, by that machine's interpreter; it is never cross-built, so the OS is all that varies in a
  checkout, and on a DGX Spark `venv-linux/` simply *is* the aarch64 venv. A checkout shared between architectures
  (one tree on NFS, two machines) would need `venv-linux-aarch64`; nobody does that here, and the day someone does,
  the venv folder name is the only change.
- **aarch64, can and should:** *can*, yes: Isaac Sim 6.2 ships for `aarch64`, "currently only supported on DGX
  Spark system" ([Isaac Sim 6.2 requirements](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/requirements.html);
  the same page lists cuMotion as unsupported there, which affects the robot features, not the coprocessor); every
  compiled dependency of the coprocessor has a cp312 `manylinux_*_aarch64` wheel (V, 30 wheels, 74 MB; DGX OS 7's
  glibc against the `manylinux_2_28` floor is ❓ but DGX OS 7 is Ubuntu 24.04-based). *Should*: **yes, from the
  first release, marked untested** (decided, round 5: nobody here has the hardware, the releases are alpha, and a
  user with a DGX Spark is the test). **The mark lives in the record, not in the file name:** `[platforms]
  linux-aarch64 = "untested"` (I1, I5). The Install page renders the platform table with that status, the release
  notes name it, and the extension logs a warning at start on an untested platform. A flag in the artifact name
  was considered and rejected: it has to be removed later, which changes the name every script and page that
  downloads the artifact uses, and the record is already the one place such facts live. **Amended 2026-11-09
  (ADR-0047):** the record's mark is gone; the release notes alone say which platforms were run, and the Install
  page says in prose that the Linux packages are built like the Windows one.
- **The unbundled zip (the user's "no-venv build", confirmed, round 5).** The term clashes with the design's own
  words: the platform bundles are the "no venv" design, and the unbundled zip is the one that *creates* a venv. In
  this spec and the user docs the words are **bundled** (a platform zip) and **unbundled** (no suffix). It builds
  **exactly as today**: the coprocessor wheel plus `install.sh` / `install.bat` / `run.sh` / `run.bat`
  (`iscp/install/`, V), and the first start creates the venv and installs from PyPI (since phase 3 the lib wheel sits
  next to the coprocessor wheel and the scripts install with `--find-links .`, so the pin resolves offline for the lib). **No new scripts for
  aarch64:** the scripts are per OS, not per architecture (`install.sh` runs `python3 -m venv` and `pip install`,
  which fetch the machine's own wheels, V), so a DGX Spark runs `install.sh`. The scripts keep their names, so the
  launch code in `app.py` changes only for the bundle precedence (C4), not for renamed scripts. The unbundled zip
  exists so that a bundle problem on a release never leaves users without a working extension, and so that
  platforms without a bundle have a path. **Removal rule (approved, round 6):** after the bundles have shipped in
  three consecutive releases with a Tier 3 pass on each bundled platform and no bundle-related issue, the unbundled
  zip, the first-start install path, the scripts and ADR-0030 are removed in one change with an ADR.
- **Size:**

  | | Windows x86_64 (V) | Linux x86_64 (V) | Linux aarch64 (V, downloaded only) |
  |---|---|---|---|
  | wheels, compressed | 74 MB | 78 MB | 74 MB |
  | installed folder | 283 MB | 313 MB | ❓ similar |

  The installed size is what the first-start venv costs today anyway; what changes is the *download*: each platform
  zip ≈ 80 MB (with the extension and docs; the folder is zipped again), the unbundled zip ≈ 4 MB as today. One
  zip carrying every platform (≈ 230 MB) was considered and rejected for download size.

  **As built (V 2026-11-03, with numpy 2.3.1 from the constraints):** bundle folders 246 MB (Linux x86_64), 215 MB
  (Windows), 247 MB (aarch64) unpacked (31 distributions each, our two included); the zips are in
  `Reference/dev-environment.md` and the Scratch plan's phase 5 log (Linux x86_64: 85.6 MB; the unbundled zip:
  4.0 MB). A platform zip is exactly the unbundled zip plus one `coprocessor/site-<os>-<arch>/` folder (the makefile
  copies the unbundled zip and adds the folder), so the `install` / `run` scripts are in every zip.

  **As built (2026-11-04, ADR-0044):** every zip's root folder is `amt.dtp.ise-<v>` (the `extension.toml` version
  string), no longer `amt.dtp.ise`, so several versions can sit in one extension search folder; the checkout keeps
  `ise/exts/amt.dtp.ise`. Kit takes the version from `extension.toml` and ignores it in the folder name; its
  Extension Manager enables one version of a name at a time and autoloads an exact id (`Reference/dev-environment.md`,
  "Several versions of the extension side by side", with the sources). Costs: each installed version carries its own
  bundle (≈ 250 MB unpacked); two versions must never be enabled together (the Manager prevents it; the ports are
  fixed); autoload must be set again after an upgrade.

### 7.4 License review of the bundle

Redistributing the wheels unmodified, with their `.dist-info/licenses/` intact, is what `pip install --target` does,
so every license text travels with its package. Read from the wheels on 2026-11-03 (V unless marked):

| Package (both OSes unless noted) | Declared license | Bundled or linked native code | Review |
|---|---|---|---|
| numpy 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | OpenBLAS + LAPACK (BSD-3-Clause), **libgfortran** (GPL-3.0-or-later WITH GCC-exception-3.1; Linux: a separate `.so`, Windows: statically linked into the OpenBLAS DLL), **libquadmath** (LGPL-2.1-or-later, Linux only, separate `.so`); Windows: **`msvcp140.dll`** (see below) | OK. The wheel's `LICENSE.txt` enumerates each bundled library with its license and includes the GCC exception and LGPL texts. The GCC runtime exception permits distributing the runtime with non-GPL programs ([GCC Runtime Library Exception 3.1](https://www.gnu.org/licenses/gcc-exception-3.1.html)); libquadmath is a separately replaceable shared library with its license text included, which is what LGPL-2.1 §6 asks for ([LGPL-2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html)). |
| scipy 1.17.1 | BSD-3-Clause | the same OpenBLAS / libgfortran / libquadmath set; Windows: only the OpenBLAS DLL (V) | OK, same reasoning; same enumeration in its `LICENSE.txt`. |
| pillow 13.0.0 | MIT-CMU | Linux: libjpeg, libtiff, libwebp, libpng, openjp2, lcms2, brotli, zstd, lzma, avif, xcb/Xau, **freetype** (FTL), **harfbuzz** (MIT) (V, `pillow.libs/`); Windows: none (V) | OK. Its `LICENSE` carries every bundled library's text, including the FreeType Project License, whose clause 2 says redistribution in binary form "must provide a disclaimer that states that the software is based in part of the work of the FreeType Team, in the distribution documentation" (V, read from the wheel; [FreeType license page](https://freetype.org/license.html): "a BSD-style license with a credit clause"). **Obligation: one credit line in our notices** (below). |
| scikit-image 0.26.0 | BSD-3-Clause | own extensions only; no DLLs on Windows (V) | OK. |
| manifold3d 3.4.1 | Apache-2.0 (V, the wheel's `LICENSE`) | one extension module that **statically links** Clipper2, oneTBB and nanobind (V: the Linux `.so` has no `libtbb` among its needed libraries but contains oneTBB, Clipper2 and nanobind symbols; upstream's README says these packages "are statically linked to the library", [elalish/manifold](https://github.com/elalish/manifold)); Windows: `msvcp140.dll` (V) | OK. [Clipper2](https://github.com/AngusJohnson/Clipper2/blob/main/LICENSE) is BSL-1.0 (V), which asks for its text only in source distributions, not in "machine-executable object code"; [oneTBB](https://github.com/uxlfoundation/oneTBB/blob/master/LICENSE.txt) is Apache-2.0 (V), the same license text the wheel already ships; [nanobind](https://github.com/wjakob/nanobind/blob/master/LICENSE) is BSD-3-Clause (V), whose binary clause asks for the notice "in the documentation and/or other materials provided with the distribution". The wheel ships only manifold's own license, so **our notices carry the Clipper2, oneTBB and nanobind attributions** (below). No copyleft. |
| pydantic_core 2.33.2, charset_normalizer 3.5.2 | MIT | own extensions only; no DLLs on Windows (V) | OK. |
| everything else (23 wheels) | MIT / BSD / Apache-2.0 / PSF | pure Python | OK (already cleared by `check-licenses.py`, 30 distributions). |

**The Microsoft runtime DLL (the first ❓ of round 3, resolved).** The Windows wheels of numpy and manifold3d each
carry `msvcp140-<hash>.dll`, placed there by `delvewheel` when the wheel was repaired (V: the wheels' `DELVEWHEEL`
files record the repair; numpy's `LICENSE.txt` does not mention it). Isaac's own Kit ships `vcruntime140.dll` but
not `msvcp140.dll` (V, `kit/` and `kit/python/`), so the wheel-bundled copy is what the coprocessor loads. Microsoft
lists the Visual C++ runtime files among the Distributable Code of Visual Studio 2022: "you may copy and distribute
with your program any of the files within the following folder and its subfolders … [VisualStudioFolder]\VC\redist
… You may not modify these files"
([Visual Studio 2022 redistribution](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution)),
and the same page says distribution "is limited to licensed Visual Studio users and is subject to its license
terms" ([Redistribute Visual C++ files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)).
Assessment: the file is one Microsoft permits to be copied with a program, unmodified; the wheel's maintainers put it
there as licensed Visual Studio users, and we redistribute the wheel unmodified, which is the position of every
Python application that ships numpy on Windows (PyInstaller bundles, conda packages). It is not open source, so it
gets a **`REVIEWED` entry naming it** (proprietary, redistributable unmodified under Microsoft's Distributable Code
terms, inside the numpy and manifold3d Windows wheels) and a line in the notices with the link above. The
alternative, stripping the DLL from the bundle and relying on a system-installed Visual C++ Redistributable, is not
taken: `delvewheel`'s loader opens the bundled copy by path, and nothing guarantees the system copy on a user's
machine.

**Required changes.** (1) The `REVIEWED` notes for numpy and scipy in `check-licenses.py` say "we don't redistribute
it"; they change to "we redistribute the unmodified wheels, whose license files enumerate and include the bundled
libraries' licenses; the GCC exception and LGPL (separate shared library) obligations are met by that". (2) New
`REVIEWED` entries: the Microsoft runtime (above), `usd-core` (§5.4). (3) `ise/THIRD-PARTY-NOTICES.md` is
**generated by the build** from two inputs: every distribution in the bundle closures with its declared license
(from the wheels' `METADATA`), and a tracked `notices-extra.toml` ❓ name, holding what the wheels' metadata does
not say: the native libraries inside numpy, scipy, pillow and manifold3d with their licenses, the FreeType credit
line, the Clipper2 / oneTBB / nanobind attributions, the Microsoft runtime. The generated file is reviewed as part
of `make check` (it must name every entry of the extra file). **Conclusion:** no blocker; nothing copyleft reaches
the bundle except through the GCC runtime exception and a separately replaceable LGPL shared library, both with
their texts included; the two round-3 ❓ items are closed with sources; the obligations are attribution lines, all
generated.

**As built (phase 5, 2026-11-03):** the extra file is `ise/notices-extra.toml` (`[[native]]` per library inside a
wheel: package, library, license, platforms, files, where the text travels, source; `[[credit]]` per attribution
printed verbatim); the generator is `.github/scripts/generate-notices.py`, writing the shipped
`exts/amt.dtp.ise/THIRD-PARTY-NOTICES.md` as the tracked `ise/THIRD-PARTY-NOTICES.md` plus one section, "Bundled
coprocessor packages (platform zips only)", from the bundles' `*.dist-info/METADATA` (the installed folders, not the
wheel cache: the cache may hold stale wheels across pin changes) and the extra file; one file for all four zips, the
section clearly marked as not applying to the unbundled zip. `make check` runs `generate-notices.py --check` (the
shipped file equals a fresh generation, names every bundled distribution and every extra entry, and the extra file
names only packages that are in the bundles it claims) and `check-licenses.py --installed <site>` per platform (the
same verdicts from METADATA, nothing installed; the Windows run prints the `REVIEWED_NATIVE` note for
`msvcp140.dll`). The `REVIEWED` notes for numpy and scipy say we redistribute the unmodified wheels. **The table above
was re-verified against the wheels the build actually takes** (numpy 2.3.1, not 2.5.4, because of the constraints):
the same native content, with one refinement, libquadmath is in the Linux **x86_64** wheels of numpy and scipy only
(no libquadmath on aarch64, V), and numpy 2.3.1's Windows wheel carries `msvcp140-*.dll` in `numpy.libs/` as 2.5.4's
does (V, `DELVEWHEEL`).

## 8. The build

- **B1. One build, on Linux x86_64** (`make` at the root; CI on `ubuntu-latest`; WSL on a Windows machine). The
  `.bat` scripts stop building: `build.bat` goes away, `dev.bat`, `clean.bat` and `distclean.bat` stay for
  development on Windows (decision D6, 2026-11-02). **No Windows or aarch64 runner is needed**: every platform's
  bundle is downloaded wheels unpacked into a folder (C1), which pip does for a foreign platform from any host; the
  build never compiles anything.
- **B2. Order and freshness:** the root makefile builds lib → coprocessor → docs → extension, always from clean
  inputs: no "reuse the wheel if one exists" (finding S6: this checkout would have shipped a stale coprocessor).
  Targets: `make` (= `build`), `make test`, `make check` (licenses, content, `mkdocs --strict`), `make clean`, `make
  distclean` (also removes every venv, ADR-0029), `make dev` (§9), `make isaac-record` (§6), `make isaac-test`
  (§11). `build` no longer depends on `clean`, so `make -j` is safe (S12).
- **B3. Artifacts** in `dist/` are exactly: the extension zips of §7.3 (one per platform in the makefile's
  `PLATFORMS` list, plus the unbundled one), the docs zip, the lib wheel, the coprocessor wheel (new: it is a
  release artifact in its own right, so a standalone coprocessor can be installed with `pip`). The release workflow
  uploads everything in `dist/` (unchanged), so the list *is* the allowlist.
- **B4. What `make` guarantees:** every artifact carries the version from V1; no tracked file is modified (V2; the
  tree is clean after a build, failed or not); every extension zip contains the lib in `pip_prebundle`, the
  coprocessor wheel, the docs site in `docs/`, the record, and `THIRD-PARTY-NOTICES.md`; a platform zip also
  contains that platform's bundle and the notices cover it; `make check` passes.
- **B5. Small fixes folded in** (S12): `lib/makefile`'s undefined `lib_dst`, the extension makefile's
  `docs_src_rel`, pinned docs sub-dependencies (no `-U`), ruff and mypy run by `make check`, `mkdocs --strict` in
  CI.

**As built (phases 2 to 5, 2026-11-03):** B1 (phase 5: `ise/build.bat` and `build-prebuilt-venv.bat` deleted;
`ise/distclean.bat` added for the wheel cache; `iss/build.bat` kept as the WSL wrapper `iss/test.bat` calls, not a
Windows build), B2 (phase 2; `make check` also runs `notices-check` since phase 5), B3 (phase 5: `dist/` holds the
three platform zips, the unbundled zip, the docs zip and both wheels; CI's `build-linux` asserts exactly that list
from `read-version.sh` and `isaac-record.py --platforms`), B4 (phase 5; the Tier 3 half of it is phase 8), B5 (phase 2,
except "ruff and mypy run by `make check`": **as built 2026-11-04 (ADR-0046), the quality tools are available, not
enforced**: ruff, mypy and eight more are configured and run by `make quality` (report only) and `make
quality-<tool>` (failing), and `make check` runs only those named in `QUALITY_ENFORCE`, empty until a tool's findings
are fixed; `Reference/dev-environment.md`, "Build and checks"). The `PLATFORMS` list lives
in `isaac-record.py` (`--platforms`), read by the root and `ise/` makefiles (`?=`, so `make PLATFORMS=windows-x86_64`
builds one platform locally) and by CI; the record's `[platforms]` table has the same rows. Since 2026-11-04 every
extension zip unpacks to `amt.dtp.ise-<version>/` (§7.3 as built, ADR-0044); CI's artifact assertion is by file name
and unchanged.

## 9. Development setup

- **D1. One command per OS:** `make dev` (Linux, WSL) or `dev.bat` (Windows) at the root runs each subproject's
  dev setup: venvs with editable installs (`iss`, `iscp`: `pip install -e`), the extension's
  `pip_prebundle` with the lib **linked** (one link, `pip_prebundle/amt/dtp/iss → ../../../../../../iss/src/amt/dtp/iss`,
  six levels up from the link's folder, created by `dev`, in a gitignored folder; built in phase 3 in `ise/`'s own
  `dev`), the `coprocessor/` link in the extension (as today), the VS Code
  settings (D3), and the record diff (I2). **The link, not a `.pth` file (decided, round 6):** a `.pth` file lists
  folders for Python to add to its import path, but Python reads `.pth` files only in registered site directories,
  and Kit adds `pip_prebundle` to the path directly, so the file would most likely be ignored; the link is the
  mechanism the extension already uses for `coprocessor/` today (V) and needs no verification in Isaac beyond
  phase 3's own Tier 3 run, which asserts the lib imports from `pip_prebundle` (N2).
- **D2. The `ise/isaac-sim` symlink is the anchor** (gitignored, created per checkout by the developer; `dev`
  refuses to run without it and says what to link). Everything that needs the install (the record, VS Code paths,
  Tier 3, the agent loop) finds it there.
- **D3. VS Code settings are generated, not maintained.** Isaac ships `.vscode/settings.json` in its install with
  every extension folder in `python.analysis.extraPaths`, "automatically filled by build system" (V). `dev` writes
  `ise/.vscode/settings.json` (gitignored) by merging:
  - a tracked **template**, `ise/.vscode/settings.template.json`, holding our own keys and paths (today's
    custom entries, V: `exts/amt.dtp.ise`, `exts/amt.dtp.ise/pip_prebundle`, the editor rulers, Pylance, git
    settings, `useLibraryCodeForTypes`, `autoImportCompletions`), with placeholders for the per-OS values;
  - Isaac's list, each entry prefixed `isaac-sim/`;
  - the per-OS interpreter (`isaac-sim/kit/python/python.exe` or `…/bin/python3`) and its `Lib`/`site-packages`
    paths.
  `settings.windows.json` and `settings.linux.json` are deleted (today 417 of their 657 entries no longer exist in
  the installed Isaac and 441 of Isaac's are missing, V). A new Isaac version needs nothing but re-running `dev`.
  The generated file is gitignored; the template is the only tracked input; generation is idempotent and `make
  check` reports when the template is newer than the generated file.
  - **Is this a good solution, and ordinary practice? (round 4)** Yes. VS Code's own guidance is to commit workspace
    settings that the team shares and keep machine-specific values out
    ([VS Code: user and workspace settings](https://code.visualstudio.com/docs/configuration/settings)), and
    Pylance's `python.analysis.extraPaths` is the documented way to resolve imports that the selected interpreter
    can't see ([Pylance settings](https://github.com/microsoft/pylance-release/blob/main/DOCS.md)). Isaac's own
    documented VS Code workflow *is* its generated `settings.json` ("automatically filled by build system", V), so we
    derive from the vendor's generated list rather than copying it once. "Tracked template plus machine-local
    generation" is the usual shape for shared configuration with local values (`.env.example` → `.env`,
    `settings.json.in`). Alternatives weighed: a hand-maintained relative list (the status quo: two-thirds stale
    after one Isaac upgrade, because the list is Isaac-version-dependent and therefore must be derived); a
    `pyrightconfig.json` instead of `settings.json` (same data, another file, and Isaac's format is the one we
    merge); a venv whose `.pth` lists Isaac's paths so that Pylance *and* offline scripts see them through the
    interpreter (attractive, kept as a later refinement: Kit extensions don't import outside Kit anyway, and VS
    Code's interpreter choice is per-user state). One ❓ to confirm during implementation: that Pylance settings
    are folder-scoped in a multi-root workspace (D4), which is what lets each subproject keep its own.
- **D4. A root `.vscode/DTP-Isaac-Sim-Service.code-workspace`** (tracked) lists `iss`, `iscp`, `ise`, `docs`
  as folders for people who want one window; each folder's `.vscode/settings.json` still applies inside it, so
  one-window-per-subproject (the user's habit) keeps working. `iss` and `iscp` commit small settings; VS Code
  discovers `venv-*` interpreters itself.

**As built (phase 6, 2026-11-03; as-built detail in `Reference/dev-environment.md`, "Development setup"):** D1–D4 as
designed, with these specifics. (1) The root `make dev` runs `make -C iss dev`, `make -C iscp dev`, `make -C docs
venv` (a new target: the venv without serving) and `make -C ise dev`; the root `dev.bat` runs `iss\dev.bat` (new:
`venv-windows` with `pip install -e .[dev]`), `iscp\dev.bat`, `docs\venv.bat` (new: the venv part of `docs\dev.bat`,
which now calls it) and `ise\dev.bat`. Both refuse without `ise/isaac-sim` and print the `ln -s` / `mklink` line; a
second run is a refresh (the venv touchfiles are up to date, the links are remade after `clean`, the settings file is
rewritten identically). `ise/`'s own `dev` no longer runs the coprocessor's `make dev` (R2: the root orchestrates);
root `clean.bat` / `distclean.bat` were added to match the makefile. (2) The generator is
`.github/scripts/vscode-settings.py` (stdlib; JSON-with-comments for the template and Isaac's file); the template
holds the former files' shared keys (`editor.rulers`, the two `autoDetect` keys, `python.languageServer`, the two
`git.*` keys, `useLibraryCodeForTypes`, `autoImportCompletions`, `python.defaultInterpreterPath` with
`{{interpreter}}`, and `extraPaths` = `exts/amt.dtp.ise`, `exts/amt.dtp.ise/pip_prebundle`, `{{python-lib}}`,
`{{isaac-sim}}`). The OS is read from the install's layout (`python.exe` vs `bin/python3`), not from the running OS,
so WSL and Windows generate the same file for one checkout (V: identical hash). Against Isaac Sim 6.2.0: 672 of
Isaac's 677 entries exist and are kept; the 5 dropped are two extensions' empty `pip_prebundle` folders,
`kit/plugins/bindings-python`, and the Linux-only `kit/python/lib/python3.12` pair (the Windows `Lib` pair comes from
`{{python-lib}}`). `--check` (root `make check`, `vscode-check`) warns when the file is missing, older than the
template, or differs from a fresh generation; it never fails. `distclean` removes the file. (3) The ❓ of D3 is
closed: `python.analysis.extraPaths`, `useLibraryCodeForTypes`, `autoImportCompletions` and `autoSearchPaths` are
declared with `"scope": "resource"` (V, read from the installed Pylance 2026.4.1 manifest, `package.json`; the same
in [Pyright's extension manifest](https://github.com/microsoft/pyright/blob/main/packages/vscode-pyright/package.json)),
and VS Code applies resource-scoped settings per folder in a multi-root workspace
([VS Code: multi-root workspaces](https://code.visualstudio.com/docs/editing/workspaces/multi-root-workspaces)), so
each subproject's `.vscode/settings.json` applies inside its folder; `python.defaultInterpreterPath` is
`machine-overridable` (V, the Python extension's manifest), which a folder's settings may still set. (4) D4's "VS Code
discovers `venv-*` itself" is NOT what the current docs say: the Python Environments extension searches
`./**/.venv` by default, and other folders need `python-envs.workspaceSearchPaths`, which "must be configured at the
workspace or folder level" ([VS Code: Python environments](https://code.visualstudio.com/docs/python/environments)); the
legacy `python.venvFolders` is `machine`-scoped (V, the manifest) and can't be committed. So `iss/.vscode/settings.json`
(new) and `iscp/.vscode/settings.json` carry `"python-envs.workspaceSearchPaths": ["venv-linux", "venv-windows"]`
(folder names, no interpreter path pinned); `iscp` keeps its `defaultInterpreterPath` line. ❓ That the venvs then
appear in the interpreter list is to be checked in VS Code. (5) The workspace file lists `iss`, `iscp`, `ise`,
`docs`, `container` and no settings.

## 10. Docs

- **T1.** The site is built once from `docs/public/` (the public site, `mkdocs.yml`; the developer site,
  `mkdocs.dev.yml`, adds `docs/agents/` and `docs/scratch/` through a staged tree and is never shipped:
  `documentation-structure.md`, ADR-0045), written to `docs/dist/`, zipped as a release artifact, and embedded in
  the extension at `exts/amt.dtp.ise/docs/` (`ise/makefile` copies `../docs/dist/`), where `management/core.py` serves it
  with `StaticFiles` on port 8012 (V). The embedded copy always matches the installed version.
- **T2. CONTRIBUTING.md is a pointer; the content is the *Contributing* page** (decided 2026-11-03, **done in
  round 5**). GitHub surfaces `CONTRIBUTING.md` in PR and issue flows, so it exists: purpose, the links to the
  chapter online and in the repo, and the contribution-licensing section (Apache-2.0 §5, DCO sign-off), which is
  the one section that appears in both places because GitHub readers need it where GitHub shows it. Everything
  else (branch model, version conventions, triggering a release, adding a feature, bug fixes, cutting a line, the
  rulesets, the pre-merge check, workflow permissions, things to verify) moved **verbatim** to *Extension
  Development › Contributing* (`05-Contributing.md`), in one change, with two adaptations: repo-relative links
  became GitHub links (the site can't link into the tree), and the "What the build produces" subsection became a
  link to *Build and Release* (it duplicated that page and was already out of date). A status note on the page says
  it describes today's process, and *Build and Release* the target build. Why a *Contributing* page and not a
  *Branching and Releases* page: it is what GitHub calls the thing, it is what a contributor looks for, and the
  release procedure is a contributor's task; if the page ever splits, the rulesets and workflow permissions go to a
  *Repository Settings* page, the rest stays. ❓ The `gitGraph` diagrams render through the site's bundled
  Mermaid (Material documents flowcharts, sequence, class, state and ER diagrams as supported; other types render
  without theme integration): check in the built site.
- **T3.** The record renders into the user docs (I3); the Extension Development overview loses its placeholders and
  its structure table (moved to Repository Structure).
- **T4. *Upgrading Isaac Sim*** (`06-Upgrading-Isaac-Sim.md`, approved round 5): the checklist of I5, written as the
  target procedure with a status note for the time before the record exists.

## 11. Tests and CI

| Tier | What | Where | When |
|---|---|---|---|
| 1 | pure-Python tests: `iss/tests`, `iscp/tests`, the record-consistency tests (I3), the namespace tests (N2) | GitHub-hosted runner, `make test` | every PR |
| 2 | the `pxr` tests, with `usd-core==<record.usd>` from the lib's `usd` extra (12 MB wheel; cp312 and cp313 for Linux and Windows, V 2026-11-03) under the record's constraints file. **Built (phase 4):** `make -C iss test` and `iss/test.bat` install `[server,usd]` with `-c`; the two `pxr` tests run instead of skipping | same job | every PR |
| 3 | real Isaac Sim, headless: the extension loads, `amt.dtp.iss` imports from `pip_prebundle`, the coprocessor starts on Isaac's interpreter from the bundle and answers, the record matches (I4), the offline harnesses | `make isaac-test` on a developer machine with the `isaac-sim` symlink and a GPU | by a developer (or an agent **on request**, AGENTS.md says so) before a release PR, on each platform that ships a bundle |

**Tier 3 runs locally, not in CI (decided, round 4).** Cloud GPU runners were evaluated and set aside: GitHub's
hosted GPU runners exist only on Team and Enterprise plans at a per-minute price, the Isaac Sim image is a
multi-gigabyte NGC pull behind an API key and EULA, and a run would cost on the order of a dollar and a quarter
hour; the organization has no local runners. Neither CI nor the container is tied to Tier 3 now. `make isaac-test`
is a target for a human or an agent on a dev machine; its result is part of the release checklist (the Build and
Release page), not a status check. The evaluation and its numbers are kept in the Scratch plan for the day this is
revisited. What Tier 3 never proves: rendering and the UI; those stay manual.

CI jobs: `version-check` (unchanged), `test` (Tier 1+2), `build-linux` (`make` + `make check`, including
`mkdocs --strict`, S12). Three jobs, all on `ubuntu-latest`; no other runner. **As built (2026-11-04, ADR-0046):**
the code-quality tools (ruff, mypy, vulture, bandit, interrogate, radon/xenon, pip-audit, deptry, import-linter,
coverage) are configured and runnable (`make quality`, `make quality-<tool>`) but **not enforced**: `make check`,
and so CI, runs only the tools named in the root makefile's `QUALITY_ENFORCE`, empty until a tool's findings are
fixed. `pytest-timeout` is the one addition active in `make test` (a 300 s per-test guard, not a finding). The
hand-written boundary tests (N2, C5) stay; `.importlinter` states the same invariants as contracts.

**As built (phase 8, 2026-11-03; as-built detail in `Reference/dev-environment.md`, "Tests" › Tier 3):** `make
isaac-test` (root makefile; `ZIP=dist/<platform zip>` for a built zip) and `ise\isaac-test.bat` (Windows, Isaac's own
Python) run `.github/scripts/isaac-test.py`, which launches `kit.exe apps/isaacsim.exp.full.kit --no-window
--ext-folder <ise/exts or the unzipped zip> --enable amt.dtp.ise --exec .github/scripts/isaac-test-kit.py` with the
user's Kit config left out, Kit's log in the gitignored `ise/build/isaac-test/`, and a default extension
configuration; the in-Kit script checks the extension, the lib's import and version, the record (I4), the platform
status, the four APIs and the coprocessor's version, writes `result.json` and quits Kit with the status; the driver
adds the coprocessor's launch path and answer time from the log (10 s budget from a bundle, 180 s otherwise; since
ADR-0053, 2026-11-30, the in-Kit script measures the first start, 30 s from a bundle, and a second start, 10 s,
itself, and the driver's log reading is only the fallback), prints
the summary and exits non-zero on a FAIL. Deviations from the row above: the offline harnesses are **not** part of
it (they stay in Scratch, phase 4); the lib's version check is SKIP, not FAIL, from a dev-mode checkout (the link
has no metadata), and so is the coprocessor's when it runs from the development venv, whose editable install was made
without the build's `VERSION` file and reports `0.0.0` (2026-11-12); the driver fails that SKIP from any other launch
path. First run (Windows, built state): 58 s, 10 of 11 checks pass; the coprocessor ran from the
Windows bundle on Isaac's interpreter and answered in 5.1 s (check 6 of §14 holds for it); **the one FAIL is
`amt.dtp.iss.__version__` = `0.0.0+unknown` inside Kit**, because Kit's fast importer serves `pip_prebundle`
outside `sys.path` and resolves distribution names as module names (V, Kit's source; detail and the fix in
`Reference/dev-environment.md`), so V2's "works in `pip_prebundle` because pip writes the `.dist-info`" holds offline
but not under Kit's importer: a lib fix is needed before a platform can be recorded `tested`.

## 12. The container

Keep it (decision D11); fix it (finding S7): the base image tag comes from the record (I3); the build arg is a
release tag (default: the version the checkout carries) and only `amt_dtp_ise-<v>-linux-x86_64.zip` is downloaded
(not `releases/latest`, which excludes prereleases,
[GitHub REST: get the latest release](https://docs.github.com/rest/releases/releases#get-the-latest-release)); the
Dockerfile unzips one artifact into `/isaac-sim/exts`; port 8014 (kinematics) is published; `make dev` in
`container/` looks for the right file name. It is a deployment, not a test host (round 4): Tier 3 runs on a dev
machine. Running Tier 3 inside the container stays possible by hand (the symlink can point at `/isaac-sim` in it)
and is not built now. **Built:** the tag argument and the single asset in phase 2; the base image tag from the
record in phase 4 (`make` writes `.env` for `docker compose`; `make ISAAC_SIM_VERSION=…` overrides); the platform
zip's name in phase 5 (`ASSET` defaults to `amt_dtp_ise-<v>-linux-x86_64.zip`; `make dev` copies that zip from
`ise/dist/`; `make ASSET=amt_dtp_ise-<v>.zip` installs the unbundled one). ❓ The image hasn't been built against 6.2
(no Docker with a GPU here).

## 13. Agent bootstrapping

The `isaac-sim` symlink is the anchor (D2); `make isaac-test` is the loop: launch Isaac headless with the extension,
run the checks, collect Kit's log, exit with a status. It is long and needs a GPU, so agents run it only when asked
(AGENTS.md, Rules); what an agent may run freely is Tier 1 and 2. The `run` skill points at it.

**As built (phase 8, 2026-11-03):** as designed. `.claude/skills/run/SKILL.md` is the `run` skill (the built-in
`run` skill defers to a project skill of that name): the command per OS, the guards an agent checks before launching
(no Kit process, ports 8011-8014 free, once, with the timeout), where the log lands and the redaction rule, and what
to run when Isaac Sim wasn't asked for. AGENTS.md's Environment summary and `CLAUDE.md`'s skills line name it.

## 14. Acceptance checks

1. `git clone … && make && make test && make check` passes on a clean Linux machine and leaves the tree clean.
2. `dist/` holds exactly the artifacts of B3 (one zip per platform in `PLATFORMS`, the unbundled zip, the docs zip,
   two wheels), each named with the version of V1.
3. Each wheel contains no `amt/__init__.py` and no `amt/dtp/__init__.py` (N2); `pip install` of the lib and the
   coprocessor wheels into one venv imports both, and `pip install amt-dtp-iss[usd]` imports `pxr`.
4. A platform zip contains `pip_prebundle/amt/dtp/iss`, `coprocessor/site-<os>-<arch>/` with the closure for that
   platform only, `docs/index.html`, `config/isaac-sim.toml`, and a `THIRD-PARTY-NOTICES.md` naming every bundled
   library of §7.4 including the native code inside the wheels; the unbundled zip has no `site-*` folder and its
   notices cover only what it carries.
5. Tier 1 fails when a pin disagrees with the record, or when a tracked file states another Isaac version; `make
   check` fails when a closure (extras included) has a distribution that is neither `ALLOWED` nor `REVIEWED`.
6. In Isaac (Tier 3), from a platform zip: the extension loads; `amt.dtp.iss.__version__` equals the extension's
   version; the coprocessor is up with no network, on Isaac's interpreter, within 30 s on the first start after the
   zip is unpacked and within 10 s on a later start (ADR-0053; "10 s on first start" until 2026-11-30, which a
   freshly unpacked bundle does not meet: about 12 s measured on Windows, for its first read and its bytecode); its
   `GET /application/version` equals the extension's; `Usd.GetVersion()` equals the record. From the unbundled zip:
   the same, except that the first start may take minutes and needs network (today's behavior).
7. `make dev` / `dev.bat` on a fresh clone with the symlink produce `settings.json`, the links, the venvs and a
   record identical to the committed one (or a printed diff).

## 15. Decisions recorded (ADR-0031 to ADR-0043)

Recorded in `Reference/decisions.md` on 2026-11-03 (the upgrade-procedure bullet is part of ADR-0036). The drafts
are kept here as the summary they were written as.

- **The lib is a dependency, not a copied subtree; `amt.dtp.*` is a PEP 420 namespace; the lib is `amt.dtp.iss`;
  the extension stays `amt.dtp.ise`.** (R1, N1–N5.) Alternatives: keep the copy (two import paths, brittle links); a
  platform-neutral name now (rejected: ISS is Isaac-specific, interview 2026-11-02); the extension as `amt.dtp.iss`
  (rejected: two regular packages of one name, N5).
- **The coprocessor imports only the lib's geometry models, the models it serves, the client types and logging
  (C5); it is renamed and its models extracted the day a second engine needs it, not before.** Alternative: a
  neutral models package now (rejected: a third distribution for a consumer that doesn't exist).
- **Subproject folders are named by acronym: `iss/`, `iscp/`, `ise/`** (decided round 6; done in phase 3).
  Alternatives: keep `lib/`, `coprocessor/`, `extension/`; distribution names as folders; `client/`, `sdk/`,
  `python/` for the lib alone (§3, folder names).
- **The lib is pure Python.** (L1.) Alternative: allow compiled extras in `pip_prebundle` (Kit can't install them).
- **One version in `extension.toml`; runtime versions from package metadata; the build rewrites no tracked file.**
  (V1–V3.) Alternative: tag-driven versions (`setuptools-scm`), rejected because it inverts the release design.
- **The Isaac Sim environment record**, generated, compared by `dev`, written only by `make isaac-record`;
  `[bundled]` is the lib's dependencies not in `pip_prebundle`; it also renders as a pip constraints file. (I1–I4.)
  Alternative: keys in `extension.toml` (❓ Kit tolerance), prose in the install page (the status quo: fifteen
  copies).
- **The coprocessor runs on Isaac's interpreter from a per-platform bundle built on Linux x86_64; the unbundled
  artifact keeps the first-start install as a fallback until the bundles are proven.** (C1–C4; amends ADR-0030,
  which becomes the fallback path; ADR-0029's venvs remain for development; approved round 5.) Alternatives:
  bundles only (rejected for now: no fallback while the bundles are new); a PyInstaller executable (rejected: it
  can't be built from one Linux host, needs hooks for the scientific stack, and is a second packaging path, §7.2).
- **Platform artifacts are named `<os>-<arch>` with `aarch64` for 64-bit Arm; four extension zips (three platforms
  and the unbundled one); venvs stay per OS; an untested platform ships marked untested in the record, never in
  the file name.** (§7.3, I1, I5; decided round 5.) Alternatives: `arm64` (Apple's and Windows' name; Linux,
  manylinux and NVIDIA say `aarch64`); a `venv-aarch64` (rejected: a venv is never cross-built, so the machine's OS
  names it); withholding the aarch64 zip until tested (rejected: alpha releases, and a user with the hardware is the
  test); a "testing" flag in the artifact name (rejected: it has to be removed later and renames the artifact).
- **One Linux x86_64 build; `.bat` scripts for development only; no Windows or Arm runner.** (B1.) Alternative: a
  Python build driver that runs natively on both OSes (rejected for now; `make` is documented and works).
- **The license policy has two scopes: everything we depend on passes the check, extras included; everything we
  redistribute also gets its notices. `usd-core` passes with a reviewed entry; `LicenseRef-` ids never enter
  `ALLOWED`. The bundle's license review (§7.4) is accepted: redistribution of the unmodified wheels with generated
  notices.** (§5.4, §7.4; approved round 5.)
- **The Isaac Sim upgrade procedure is a user docs page, and the record carries per-platform tested status.**
  (I5, T4; approved round 5.) The status part was reversed on 2026-11-09 (ADR-0047).
- **Generated VS Code settings from Isaac's own, with a tracked template; a root workspace file.** (D3, D4.)
- **CI tiers; Tier 3 runs on a dev machine by a human or an agent on request, never in CI; the container is a
  deployment, not a test host.** (§11, §12.) Alternatives: a self-hosted GPU runner (none exist); GitHub's hosted
  GPU runners through the container (evaluated 2026-11-03, set aside for cost and plan requirements).
- **CONTRIBUTING.md is a pointer; the docs are the source.** (T2.)

## 16. Open questions

Closed in round 4: per-OS zips (yes, plus the unbundled one, §7.3); the GitHub plan (moot, Tier 3 is local);
the record's name, place and `[bundled]` scope (I1, I2); the coprocessor version endpoint and warn-vs-refuse (V3).
Closed in round 5: the unbundled zip (confirmed, builds as today, four zips); aarch64 (ship from the first
release, marked untested in the record); the extension id (stays `amt.dtp.ise`, N5); the coprocessor's future
(C5, extract then); PyInstaller (no, §7.2); the bundle's license review and `usd-core` (approved); one Linux build
(approved); the upgrade page (written, T4); CONTRIBUTING.md (moved, T2).

Closed in round 6: the folder rename (yes, all three, phase 3); the unbundled zip's removal rule (approved); the
lib link in `pip_prebundle` (the link; `.pth` dropped).

**No open decision remains.** What is left before acceptance is reading, not deciding: the spec is long, and the
pieces most worth a second look are the `[bundled]` scope rule (I2), the license policy's two scopes (§5.4 P1–P2),
the launch precedence (C4), the `[platforms]` statuses being the one hand-edited part of the record (I5), the
extension title change (N5), and the acceptance checks (§14), which are what "done" will be measured against.

Small ❓ items to confirm during implementation, not decisions: Pylance settings' folder scope in a multi-root
workspace (D3); the OpenUSD version since which the wheel is TOST-licensed (§5.4);
DGX OS's glibc for the aarch64 wheels (§7.3); the
`gitGraph` diagrams on the Contributing page (T2); the lib link in
`pip_prebundle` importing in Isaac (D1, asserted by Tier 3 in phase 3). Closed in phase 4 (2026-11-03): the exact
`[bundled]` set (click, numpy, pydantic, requests); `make isaac-record` from WSL through the Windows symlink (works:
interop runs Isaac's `python.exe`, and the probe code needs no path); the `[platforms]` key names (`<os>-<arch>` as
§7.3 names them). Closed in phase 5 (2026-11-03): the extra file's name (`ise/notices-extra.toml`); the platform zip
size (≈ 80 MB, measured); the installed aarch64 size (247 MB, like x86_64). Opened in phase 5, for Tier 3 (phase
8): the Linux bundle running on Isaac's `kit/python/bin/python3` under `-I -S` with `LD_LIBRARY_PATH` scrubbed
(❓ whether that interpreter finds its `libpython` by RPATH; the Windows one needs nothing); the launch precedence
seen in Kit's log; the interpreter found from `sys.prefix` inside Kit (V from Kit's own pipapi source, not yet from
a run). Closed in phase 6 (2026-11-03): Pylance's folder scope (`resource`, §9 as built). Opened in phase 6, for the
user's VS Code: that `python-envs.workspaceSearchPaths` makes the `venv-*` folders appear as interpreters (§9 as built,
item 4).

## 17. Phases

1. This spec and the two user pages, reviewed (now).
2. Independent fixes: S6 (stale wheel reuse), S7 (container), S12 (small fixes), the overview page. (S9, the
   CONTRIBUTING move, is done: round 5.) **Built 2026-11-03.**
3. Lib as dependency + naming + version (R1, N1–N5, V1–V3, C5) and the folder rename: one change,
   since they touch the same imports and paths. **Built 2026-11-03.**
4. The record, its constraints file and tests (I1–I4), the `usd` extra with its reviewed entry, Tier 2 (§5.4, §11).
   **Built 2026-11-03** (I4's Tier 3 assertion with phase 8).
5. The coprocessor bundle (C1–C4), the launch precedence, the license-check scopes and generated notices (§5.4,
   §7.4), the platform and unbundled artifacts (B3). **Built 2026-11-03** (the Linux and aarch64 bundles unrun until
   Tier 3).
6. `dev` generation: VS Code template and workspace (D1–D4). **Built 2026-11-03** (the VS Code look is the user's).
7. The extension audit and moves (E2).
8. The Tier 3 target `make isaac-test` for dev machines (§11, §13); the first Tier 3 run per platform. **Built
   2026-11-03** (the target, `ise\isaac-test.bat`, the two scripts, the `run` skill, the docs); the first run on Windows
   found the lib's version unknown under Kit's fast importer (§11 as built), so no platform is `tested` yet; the
   Linux and aarch64 runs are the user's.
