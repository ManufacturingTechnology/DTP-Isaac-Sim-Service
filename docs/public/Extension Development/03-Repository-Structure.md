---
title: 'Repository Structure'
---

# Repository Structure

The repository holds the **Isaac Sim Service (ISS)**: an Isaac Sim extension, the Python library that is its
interface, a sidecar application the extension launches, the documentation, and a container deployment. Each lives in
its own subproject with its own build, and the dependencies between them point one way.

!!! note "Status"
    Everything on this page is built.

## The subprojects

| Path | Name | What it is | What it produces |
|---|---|---|---|
| `iss/` | **the lib**, `amt-dtp-iss` | The Python interface to the service: the data models, the clients for the service and the coprocessor, the control APIs (segments, automation components, robots), the IIoT adapters behavior scripts use (MQTT, MTConnect), the behavior script loader, the coprocessor launcher, logging, input devices. Pure Python, no Isaac Sim dependency, installable anywhere with `pip`. | `amt_dtp_iss-<version>-py3-none-any.whl` |
| `iscp/` | **the coprocessor (ISCP)**, `amt-dtp-iscp` | A separate application the extension starts and stops, for capabilities whose Python packages can't run inside Isaac Sim (today: boolean operations on meshes for process simulation, through trimesh, manifold3d and scipy). Depends on the lib. | `amt_dtp_iscp-<version>-py3-none-any.whl` |
| `ise/` | **the extension (ISE)**, `amt.dtp.ise` | The Isaac Sim extension: everything that must run inside Isaac Sim (entities, transducers, robots, behavior scripts, the web APIs, the UI). It embeds the lib, the coprocessor with its packages, and the documentation. | one zip per platform, `amt_dtp_ise-<version>-<os>-<arch>.zip`, and the unbundled `amt_dtp_ise-<version>.zip` ([Build and Release](04-Build-and-Release.md#what-make-produces)) |
| `docs/` | the documentation | This site (MkDocs), built once, published online **and** embedded in the extension, so an installed extension always carries the docs for its own version (served on port 8012). | `amt_dtp_ise_docs-<version>.zip` |
| `container/` | the container | A Docker Compose deployment that takes NVIDIA's Isaac Sim image and installs a released extension into it. Never a release artifact: Isaac Sim can't be redistributed. | a local image |

Testbeds and demo assets live in a separate repository, `DTP-Isaac-Sim-Service-Alpha-Testbeds`.

## How they depend on each other

```mermaid
flowchart LR
    LIB["lib<br/><code>amt.dtp.iss</code>"] --> ISCP["coprocessor<br/><code>amt.dtp.iscp</code>"]
    LIB --> ISE["extension<br/><code>amt.dtp.ise</code>"]
    ISCP --> ISE
    DOCS["docs"] --> ISE
    ISE --> C["container"]
```

- A subproject never reads a sibling's source tree. It consumes the sibling's **artifact** at build time (the lib's
  wheel goes into the extension's `pip_prebundle`; the coprocessor's wheel and its packages go into the extension's
  `coprocessor/` folder) and the sibling's **installed package** during development (editable installs, one link).
- The lib depends on nothing else in the repository and never imports Isaac Sim (`omni`, `isaacsim`, `pxr`, `carb`).
  That is what lets its tests run on plain Python in CI.
- The extension holds only what needs Isaac Sim: a module that imports Isaac or must run on Isaac's main loop
  belongs there; anything else belongs in the lib.

## Names

| | Distribution (`pip install …`) | Import package | Isaac Sim extension id |
|---|---|---|---|
| the lib | `amt-dtp-iss` | `amt.dtp.iss` | – |
| the coprocessor | `amt-dtp-iscp` | `amt.dtp.iscp` | – |
| the extension | – | `amt.dtp.ise` | `amt.dtp.ise` |

`amt.dtp` is the shared namespace for AMT's Digital Testbed Platform services. It is a Python *namespace package*
([PEP 420](https://peps.python.org/pep-0420/)): no distribution ships an `amt/__init__.py` or `amt/dtp/__init__.py`,
so several `amt-dtp-*` packages can be installed side by side and the extension folder can provide `amt.dtp.ise`
while `pip_prebundle` provides `amt.dtp.iss`. Imports are always absolute (`from amt.dtp.iss.control import …`),
also in behavior scripts.

The lib is named for what it is, the interface to the *Isaac Sim* Service. If a platform-neutral core is ever
needed (for an Unreal or Unity adapter), it will be extracted from the lib into its own package at that time. The
same holds for the coprocessor: its HTTP API is already engine-neutral, and it uses only the lib's geometry models;
a second engine would get a shared models package then, not now.

The extension keeps its own id, `amt.dtp.ise`, rather than the product's `amt.dtp.iss`: two Python packages of the
same name can't both be importable, and the lib already is `amt.dtp.iss`. What Isaac Sim's Extension Manager shows
is the extension's title from `extension.toml`, *AMT DTP Isaac Sim Service (ISS)*; the id is the technical name.

## Inside the lib

Modules are organized by domain, not by who uses them:

| Module | Contents |
|---|---|
| `amt.dtp.iss.models` | the shared pydantic models: the service configuration (`configuration`), workpieces and their materials (`workpiece`), the geometry workpieces are spawned from (`geometry`); all re-exported by the package |
| `amt.dtp.iss.control` | the control APIs: `ApiHost`, automation components, `CoreApi`, segments, robots and motion, transducer models, client code generation |
| `amt.dtp.iss.client` | the Management API's client (`client.management`: `ManagementClient` and the request and response models) and the coprocessor's (`client.coprocessor`) |
| `amt.dtp.iss.packaging` | environment and asset packages: layout and archives, validation, cleanup, the behavior script model (`scripts`) |
| `amt.dtp.iss.geometry` | geometry helpers (face and point generators, transformers, refinement) |
| `amt.dtp.iss.devices` | input devices (the SpaceMouse HID reader) |
| `amt.dtp.iss.logging` | logging |

A module with a leading underscore (`models._editing`, `packaging._loader`, `coprocessor._launcher`) is **private**:
code only the extension uses, kept in the lib so that plain Python tests it. It is not part of the lib's interface
and may change without notice.

The lib is pure Python and stays that way. Optional extras add dependencies for particular uses:
`amt-dtp-iss[server]` installs FastAPI and uvicorn for hosting the control APIs outside Isaac Sim;
`amt-dtp-iss[dev]` installs the build, test and code-quality tools ([Code Quality](08-Code-Quality.md));
`amt-dtp-iss[usd]` installs `usd-core` (OpenUSD from
PyPI, pinned to the version Isaac Sim bundles, from the environment record below) for programs that read USD without
Isaac Sim, and for the tests. Inside Isaac Sim the lib runs on the packages Isaac Sim bundles, so its dependency ranges
always include the versions in the record; a test keeps that true.

## Inside the extension

```
ise/
  exts/amt.dtp.ise/
    config/
      extension.toml        # Kit metadata; the one place the version is set
      isaac-sim.toml        # the Isaac Sim environment record (below), generated
      isaac-constraints.txt # pip constraints rendered from the record by the build and the tests (gitignored)
      requirements.txt      # what pip_prebundle contains besides the lib
    amt/dtp/ise/            # the extension's own code
    pip_prebundle/          # the lib and paho-mqtt, installed by the build; the lib linked from iss/src by dev (gitignored)
    coprocessor/            # the coprocessor and lib wheels with the install scripts and, in a platform zip, site-<os>-<arch>/ (gitignored; a link to iscp/ in development)
    docs/                   # the built documentation site (gitignored)
    THIRD-PARTY-NOTICES.md  # generated by the build from ise/THIRD-PARTY-NOTICES.md, notices-extra.toml and the bundles (gitignored)
  launch.py                 # copied into each site-<os>-<arch>/: starts the coprocessor on Isaac Sim's interpreter
  notices-extra.toml        # the native libraries inside the bundled wheels and their attributions, for the notices
  build/wheels/<os>-<arch>/ # the downloaded wheels of each bundle (gitignored; kept by clean, removed by distclean)
  isaac-sim -> …            # a symlink to the local Isaac Sim install (gitignored, per checkout)
  .vscode/
    settings.template.json  # our editor settings; settings.json is generated from it by dev (gitignored)
```

## One version

The version of everything in the repository is the `version` field of
`ise/exts/amt.dtp.ise/config/extension.toml`. The build stamps it into the wheels' metadata and the artifact
names; at runtime the lib and the coprocessor read it from their package metadata and the extension from its own
`extension.toml` (`amt.dtp.ise.__version__`). No tracked source file carries a version to edit, and the build writes
none. When a package isn't installed (the lib linked into `pip_prebundle` for development), it reports
`0.0.0+unknown`. Bumping that one field is how a release is cut; see [Build and Release](04-Build-and-Release.md).

## The Isaac Sim environment record

The service is developed and tested against one Isaac Sim version, and several of its pins exist only to match what
that Isaac Sim bundles (its Python, its OpenUSD, and the packages the lib uses from it: click, numpy, pydantic,
requests). That version is recorded in one machine-readable place, `ise/exts/amt.dtp.ise/config/isaac-sim.toml`,
generated from the installed Isaac Sim behind the `isaac-sim` symlink by `make isaac-record` (Linux, or WSL on
Windows) or `ise\isaac-record.bat` (Windows, with Isaac Sim's own Python), never typed. `make dev` / `dev.bat` only
*compare* your Isaac Sim with the committed record and print the diff, so a developer with another Isaac Sim can't
change the record by accident. Everything else reads the record: the tests check the lib's ranges, its `usd-core` pin
and the coprocessor's pins against it, and install the test environments with a pip constraints file rendered from
it; the container's base image comes from it; this site renders it on the Install page; the extension ships it in
`config/` and warns at start when it is running in a different Isaac Sim version or on a platform the extension does
not ship for. Committing a changed record is the decision to support a new Isaac Sim version
([Upgrading Isaac Sim](06-Upgrading-Isaac-Sim.md)). Nothing in the record is written by hand: it carries no
per-platform tested status, since which platforms a release's Tier 3 run covered is said in its release notes
([Contributing](05-Contributing.md#before-a-pr)).

## Setting up for development

1. Clone the repository.
2. Create the `ise/isaac-sim` symlink to your Isaac Sim install (Linux: `ln -s <path> ise/isaac-sim`;
   Windows, in an administrator or developer-mode shell: `mklink /D ise\isaac-sim <path>`). Everything that
   needs the install (the record, VS Code paths, running Isaac Sim with the extension) finds it there.
3. Run `make dev` (Linux, or WSL on Windows) or `dev.bat` (Windows) at the root. It refuses to run without the
   symlink, and sets up every subproject: per-OS virtual environments with editable installs for the lib and the
   coprocessor and one for the docs (`venv-linux/` or `venv-windows/`, kept by `clean`, removed by `distclean`), the
   extension's `pip_prebundle` with the lib linked in and the coprocessor linked for live editing, the generated VS
   Code settings, and a diff of the environment record if your Isaac Sim differs from the recorded one. Run it again
   whenever you like: it refreshes everything and fails on nothing. Each subproject's own `make dev` / `dev.bat` does
   its part alone (the docs' is `make venv` / `venv.bat`; `make dev` / `dev.bat` there serves the site).
4. In Isaac Sim, add `ise/exts` as an extension search path (Window › Extensions › settings) and enable
   `amt.dtp.ise` from the Third Party tab, with autoload.

`clean.bat` and `distclean.bat` at the root match `make clean` and `make distclean`.

### VS Code

Isaac Sim ships its own `.vscode/settings.json` with the import paths of every extension it contains. `make dev` /
`dev.bat` generate `ise/.vscode/settings.json` from it (each path prefixed with `isaac-sim/` and kept only when the
folder exists in your install, our own paths and settings merged in from the tracked `settings.template.json`, the
interpreter and its library folders set for the install's OS), so a new Isaac Sim version needs nothing but
re-running `dev`; `dev` prints how many of Isaac Sim's paths it kept. Add project-specific settings to the template,
not to the generated file; `make check` warns when the generated file is missing or out of date, and `distclean`
removes it.

Open `ise/` alone, or open `.vscode/DTP-Isaac-Sim-Service.code-workspace` to see every subproject in one window;
each subproject's settings apply either way, because Pylance's `python.analysis` settings are folder-scoped. `iss/`
and `iscp/` commit a small `.vscode/settings.json` that names `venv-linux` and `venv-windows` as environment search
paths for the Python Environments extension (its default search finds only folders named `.venv`); no interpreter
path is pinned, so pick the venv for your OS once if VS Code doesn't offer it by itself.

### Running the coprocessor by itself

From a platform zip, the extension launches the coprocessor on Isaac Sim's own Python interpreter, from the packages
shipped inside the extension; nothing is installed on first start. From the unbundled zip, the coprocessor installs
its own environment on first start instead (minutes, and it needs network access). In development the extension
launches the coprocessor from `iscp/`'s virtual environment, so you can edit it live. To work on the
coprocessor in a second VS Code window, disable the automatic launch in the extension's settings and start it
yourself (`iscp/run.bat` or `make -C iscp run`).
