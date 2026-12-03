---
title: 'Dev environment and commands'
audience: agent
---

# Dev environment and commands

Portable setup and commands for working on this repo, for every collaborator. All paths are
**repo-relative** or built from documented variables; machine-specific paths belong in each person's
local settings or Claude memory, not here. Verify against the makefiles and scripts; may lag.

## Isaac Sim

- **`ise/isaac-sim`** is a (gitignored) symlink to the local Isaac Sim installation. It is the
  portable anchor for everything below: create it once per checkout.
  - Windows: `mklink /D ise\isaac-sim <install dir>` (needs an administrator prompt or Developer Mode; without
    the privilege, Windows error 1314. `mklink /J` makes a junction, which needs no privilege and works the same here.)
  - Linux: `ln -s <install dir> ise/isaac-sim`
- **Isaac Sim loads the extension from its own search path, not from the checkout you're in.** The folder is in the
  Extension Manager's settings (saved as `exts/userFolders` in Isaac Sim's per-user `user.config.json`); point it at
  this checkout's `ise/exts`. Seen 2026-10-28: after the repository moved, Isaac Sim kept starting the old
  checkout's copy until the folder was changed (the Kit log's `registered (path: …)` line shows which copy loaded).
- **Disabling and re-enabling the extension doesn't reload its submodules.** Kit re-imports only
  `amt.dtp.ise.extension`; `service/`, `ui/` and the rest stay as first imported (seen 2026-10-28: the log shows
  `reloading python module: amt.dtp.ise.extension` only, and the edited module's `.pyc` wasn't rewritten). After
  editing anything else, restart Isaac Sim.
- **The autoload entry names the version** (`exts/enabled` in `user.config.json`, e.g. `amt.dtp.ise-0.1.0-alpha.2`).
  It is an exact id: the Extension Manager (`extscache/omni.kit.window.extensions-*/omni/kit/window/extensions/
  ext_controller.py`, `toggle_autoload`) keeps full ids in `/persistent/app/exts/enabled` and, when autoload is
  switched on for one version, discards the ids of that extension's other versions (V, read 2026-11-04). After a
  version bump, enable the new version once in the Extension Manager and set Autoload on it again.
- **Several versions of the extension side by side** (ADR-0044, 2026-11-04). Kit discovers any subfolder of a
  search folder that holds an `extension.toml`, takes the version from that file and ignores one in the folder name
  ("Can also be part of folder name, but ignored there": [Kit manual, Extensions in-depth](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/latest/guide/extensions_advanced.html), "Extension Id"
  and "Extension Discovery"), and names the extension `<name>-<version>`; the Python side of that split is
  `kit/kernel/py/omni/ext/_impl/__init__.py`, `get_extension_name`: the first `-` followed by a digit ends the
  name, so `amt.dtp.ise-0.1.0-alpha.4` is name `amt.dtp.ise`, version `0.1.0-alpha.4` (the discovery itself is the
  C++ `omni.ext` plugin, not read ❓). Isaac Sim's own `extscache/` is laid out that way
  (`omni.kit.window.extensions-1.7.0+187cf21b/`), which is why the release zips unpack to `amt.dtp.ise-<version>/`
  and can coexist in one `exts/`. **One version is enabled at a time:** the Manager's toggle switches any other
  enabled version off first (`ext_components.py`), and its info page says solving fails on the conflict while
  another version is enabled (`ext_info_widget.py`); its `Version` menu lists the installed versions newest first,
  with an `UPDATE` button when the enabled one is older. **`--enable amt.dtp.ise` with several versions on the
  path:** the manual says the resolver takes the latest compatible version and orders pre-releases after stable
  ones (which one it takes among our pre-releases was not run ❓); `--enable amt.dtp.ise-<version>` pins one, and
  is what to use when the checkout's `ise/exts` and an unzipped release are both on the search path. Costs: each
  installed version carries its own bundle (about 250 MB unpacked); two versions must never run together (the
  ports are fixed; the Manager prevents it); autoload has to be set again after an upgrade.
  - **The versioned folder is discovered (V, Tier 3 on Windows, 2026-11-09):** `ise\isaac-test.bat` on the built
    `windows-x86_64` zip unzipped it to `ise/build/isaac-test/exts/amt.dtp.ise-0.1.0-alpha.4/` and ran Kit with
    `--ext-folder ise/build/isaac-test/exts --enable amt.dtp.ise`; Kit's log shows `Searching for extensions in:
    '<out>/exts' (path type: 0)` and `[ext: amt.dtp.ise-0.1.0-alpha.4] registered (path: <out>/exts/amt.dtp.ise-0.1.0-alpha.4)`,
    then `Processing exts enabling request: 'amt.dtp.ise,isaacsim.exp.full-6.2.0'`; all 11 checks passed (the
    coprocessor from the bundle in 5.1 s). Kit's Python side agrees: `get_extension_name_and_version` from
    `kit/kernel/py/omni/ext/_impl/__init__.py`, run in Isaac's own interpreter, gives `('amt.dtp.ise',
    '0.1.0-alpha.4')` for `amt.dtp.ise-0.1.0-alpha.4` (the name ends at the first `-` followed by a digit; the dot
    in the pre-release tag is fine), and the Kit manual says the folder name "may also" carry the version "but that
    is not 'the ground truth'" ([Extensions in-depth](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/latest/guide/extensions_advanced.html),
    "Extension Discovery"; the id's version is "Defined in `extension.toml`. Can also be part of folder name, but
    ignored there"). Nothing requires the folder's version to equal `extension.toml`'s; ours do by construction.
  - **The install's `exts/` is scanned.** The app's `[settings.app.exts.folders]` (`apps/isaacsim.exp.full.kit`,
    inherited by `isaacsim.exp.base.kit`) appends `${app}`, `${app}/../exts`, `${app}/../extscache`,
    `${app}/../extsUser` and `${app}/../extsDeprecated`, and Kit's log lists every folder it searches at start:
    `<install>/exts`, `extscache`, `extsUser`, `extsDeprecated`, `apps`, `kit/exts`, `kit/extscore`,
    `kit/extsphysics`, `kit/apps`, the user's `Documents/Kit/shared/exts` and `Documents/Kit/apps/Isaac-Sim Full/exts`
    (all `path type: 0`, a plain collection), the per-user `exts/3` cache (type 4) and the `.kit` file itself (type
    1). NVIDIA's own extensions register from `<install>/exts/<name>` (unversioned folders) the same way. So an
    unzipped release in `exts/` is found: `extsUser/` is not required (it is just another collection; NVIDIA's
    [Adding and Updating Extensions](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/utilities/updating_extensions.html)
    guide names no folder, only the Manager's settings for adding a path).
  - **Confirmed by the user in the GUI (2026-11-09):** a platform zip extracted into the install's `exts/` as
    `amt.dtp.ise-<version>/` is listed by the Extension Manager and loads. **Why it can seem hidden at first:** the Manager
    (`omni.kit.window.extensions` 1.7.0) opens with the search `@feature` (its `extension.toml`,
    `default_search_words = ['@feature']`), and that filter keeps an item only when it is featured or under the
    `THIRD PARTY` tab (`exts_list_widget.py`, `searches["@feature"]`: `item.feature or item.ext_source ==
    ExtSource.THIRD_PARTY`). An extension in a collection folder is `ExtAuthorGroup.NVIDIA` unless its config says
    `trusted = false` or `exchange` (`common.py`), and becomes `USER` (hence `THIRD PARTY`) only when its search
    path was added by the user in the Manager's settings (`isUser`, path type `COLLECTION_USER` = 3,
    `exts_properties_paths.py`) or it sits under `Documents/Kit`. Ours sets neither flag and `exts/` is type 0, so
    the versioned folder lands under the `NVIDIA` tab, hidden by the default search until it is cleared: the
    Install page's "clear `@feature`" step, now also said in its side-by-side note. (Alternative: `feature = true`
    under `[package]` would show it under `@feature`; not done, it is NVIDIA's curation flag.) **What the user can
    check in the GUI:** open `Window > Extensions`, clear the search, type `amt.dtp.ise`, and look under the
    `NVIDIA` tab for `AMT DTP Isaac Sim Service (ISS)` with the `Version` menu listing every folder in `exts/`; if
    it is still missing, `Settings` (the menu beside the search) > `Extension Search Paths` shows which folders
    this install scans, and Kit's log (`Searching for extensions in:` / `registered (path:`) says what it found.
- **Isaac Sim's Python:** `ise/isaac-sim/python.bat` (Windows) or `ise/isaac-sim/python.sh`
  (Linux) sets up the environment. The raw interpreter is `ise/isaac-sim/kit/python/python.exe`,
  which needs `PYTHONPATH` for bundled packages.
- **Bundled packages,** for offline scripts and probes with the raw interpreter (versions in the folder
  names vary by Isaac Sim version, so use globs):

  | Package | Location |
  |---|---|
  | USD (`pxr`) | `ise/isaac-sim/extscache/omni.usd.libs-*`; add it to `sys.path` and, on Windows, its `bin` folder to `os.add_dll_directory` |
  | fastapi, pydantic, numpy, uvicorn | `ise/isaac-sim/extscache/omni.kit.pip_archive-*/pip_prebundle` |
  | requests | `ise/isaac-sim/extscache/omni.services.pip_archive-*/pip_prebundle` (what the running app imports; `exts/omni.pip.cloud/pip_prebundle` has an older copy) |
  | cuMotion | `ise/isaac-sim/exts/isaacsim.robot_motion.cumotion/pip_prebundle` (also `os.add_dll_directory` it on Windows) |
  | PyYAML (for the cuMotion solver) | `ise/isaac-sim/exts/omni.pip.compute/pip_prebundle` |
  | NVIDIA Warp | `ise/isaac-sim/extscache/omni.warp.core-*` |

- **What the installed Isaac Sim bundles is the environment record** (`ise/exts/amt.dtp.ise/config/isaac-sim.toml`,
  section below): Isaac Sim 6.2.0, Python 3.12, OpenUSD 25.11, click 8.3.3, numpy 2.3.1, pydantic 2.11.10 (all from
  `omni.kit.pip_archive`), requests 2.33.0 (from `omni.services.pip_archive`, which the running app puts on `sys.path`
  before `omni.pip.cloud`'s 2.32.3: Kit appends each extension's module path as it starts, V `_internal.py`, and the
  2026-11-02 Kit log shows that order). Not in the record (the lib doesn't depend on them), read 2026-11-03 from the
  same folders: fastapi 0.139.2, uvicorn 0.29.0; cuMotion and Warp per `Reference/robots.md`.
- **Isaac assets** (6.0) are in a public S3 bucket:
  `https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/`
  (listable with `?list-type=2&prefix=`).

## Development layout

Phase 3 of the build spec (`Specs/repository-and-build.md`; ADR-0031 to ADR-0035; 2026-11-03) renamed the subproject
folders (`lib/` → `iss/`, `coprocessor/` → `iscp/`, `extension/` → `ise/`), made the lib a dependency instead of a
copied subtree, renamed its package to `amt.dtp.iss` (organized by domain) and moved the version into package metadata.

- `iss/` is the lib, `amt-dtp-iss`, import package `amt.dtp.iss`: pure Python, no Isaac Sim dependency, testable
  anywhere. Modules by domain: `models` (`configuration`, `workpiece`, `geometry`, re-exported by the package; the private `_editing`), `control` (unchanged layout: `host`, `component`,
  `codegen`, `core`, `segment`, `robot`, `motion`, `transducer.models`), `client` (`management`, `coprocessor`),
  `packaging` (`environment`, `validation`, `cleanup`, `asset`), `geometry`, `devices`, `logging`. The old
  `amt.dtp.ise.lib.*` names map onto them as pure moves: `apiclient` → `client.management`, `coprocessorclient` →
  `client.coprocessor`, `environment` / `validation` / `asset` → `packaging.*`, `package_cleanup` →
  `packaging.cleanup`, `model_editing` → `models._editing`; everything else kept its name under `amt.dtp.iss`.
  Every consumer (the extension, the coprocessor, tests, generated clients, behavior scripts) imports it absolutely
  (`from amt.dtp.iss.control.segment.server import SegmentApi`).
- **`amt` and `amt.dtp` are PEP 420 namespace packages:** neither the lib nor the coprocessor ships `amt/__init__.py`
  or `amt/dtp/__init__.py` (`namespaces = true` in both pyprojects; `tests/test_namespace.py` in each opens the built
  wheel and the installed RECORD). That is what lets the extension folder provide `amt.dtp.ise` while `pip_prebundle`
  provides `amt.dtp.iss`, and both wheels share one venv.
- **The lib in the extension** (`ise/exts/amt.dtp.ise/pip_prebundle/`, gitignored): a build installs the lib wheel
  there with `pip install --no-deps --target` (next to `paho-mqtt` from `config/requirements.txt`), `.dist-info`
  included, so `importlib.metadata.version("amt-dtp-iss")` works in Isaac; `make dev` / `dev.bat` in `ise/` link
  the source package instead, `pip_prebundle/amt/dtp/iss` → `../../../../../../iss/src/amt/dtp/iss` (a relative symlink;
  a junction on Windows), so edits to the lib are live. The link has no `.dist-info`, so in dev mode
  `amt.dtp.iss.__version__` is `0.0.0+unknown`. **Seen in Isaac Sim (Tier 3, 2026-11-03, built state):** the
  namespace merge works (`amt.dtp.iss` imports from `pip_prebundle/`, the extension's own `amt/dtp/ise` beside it),
  **but `amt.dtp.iss.__version__` is `0.0.0+unknown` inside Kit even with the `.dist-info` there** (the Tier 3
  check `lib` fails on it). Cause (V, read in Kit 110.4's `omni/ext/_impl/fast_importer.py`): Kit's *fast importer*,
  on by default, takes the extensions' Python paths, `pip_prebundle` included, **out of `sys.path`** and serves
  them from its own `sys.meta_path` finder; that finder's `find_distributions` looks the requested *distribution*
  name up as a *module* name and globs `<name>-*.dist-info` two folders above that module, so `amt-dtp-iss` (module
  `amt.dtp.iss`) is never found, and the stdlib finder no longer sees the folder either, so
  `importlib.metadata.version("amt-dtp-iss")` raises `PackageNotFoundError`. Offline, with `pip_prebundle` on
  `sys.path`, the same call returns `0.1.0a4` (probe, Isaac's interpreter). A conflict between V2 (version from
  metadata) and Kit's importer, not a limit: the fix is in the lib's `__init__.py`, reading the `.dist-info` next
  to the package explicitly when the lookup fails (`importlib.metadata.Distribution.at(…)` /
  `distributions(path=[…])`); not done in phase 8 (out of its scope; the user decides). Until then the extension's
  own version (`__version__.py`, from Kit's extension manager) and the coprocessor's are right; only the lib's
  attribute inside Kit is unknown.
- **The lib in the coprocessor:** a declared dependency, `amt-dtp-iss==<version>` (pinned by `iscp/setup.py`, which
  provides the dynamic `dependencies`; the rest of the metadata is static in `pyproject.toml`). `make -C iscp dev` /
  `iscp/dev.bat` install `-e ../iss -e .[dev]`; the test venv installs the lib wheel from `../iss/dist/` (so
  `make -C iscp test` needs a prior root `make`); the extension's build copies the lib wheel next to the coprocessor
  wheel, and `install.sh` / `install.bat` install the coprocessor wheel with `--find-links .`, which resolves the pin
  from the wheel beside it. `iscp/tests/test_boundary.py` enforces C5 (ADR-0032): the coprocessor imports from the lib
  only `geometry`, `models`, `client` and `logging`, and nothing from Isaac Sim.
- **Old clones:** the former lib copies and links (`iscp/src/amt/dtp/iscp/lib`, `ise/exts/amt.dtp.ise/amt/dtp/ise/lib`)
  are removed by `make clean` / `clean.bat` (transitional lines, drop once no clone has them). The per-OS venvs moved
  with their folders but record absolute paths (`pyvenv.cfg`, script shebangs), so after the rename they are broken:
  `make distclean` (or `distclean.bat`) in `iss/` and `iscp/`, then `make dev` / `dev.bat`, recreates them (seen
  2026-11-03: `iss/venv-linux/bin/pip: not found` right after the rename).
- **Venvs are named per OS** (ADR-0029): `venv-linux/` (makefiles, WSL, CI) and `venv-windows/` (`.bat` scripts);
  test venvs `venv-linux-test/` and `venv-windows-test/` (ignored by the root `.gitignore`). Both platforms can be set
  up in one checkout without touching each other's venvs. The subproject `.gitignore` files and the makefiles'
  `distclean` (make or `.bat`) still cover the pre-ADR names (`venv/`, `venv-test/`) for older clones.
- **The coprocessor in the extension** (`exts/amt.dtp.ise/coprocessor/`, launched by `coprocessor/app.py`;
  `CoProcessorApplication._command_line` picks the source in this order and `start()` logs which one, "Starting the
  coprocessor from the …", with the full command; phase 5, ADR-0037):
  - **Dev mode** (a link to the repo's `iscp/`, detected by `src/amt/dtp/iscp/coprocessor.py` being there):
    runs `python -m amt.dtp.iscp.coprocessor` (the editable install) from the per-OS venv that `iscp/dev.bat` or
    `make -C iscp dev` set up; a missing venv raises an error naming the script to run.
  - **The bundle** (a platform zip: `coprocessor/site-<os>-<arch>/` for `isaac_record.running_platform()` exists, with
    the launcher the build copied in from `ise/launch.py`): runs `<kit/python> -I -S <site>/launch.py --port <n>` on
    **Isaac Sim's own interpreter**. The interpreter is `sys.prefix` + `python.exe` (Windows) or `bin/python3` (Linux),
    the way Kit's own `omni.kit.pipapi` runs pip (V, read from its source in 6.2: `sys.prefix` is `kit/python` inside
    Kit); the `carb.tokens` token `${python}` (seen resolving to the same file in a Kit log's token dump) and
    `sys.executable` are the fallbacks (`app.isaac_interpreter()`). `launch.py` inserts its own folder at
    `sys.path[0]` (isolated mode leaves the script's folder off the path) and calls `amt.dtp.iscp.coprocessor.run`,
    so `--port` reaches the same argument parser as the console script. **Run inside Kit (Tier 3, Windows,
    2026-11-03):** the log line "Starting the coprocessor from the bundle site-windows-x86_64 on Isaac Sim's
    interpreter: <kit/python/python.exe> -I -S <site>/launch.py --port 8013", then "Coprocessor version 0.1.0a4
    (matches the extension)" 5.1 s later (the 5 × 1 s wait in `start()` plus the request), inside the 10 s budget of
    spec §14 check 6. Probed before that outside Kit with the same interpreter from the built zip; the Linux and
    aarch64 bundles are still built, not yet run on Linux or aarch64 hardware.
  - **The first-start install** (the unbundled zip, or a platform zip whose bundle folder was deleted; ADR-0030, now
    the fallback): the coprocessor and lib wheels plus `install.bat` / `install.sh` / `run.*` (copied from
    `iscp/install/`, in every zip): runs the `amt-dtp-iscp` console script (`venv-windows/Scripts/amt-dtp-iscp.exe` or
    `venv-linux/bin/amt-dtp-iscp`). If the venv's Python or the console script is missing, `app.py` runs the installer
    first (it reuses an existing venv, so it also repairs a partial install). The install takes ~2 minutes, needs a
    system Python and network access, and runs synchronously during the coprocessor service's start-up
    (`CoProcessorService._service_start`), so Isaac Sim is unresponsive meanwhile; so does `start()`'s 5 s wait, on
    every path. Known and accepted for now; moving both off the main loop is a follow-up.
    **Code review of the Linux path (2026-11-09, no Linux Isaac to run it on):** `_command_line` calls
    `_install_if_needed(install.sh, [venv-linux/bin/python, venv-linux/bin/amt-dtp-iscp])` when either is missing,
    which runs the installer synchronously and then launches `venv-linux/bin/amt-dtp-iscp --port <n>` from the
    venv (the console script; `run.sh` is not used). Findings and fixes: (1) `install.sh` is tracked **without the
    mode bit** (`git ls-files -s` shows `100644`; `run.sh` too); the zips built here carry `-rwxrwxrwx` only because
    WSL's `/mnt/c` (drvfs) reports every file as 0777 (`unzip -Z -l` V), while a zip built from a Linux checkout
    (CI) would unpack it 0644 and `subprocess.run([installer_path])` would fail with `EACCES`. The installer is now
    run as `bash install.sh no_pause` on Linux (Windows keeps `install.bat no_pause`, which `CreateProcess` hands to
    `cmd`), so the mode bit cannot matter; setting it in git (`git update-index --chmod=+x iscp/install/*.sh`) is
    an open maintainer decision. (2) The installer was run with Kit's full environment and no `cwd`; it now gets the same
    scrubbed environment as the coprocessor (`_child_environment()`: `LD_LIBRARY_PATH`, `PYTHONHOME`, `PYTHONPATH`,
    `PYTHONEXECUTABLE`, `LD_PRELOAD` removed; `PATH` kept) and its own folder as `cwd` (both scripts `cd` there
    anyway), and the command is logged. (3) `install.sh` uses `python3` **from `PATH`** (the system Python, never
    Isaac's: nothing puts `kit/python` on `PATH`, V for `isaac-sim.bat`, ❓ for the Linux launcher) to create the
    venv, and `pip install --find-links . amt_dtp_iscp-*.whl` resolves our two wheels locally and **everything else
    from PyPI** (network needed; minutes). The venv's Python is therefore the system one: pip picks wheels for it,
    so Isaac's cp312 is irrelevant on this path, but both packages declare `requires-python >= 3.11`, so a system
    Python 3.10 (Ubuntu 22.04) refuses them; 24.04 (3.12) is fine. The container is unaffected: it installs the
    `linux-x86_64` platform zip, whose bundle runs on Isaac's interpreter (its apt `python3` serves only the
    fallback). (4) `install.bat` additionally builds `manifold3d` with a cmake flag before the wheel; `install.sh`
    does not (a Windows-only workaround, V in the comment).
  - On every path the child's environment loses `LD_LIBRARY_PATH`, `PYTHONHOME`, `PYTHONPATH`, `PYTHONEXECUTABLE`
    and `LD_PRELOAD` (Kit's values would pull its environment into the child; before phase 5 only the Linux branch
    did this). ❓ Whether Isaac's Linux `kit/python/bin/python3` finds its own `libpython` without `LD_LIBRARY_PATH`
    (an RPATH) is unverified here (no Linux install): if the Linux bundle fails to start with a loader error, that is
    the first thing to check. The setting that disables the launch (`autostart_coprocessor`) is unchanged.
  - **Version check (spec V3, ADR-0035):** after `start()`, `CoProcessorService._log_version` reads
    `GET /api/application/version` (`CoProcessorApplication.version()`, a 2 s timeout) and logs it; a mismatch with
    the extension's version (compared in PEP 440 form, `__version__.same_version`) is a warning, never a refusal: in a
    built zip the two are equal by construction, so a mismatch means a dev setup running another checkout's coprocessor.
  - The experimental `build-prebuilt-venv.bat` / `package-prebuilt-venv` tooling (ADR-0030) was deleted in phase 5:
    the bundle is what it was reaching for.
  - VS Code (`iscp/.vscode/`): `launch.json` runs `amt.dtp.iscp.coprocessor` and picks the interpreter per OS (`windows` / `linux` blocks, VS Code's
    platform-specific properties, V 2026-10-28); `settings.json` names `venv-linux` only as the default interpreter (it
    takes one path), so pick `venv-windows` once on Windows; since phase 6 it also lists both venv folders as
    environment search paths ("Development setup" below).

## Lib/extension boundary: audit of 2026-11-03

The rule (spec §5.2 E1, ADR-0031): a module belongs in the extension iff it imports `omni`, `isaacsim`, `pxr`, `carb`
or `warp` (directly, or through an extension module that does) or must run on Kit's loop (`run_coro_on_isaac_loop`,
Kit callbacks, settings, the extension manager, `omni.ui`); otherwise it belongs in the lib. Phase 7 of the build
spec audited every module of `ise/exts/amt.dtp.ise/amt/dtp/ise/` (46 files) against it, and the lib the other way.
Method (V): an `ast` walk of every module for Isaac imports at module level and inside functions, its extension and
lib imports, and the loop markers; then each module without a module-level Isaac import was read; consumers were
found by `grep` over this repository and, read-only, over the testbeds repository's behavior scripts.

**Outcome: nothing moved.** 36 modules import Isaac at module level. Seven import it only inside functions and are
extension-bound anyway: `__version__` and `isaac_record` read Kit's extension manager or version API when inside Kit
and otherwise `config/extension.toml` / `config/isaac-sim.toml` next to the extension; `coprocessor/app.py`
(`carb.tokens` since phase 5, and `psutil`, an Isaac-bundled package the lib doesn't depend on) launches the
coprocessor from the folder beside the extension; `robot/kinematics.py` wraps cuMotion (`isaacsim.robot_motion`),
and `robot/endeffector.py`, `robot/planning.py`, `service/kinematics.py` build on it. The three package markers
(`__init__.py`, `robot/__init__.py`, `ui/__init__.py`) and `service/management.py` import Isaac modules indirectly. That
leaves three pure-Python modules, none of which moved:

| Module | What it is | Verdict | Why it stays |
|---|---|---|---|
| `service/core.py` | `Service`, the abstract start/stop interface of the extension's services (`service_initialize(ext_id)`, `service_start`, `service_stop`), called by `AmtDtpExtension.on_startup` / `on_shutdown` on Kit's loop | stays (borderline) | the extension's lifecycle frame: keyed by the Kit extension id, every implementation (10 services) is Isaac-bound, no consumer outside the extension, and no lib domain fits it (spec L2). Moving it would publish an extension-only abstraction in the lib's API; cheap to overrule (11 import lines, no testbeds) |
| `iiot/mtconnect.py` | `MtConnectClient`, `MtConnectClientConfiguration`: the MTConnect adapter (stdlib HTTP + XML, pydantic, the lib's transducer models and logging; its own `mtconnect-client` thread, nothing on Kit's loop) | stayed for now; **moved 2026-11-10** (below) | E1 says lib. Left in place because the testbeds' behavior scripts import it as `amt.dtp.ise.iiot.mtconnect` (2 scripts), and the lib has no domain for it yet (L2 lists none for IIoT adapters): a domain name and the testbeds update are the user's call |
| `iiot/core.py` | `Channel` / `ChannelCollection`, `MqttChannel`, `MqttGateway`, `MqttConfig`: the MQTT adapter on `paho.mqtt.client` | stayed for now; **moved 2026-11-10** (below) | E1 says lib, but `paho-mqtt` is a `pip_prebundle` package of the extension (`config/requirements.txt`), not a lib dependency: moving it needs a dependency decision (a hard dependency or an `mqtt` extra; AGENTS.md "ask first"), the same domain decision, and the testbeds' 8 scripts import it as `amt.dtp.ise.iiot.core` |

Neither IIoT module is imported anywhere in this repository (extension, lib, coprocessor, docs): their only consumers
are behavior scripts in the testbeds repository. When they move, the move is pure (contents unchanged, two import
lines in the testbeds per module) plus an import test under `iss/tests/`.

**The lib the other way:** no module-level Isaac import (`iss/tests/test_namespace.py`
`test_lib_imports_nothing_from_isaac_sim_at_module_level` enforces it), and the only in-function uses are the two
accepted optional ones, `control/transducer/models/pose.py` (`Gf` for `Quaternion`) and `packaging/validation.py`
(`load_pxr`); nothing in the lib must run on Kit's loop (`ApiHost` captures whichever loop calls `start()`). No
`ApiHost` subclass moved, so `threading-model.md` is unchanged. The full per-module table (46 rows, with each
module's Isaac imports, extension and lib imports and testbeds consumers) is in the local build plan
(Scratch); the spec's E2 carries the as-built summary.

### The refactor of 2026-11-10 (plan 10, phases A–C; ADR-0048)

The Isaac-free code moved to the lib, where it is tested; the services (`service/*`, including `service/core.py`)
stay in the extension. The plan is the local plan 10 (Scratch); nothing in the testbeds repository is changed yet
(its phase D). What moved, each with its tests under
`iss/tests/` (V: the lib suite, 424 passed, 8 skipped; the offline extension harness, 25 of 25, both 2026-11-10):

- **Pure moves (A):** `iiot/mtconnect.py` -> `amt.dtp.iss.iiot.mtconnect`, as it was; `iiot/core.py` ->
  `amt.dtp.iss.iiot.mqtt`, with three bugs fixed on the way (`ChannelCollection.get` and `.remove` raised on every
  call, `MqttGateway.is_connected` returned a bound method) and the connect callback on paho 2.x's version-2 API
  (the 1.x signature warns as deprecated, V). `paho-mqtt>=2.1,<3` is a dependency of the lib (EPL-2.0 OR
  BSD-3-Clause, `check-licenses.py` OK, 2026-11-10); the extension keeps shipping it in `pip_prebundle`, so the
  record's `[bundled]` is unchanged (`test_isaac_record.py` derives the set). The extension has no `iiot/` and no
  re-export: the testbeds' behavior scripts change `amt.dtp.ise.iiot.core` -> `amt.dtp.iss.iiot.mqtt` and
  `amt.dtp.ise.iiot.mtconnect` -> `amt.dtp.iss.iiot.mtconnect` in D. The import-linter contract forbids the
  coprocessor the new domains (`iiot`, `coprocessor`); `iscp/tests/test_boundary.py`'s allow-list already did.
- **The launcher (B):** `CoProcessorApplication`'s launch paths and supervision -> `amt.dtp.iss.coprocessor._launcher`
  `CoProcessorLauncher(application_folder, platform, interpreter, terminate_port=None, startup_wait=5.0)`: the
  folder, the record platform name (it selects the venv layout and the bundle folder, so the Linux layout is tested
  on Windows), a callable for the host's interpreter (called only when a bundle is present) and an optional
  port-terminator are injected. The extension's `coprocessor/app.py` is the subclass `CoProcessorApplication()`
  that supplies the folder beside the extension, `running_platform()`, `isaac_interpreter()` (`carb.tokens`) and,
  on Windows only, `terminate_by_port` on `psutil` (so `psutil` is still not a lib dependency, Q6). The lib tests
  run the three launch paths and the installer on fake folder layouts, the scrubbed environment, and the supervision
  on a fake `Popen` (an early exit raises with the process's stderr; a process ignoring `terminate` is killed).
- **Script loading (C):** `BehaviorModel` -> `amt.dtp.iss.packaging.scripts`, `ModuleLoader` -> the private `amt.dtp.iss.packaging._loader` (split 2026-11-10, ADR-0049). `ModuleLoader.load`
  takes the path alone (its other two arguments were unused), `get_modified_modules` returns paths (`[]` when
  none), a module that fails to execute is unregistered again, `package_name` / `module_name` moved there from
  `BehaviorScriptLoader`; the USD keys (`amt:dtp:behavior:data`, `amt:dtp:behavior:config`) are `BehaviorModel`'s
  class attributes, and `scripting.CONFIG_CUSTOM_DATA_KEY` reads the latter. Tests: a standalone script, relative
  imports across the package hierarchy (the testbeds' `assets/mill` -> `assets/_global` case), same-named scripts
  in two folders, reload after an edit (a helper module's edit included), a stale `.pyc`, a `SyntaxError`, a
  script that raises.
- **The transducer interfaces and the declarative layer (C):** -> `amt.dtp.iss.control.transducer.declarations`:
  `TransducerBase` (name, `model_prefix` with the abstract `default_model_prefix`, the dynamic models, the optional
  configuration), `SensorBase` / `ActuatorBase` (the abstract read/write members), `transducer()` / `ref()` /
  `asset()` and their records (`TransducerDeclaration`, `TransducerRef`, `AssetPath`, public now), and
  `DeclarativeComponentBase(AutomationComponentBase)` (`__init_subclass__` collects the declarations and the
  `name` / `description` / `version` class attributes and docstring; `declarations()`, `declaring_file()`,
  `declared_transducer_types()` returning the classes and the problems, `declared_arguments()` resolving refs and
  assets). The extension's `transducer/core.py` keeps `_resolve_prim`, `Transducer(TransducerBase)` with the prim,
  `Sensor(Transducer, SensorBase[T])`, `Actuator(Transducer, ActuatorBase[T])` (every transducer subclass is
  unchanged) and `AutomationComponent(DeclarativeComponentBase)`, which resolves the prim paths and constructs the
  transducers; it re-exports `transducer`, `ref`, `asset`, so behavior scripts keep importing them from there.

**Stays, by the user's decision (2026-11-10):** the services (`service/*`, `service/core.py` included), to be
looked at after the review. Stays by the audit: `management/routers.py`, `profiling.py`, `isaac_record.py`, `robot/*`,
the UI, the entities, the prim-reading transducers, `coprocessor/client.py` (USD-bound), the workpiece converters
(scipy: a coprocessor question, not a lib one; plan 10 §5). Marginal and not moved: `WorkpieceCache`.

**The offline extension harness** (`working/harnesses/extension_harness.py`, local) was updated for the layout
(`ise/`, `amt.dtp.iss.*`, the lib's `iiot.mtconnect`, and its `amt` / `amt.dtp` namespace stubs now span the lib's
`iss/src`) and passes on Isaac's interpreter; how to run it is under "Tests" below.
- **The user's review (2026-11-10, after phases A–C):** `clients` -> `client`; the main API is the Management API
  (`client.management` / `ManagementClient`, the extension's `management/` / `ManagementApi` /
  `ManagementService`, the Tier 3 check `api-management`; ADR-0048 amended); `models/__init__.py` split into
  `configuration`, `workpiece` and `geometry` with the package re-exporting them (the docs' snippet includes point
  at the new files); the private-module convention (ADR-0049): `models._editing`, `packaging._loader`
  (`ModuleLoader`, split out of `scripts`, which keeps `BehaviorModel`), `coprocessor._launcher`; the
  coprocessor's boundary test and the import-linter contract forbid the private modules. Verified: the lib
  suite in the dev venv, the boundary test, both contracts, the strict developer docs build.
- **The IIoT transports (2026-11-10, ADR-0050; spec `transducers-and-transports.md` §4.5):** `control/segment/` (the servers)
  (`base`, `mqtt`, `kafka`, `modbus`, `registers`) with `tests/control/test_segment_servers.py` (fakes) and
  `test_segment_modbus.py` (pymodbus's own client against the in-process server on a free port). The `kafka` and
  `modbus` extras (`kafka-python` 3.0, `pymodbus` 3.16: pure Python, no dependencies, licenses checked with the
  script) are installed by `dev.bat` / `make dev` and by the test venvs (`test.bat` / `make test`), so the Modbus
  tests run rather than skip. The MQTT adapter (`iiot.mqtt`) was cleaned up the same day: `publish` (was
  `publish_synchronous`; the testbeds repository's scripts call `publish` since 2026-11-12), subscriptions to the
  input channels' topics only, a QoS,
  dict and pydantic-model payloads, `KeyError` / `ValueError` from the collection, disconnect before the loop stops.
- **The ROS 2 shim (2026-11-10, ADR-0051):** actuator owners in the component base and the engine (early and late
  checks, HTTP 409, `CommandRejected`), the private `control/_ros2.py` plan (names, topic map, the generated
  ros2_control parameter file) with `tests/control/test_ros2_plan.py` and `test_actuator_owners.py`, and the
  extension's `ros2.py` (`Ros2Bridge`), written against Isaac Sim 6.2's `isaacsim.ros2.bridge` / `.control` and the
  research repository's live demo but **not run inside Isaac Sim** (another agent held it): its module imports
  outside Isaac (no Isaac import at module level) and builds its plan on the fake cell; the first Tier 3 run with
  ROS 2 Jazzy over Zenoh is pending.

## Development setup (`make dev` / `dev.bat`)

Phase 6 of the build spec (`Specs/repository-and-build.md` §9 D1–D4; ADR-0041; 2026-11-03).

- **One command at the root:** `make dev` (Linux; WSL on Windows) or `dev.bat` (Windows). Both first require the
  `ise/isaac-sim` link (D2) and print the `ln -s` / `mklink` line without it, then run each subproject's own dev setup
  in dependency order: the lib (`make -C iss dev` / `iss\dev.bat`, new: `venv-linux` / `venv-windows` with
  `pip install -e .[dev]`, reinstalled when `pyproject.toml` changes), the coprocessor (`make -C iscp dev` /
  `iscp\dev.bat`, as before: `-e ../iss -e .[dev]`), the docs venv (`make -C docs venv` / `docs\venv.bat`, both new:
  the venv alone; `make -C docs dev` and `docs\dev.bat` still serve the site, the latter now calling `venv.bat` first),
  and the extension (`make -C ise dev` / `ise\dev.bat`: `clean`, `pip_prebundle` from `config/requirements.txt`, the
  lib link `pip_prebundle/amt/dtp/iss` and the `coprocessor` link, the VS Code settings, the record check).
  `ise/`'s `dev` no longer runs the coprocessor's `make dev` / `dev.bat` or the lib's `clean.bat` (spec R2: the root
  orchestrates; alone it sets up only the extension). **Idempotent** (V 2026-11-03, WSL and Windows): a second run
  reports "Nothing to be done" for the venvs, remakes the links after `clean`, rewrites an identical
  `settings.json`, and the record check prints "up to date". Root `clean.bat` / `distclean.bat` were added (`dist/`
  plus each subproject's script, like the makefile); `distclean` in `ise/` (make and `.bat`) also removes the
  generated `ise/.vscode/settings.json`.
- **The VS Code settings are generated** (D3): `.github/scripts/vscode-settings.py` (stdlib, Python 3.9+; reads
  JSON with comments) writes `ise/.vscode/settings.json` (gitignored, `ise/.gitignore`) from the tracked template
  `ise/.vscode/settings.template.json` and the installed Isaac Sim's own `.vscode/settings.json`. The template holds
  our keys (the former `settings.windows.json` / `settings.linux.json`, now deleted: `editor.rulers`, the
  `js/ts.tsc` and `npm` autodetect keys, `python.languageServer`, the two `git.*` keys, `useLibraryCodeForTypes`,
  `autoImportCompletions`, `python.defaultInterpreterPath`, and `extraPaths` = `exts/amt.dtp.ise`,
  `exts/amt.dtp.ise/pip_prebundle`) with three placeholders: `{{interpreter}}` (`isaac-sim/kit/python/python.exe` or
  `isaac-sim/kit/python/bin/python3`), `{{python-lib}}` (the interpreter's `Lib` + `Lib/site-packages`, or
  `lib/python3.X` + its `site-packages`, those that exist) and `{{isaac-sim}}` (Isaac's `python.analysis.extraPaths`,
  each prefixed `isaac-sim/`, kept only when the folder exists in the install). **The OS is read from the install's
  layout** (`python.exe` present → Windows), not from the running OS, so `make dev` under WSL and `dev.bat` write the
  same file for a Windows checkout (V: identical hash). Every generated path is relative to `ise/` through the link;
  no absolute path. Against Isaac Sim 6.2.0 (V 2026-11-03): 672 of Isaac's 677 entries kept, 5 dropped
  (`isaacsim.replicator.teleop/pip_prebundle` and `isaacsim.robot_motion.pink/pip_prebundle`, absent in the install;
  `kit/plugins/bindings-python`; the Linux-only `kit/python/lib/python3.12` pair), plus the two `Lib` paths and our two.
  The old hand-kept Windows list had 657 entries. Re-run `dev` after an Isaac Sim upgrade or a template change.
  `make -C ise vscode-settings` runs the generator alone; `ise\dev.bat` runs it with Isaac's own `python.exe -I`.
  `python3 .github/scripts/vscode-settings.py --check` (root `make check`, target `vscode-check`) prints a warning
  when the file is missing, older than the template, or (with the link present) different from a fresh generation;
  it never fails (CI has neither the install nor the file).
- **Pylance settings are folder-scoped**, so the root workspace file and one-window-per-subproject both work (D4,
  the spec's ❓, closed): `python.analysis.extraPaths`, `useLibraryCodeForTypes`, `autoImportCompletions` and
  `autoSearchPaths` are declared `"scope": "resource"` (V 2026-11-03, read from the installed Pylance 2026.4.1
  extension's `package.json`; Pyright's extension declares the same,
  [package.json](https://github.com/microsoft/pyright/blob/main/packages/vscode-pyright/package.json)), and in a
  multi-root workspace "only resource (file, folder) settings are applied" per folder
  ([VS Code: multi-root workspaces](https://code.visualstudio.com/docs/editing/workspaces/multi-root-workspaces)).
  `python.defaultInterpreterPath` is `machine-overridable` (V, the Python extension 2026.10.0 manifest), so a folder's
  settings may set it (the docs say the file "can then be included in a source code repository",
  [VS Code: Python settings reference](https://code.visualstudio.com/docs/python/settings-reference)).
- **The workspace file** `.vscode/DTP-Isaac-Sim-Service.code-workspace` (tracked) lists `iss`, `iscp`, `ise`, `docs`,
  `container`; no settings. **Venv discovery** (`iss/.vscode/settings.json`, new, and `iscp/.vscode/settings.json`):
  the current Python Environments extension "searches your entire workspace for virtual environments using the glob
  pattern `./**/.venv`" and other folders need `python-envs.workspaceSearchPaths`, which "must be configured at the
  workspace or folder level" ([VS Code: Python environments](https://code.visualstudio.com/docs/python/environments));
  the legacy `python.venvFolders` is `machine`-scoped (V, the manifest) and can't be committed. Both files therefore
  carry `"python-envs.workspaceSearchPaths": ["venv-linux", "venv-windows"]` (folder names, no interpreter pinned;
  `iscp` keeps its `defaultInterpreterPath`). ❓ Whether the venvs then show up in the interpreter picker is to be
  checked in VS Code (the extension `ms-python.vscode-python-envs` 1.40.0 is installed on the machine checked, V).
- `ise/.vscode/launch.json` (attach to Isaac's debugger on port 3000) and `iscp/.vscode/launch.json` are unchanged:
  neither names a path that moved.

## The Isaac Sim environment record

Phase 4 of the build spec (`Specs/repository-and-build.md` §6 I1–I5, §5.4, §11; ADR-0036, ADR-0040; 2026-11-03).

- **The record** is `ise/exts/amt.dtp.ise/config/isaac-sim.toml` (tracked, shipped in the extension zip next to
  `extension.toml`): `[isaac_sim]` `version` (the release line, `6.2.0`), `python` (`3.12`), `usd` (`25.11`, as
  `usd-core` numbers it); `[bundled]` (the lib's runtime dependencies that `config/requirements.txt` doesn't ship in
  `pip_prebundle`: click, numpy, pydantic, requests, at Isaac's versions, each with the providing Isaac extension in a
  comment); a top-level `platforms` list (`linux-x86_64`, `windows-x86_64`, `linux-aarch64`: the platforms the
  extension ships for, the generator's `PLATFORMS`). **No per-platform tested status since 2026-11-09 (ADR-0047):**
  the `[platforms]` table with its hand-edited `"tested"` / `"untested"` values, the Install page's status table,
  the extension's "marked untested" warning and the Tier 3 driver's "record the pass" hint were removed; the
  extension still warns on a platform not in the list, and `{{ isaac_sim.platforms }}` renders the list inline.
  Versions only, no path (ADR-0025, privacy rule).
- **One reader and writer:** `.github/scripts/isaac-record.py` (stdlib only, Python 3.11+ for `tomllib`; the TOML is
  written by hand in a fixed layout so `--check` is an exact comparison).
  - `make isaac-record` (root; WSL on Windows) or **`ise\isaac-record.bat`** (Windows: runs the script with Isaac's
    own `kit/python/python.exe`, so no system Python is needed) **writes** the record from the install behind
    `ise/isaac-sim`. `VERSION`'s first line gives the version (suffix dropped); Isaac's interpreter, run with `-I` and
    code that finds the install from its own `sys.executable` (no path crosses the process boundary), gives
    `sys.version_info` and `Usd.GetVersion()` from `extscache/omni.usd.libs-*` ((0, 25, 11) → `25.11`);
    `importlib.metadata.distributions(path=[folder])` over the `pip_prebundle` folders gives `[bundled]`, in the
    script's `PREBUNDLE_ORDER` (`omni.kit.pip_archive`, `omni.services.pip_archive`, `omni.pip.cloud`,
    `omni.pip.compute`, then the rest), the closest an offline reader gets to Kit's load order; when a package is
    bundled in several extensions at different versions, every version is printed and the first wins (requests:
    2.33.0 chosen; 2.32.3, 2.32.5, 2.34.2 also present in 6.2.0). The `platforms` list is written from `PLATFORMS`;
    nothing in the record is hand-edited.
  - **From WSL on a Windows machine it works** (V 2026-11-03): WSL follows the Windows directory symlink
    (`ls -ld ise/isaac-sim` shows a symlink to the mounted install) and runs `kit/python/python.exe` through
    interop; the spec's ❓ is closed. `ise\isaac-record.bat` is the native alternative, not a fallback.
  - `--check` generates and diffs against the committed file, writes nothing, exits 1 on a difference: run by
    `make -C ise dev` (`isaac-record-check`, `|| true`) and `ise\dev.bat` (both require the `isaac-sim` link since
    phase 6; the root `make dev` / `dev.bat` reach them), so a developer sees the diff and never commits a record
    change by accident.
  - `--constraints` renders **`ise/exts/amt.dtp.ise/config/isaac-constraints.txt`** (gitignored; `name==version`
    for `[bundled]` plus `usd-core==<usd>`) from the committed record; a make rule in the root, `iss/` and `ise/`
    makefiles regenerates it when missing or older than the record or the script (`clean` in `ise/` removes it; the
    zip excludes it). `iss/test.bat` renders it with the test venv's Python.
  - `--get isaac_sim.version` prints one value: `container/makefile` reads its base image tag this way.
  - **`--pins` / `--apply-pins` (2026-11-09, the pin-sync helper of the upgrade procedure, step 3):** `--pins`
    prints what the committed record implies for each tracked file, with a verdict each: the lib's `usd` extra
    (`usd-core==<usd>` in `iss/pyproject.toml`), the lib's range for each `[bundled]` package (must *contain* the
    record's version; judged, never rewritten) and the coprocessor's `==` pin for each `[bundled]` package it has
    (`DEPENDENCIES` in `iscp/setup.py`); exit 1 on any disagreement, nothing written (the dry run). `--apply-pins`
    rewrites the version inside the disagreeing `==` literals only (a regex on the literal string inside the `usd =
    [...]` and `DEPENDENCIES = [...]` blocks; comments, quotes and line endings are kept) and reports each change;
    a range or a non-`==` entry is reported `BY HAND` with the advice and keeps the exit status at 1; idempotent.
    `--root DIR` runs the pin modes on another root (a copy of the four files). Stdlib only, including the
    containment check (`version_key` / `specifier_contains`: release segments, pre-releases below their release,
    `>= > <= < == != ~=` and `.*`); the authoritative PEP 440 reading stays the lib's test with `packaging`.
    Probed 2026-11-09: `--pins` on the checkout reports every pin `OK`; on a scratch copy with `usd-core==25.08`,
    `click==8.1.7`, `'requests==2.32.3'` (single quotes, CRLF file) and `numpy>=1.26,<2`, `--pins` exits 1 naming
    three `CHANGE`s and one `MISMATCH`, `--apply-pins` rewrites the three (quotes and CRLF kept) and prints the
    numpy range as `BY HAND`, and a second `--apply-pins` writes nothing.
- **Checked against it (Tier 1, no Isaac):** `iss/tests/test_isaac_record.py` (the record's shape; the `usd` extra's
  `usd-core==` pin equals `isaac_sim.usd`; each `[bundled]` version satisfies the lib's declared requirement, read
  from the installed wheel's metadata, else `pyproject.toml`; `[bundled]` is exactly the lib's dependencies minus
  `requirements.txt`; and a grep over `ise/readme.md`, `ise/THIRD-PARTY-NOTICES.md`, the container files, the
  Install and Deploy pages for any Isaac Sim version string other than the record's or `@ISAAC_SIM_LINE@`);
  `iscp/tests/test_isaac_record.py` (`DEPENDENCIES` in `iscp/setup.py`, read with `ast`, pins each `[bundled]`
  package it has to exactly the record's version, and the installed wheel's metadata matches `setup.py`). Both
  locate the record by walking up from the test file; `packaging` (a pytest dependency) evaluates specifiers.
- **The pins now:** the lib's `dependencies` are ranges that include the record (`click>=8.1,<9`, `numpy>=1.26,<3`,
  `pydantic>=2.11,<3`, `requests>=2.32,<3`; client programs install the lib next to their own packages, and inside
  Isaac the extension installs it with `--no-deps`); the `usd` extra is `usd-core==25.11`; the coprocessor pins
  `click==8.3.3`, `pydantic==2.11.10`, `requests==2.33.0` (changed from 8.1.7 / 2.11.7 / 2.32.3 to match the record).
- **Rendered from it:** the docs hook `docs/hooks/isaac_record.py` (registered in `mkdocs.yml`; `mkdocs.dev.yml`
  inherits it) substitutes `{{ isaac_sim.version }}`, `{{ isaac_sim.python }}`, `{{ isaac_sim.usd }}` and
  `{{ isaac_sim.platforms }}` (a Markdown table) in page markdown; an unknown placeholder fails the build. The Install
  page (the version, the platform table, the sentence that `linux-aarch64` is DGX Spark only, the WebRTC client link)
  and the Deploy page use them. `container/makefile` writes `container/.env` (gitignored) with `ISAAC_SIM_VERSION`
  and `ISAAC_SIM_LINE` (major.minor, make's `$(basename)`); `docker-compose.yml` passes both as build args (`:?`
  errors without `.env`); the Dockerfile has no default tag, names the per-user config folder
  `Isaac-Sim Streaming/<line>/` and `sed`s the placeholder `@ISAAC_SIM_LINE@` in the tracked `user.config.json`
  (its `asset_root`). ❓ Not verified: that the 6.2 container's app folder is still `Isaac-Sim Streaming` and the
  asset root `Assets/Isaac/6.2` exists (the container wasn't built; phase 5's Tier 3 or the user's deploy will tell).
- **At run time:** `amt.dtp.ise.isaac_record` (`load_record`, `running_platform` mapping `sys.platform` and
  `platform.machine()` to `<os>-<arch>`, `running_isaac_version`, `environment_warnings`); `extension.py` logs each
  warning after the services start. The running version is `isaacsim.core.version.get_version()[0]` (the extension
  `isaacsim.core.version`, now in `extension.toml`'s dependencies; it reads the install's `VERSION` file, the same
  file the generator reads, V from its source), with `omni.kit.app.get_app().get_app_version()` as the fallback ❓
  (what it returns for Isaac wasn't probed). Probed offline with Isaac's interpreter (module loaded from its file:
  the package `__init__` imports `omni`): the record loads, the platform is `windows-x86_64`, and the two warnings
  (no running version; platform untested) are produced. **Seen in Kit's log (Tier 3, 2026-11-03):** on Isaac Sim
  6.2.0 only the platform warning appears ("The platform windows-x86_64 is marked 'untested' in
  config/isaac-sim.toml …", a `[WAR]` line of the extension's logger), none for the version, as designed;
  `running_isaac_version()` returned `6.2.0` through `isaacsim.core.version` (the Tier 3 check `record-isaac`).
- **Not done in phase 4:** the offline harnesses stay out of the suite, in `working/harnesses/` (local, gitignored;
  moved there from the docs playground on 2026-11-09; they need cuMotion or Isaac stubs,
  not Tier 2 material); no `ise/tests/` folder. (The record's tested status was removed on 2026-11-09, ADR-0047.)

## Tests

The one-page view of every kind of check (tiers, `make check`, the quality tools, CI, what is by hand and what is
planned) is the user docs' *Build and Release* › "What is checked, and where" (added 2026-11-09). **The test policy (ADR-0047, 2026-11-09):** Tier 3 is a best effort asked of the
contributor (from the checkout before a PR into `main`, on the platforms they have, stated in the PR, which the PR
template asks for; from the zips before a release, stated in the notes), never a gate, never a CI job, never run by
an agent unasked (an agent whose change touches `ise/` asks the user to run it before committing). Agents test what
they touch while working (the dev venv, one file or `-k`) and run the subproject's suite, or `make test` across
subprojects, as the final pass. `ise/` has no suite: the Isaac-free code moved to the lib with its tests on
2026-11-10 ("The refactor of 2026-11-10" above); the stub-based checks of the offline harnesses are the seed of an
`ise/tests/` suite for what stays, still deferred. As built:

- **Lib suite:**
  - `iss/test.bat` (Windows, venv `venv-windows-test`) or `make -C iss test` (Linux, `venv-linux-test`) builds the
    wheel and runs `pytest tests` against it with the `[server,usd]` extras under the record's constraints file
    (`-c`), so the USD tests (`test_validation.py::test_binary_layer_with_pxr`, `test_environment.py`'s `pxr` test)
    run on `usd-core` at Isaac's OpenUSD version: **Tier 2**. `usd-core==25.11` has cp312 and cp313 wheels for
    Linux (`manylinux_2_17`) and Windows (V, `pip download` 2026-11-03), so WSL's Python 3.13 and CI's 3.12 both
    install it; `pytest.importorskip("pxr…")` keeps the skip path for a venv without it.
  - Quick loop: a venv with `pytest fastapi uvicorn requests`, then `PYTHONPATH=iss/src pytest iss/tests` (the
    wheel tests of `test_namespace.py` skip without a built wheel; the installed-RECORD and import tests still run).
  - `test_namespace.py` also asserts the lib imports nothing from `omni`, `isaacsim`, `pxr`, `carb` or `warp` at
    module level (spec R3; `pxr` is imported inside functions in `packaging.validation` and `control.transducer.models.pose`).
  - Also run it with Isaac's interpreter and bundled packages, to catch version differences (recipe under
    "Package validation" › Tests below). Export `PYTHONPATH` rather than only editing `sys.path`:
    `test_imports.py` imports the lib in a subprocess.
- **Extension and demo harnesses** (`working/harnesses/`, see its README for arguments):
  - `extension_harness.py` exercises AutomationComponent, transducers, MTConnect resolution, and the
    segment API (halt, configuration) against a real in-memory USD stage, with
    `omni`/`isaacsim`/PhysX stubbed. Run it with Isaac's raw interpreter (`ise/isaac-sim/kit/python/python.exe`)
    and `PYTHONPATH` = `iss/src`, `ise/isaac-sim/extscache/omni.kit.pip_archive-*/pip_prebundle` (pydantic, numpy,
    fastapi, uvicorn) and `ise/isaac-sim/exts/omni.pip.cloud/pip_prebundle` (requests); arguments: the repo root and
    `ise/isaac-sim/extscache/omni.usd.libs-*`, both absolute (V, 2026-11-10: 25 of 25 on Isaac Sim 6.2.0).
    An optional third argument, a folder with `AMT MR-A1.usda/.urdf/.xrdf` (the alpha testbeds
    repo's `Assets/AMT MR-A1`), adds two checks with **real cuMotion**: the refactored
    `ManipulatorRobotCuMotionActuator` and a `RobotApi` on a real `AutomationComponent`.
  - `kinematics_benchmark.py <repo> <asset dir>` checks and times the `CuMotionKinematicsSolver` offline
    (FK/IK, continuity, runtime frames, compiles; per-pose and batch timings). Run with Isaac's raw
    interpreter and `-I`; it sets its own paths.
  - `kinematics_service_probe.py <repo> <asset dir>` drives the kinematics service (ADR-0010) over HTTP with real
    cuMotion (MR-A1, plus Isaac Sim's bundled UR10 for self-collision) and smoke-tests the extension's
    `KinematicsService` with the configuration stubbed; `cumotion_thread_probe.py <repo> <urdf>` is the
    thread-safety probe. Both with Isaac's raw interpreter and `-I`; they set their own paths. The harnesses that
    call `os.add_dll_directory` need **absolute** paths for `<repo>` and `<usd_libs>` (WinError 87 otherwise).
  - `upper_layer_harness.py <repo> <usd_libs> <mr_a1 asset dir>` checks the planner and end-effector stack offline
    (the cuMotion planner, `stage_obstacles` on an in-memory stage, blending/CIRC on a real robot, end-effector combinations with
    USD-Site validation, the `ManagementApi` on `ApiHost`). Isaac's raw interpreter and `-I`; absolute paths.
  - `demo_harness.py` runs the alpha-testbed demo assets with their real USD files and runs their client
    examples (arguments: also the testbeds repo root, or a scratch copy of it, and a client Python). The
    MR-A1 demo uses real cuMotion (the harness adds its paths).
  - Graduating them into the test suite is a follow-up.
- **The root `make test`** (the REQUIRED `test` job in `ci.yml`) runs `make -C iss test` and `make -C iscp
  test`: each builds its wheel and runs its `tests/` against the installed wheel in a throwaway venv (the coprocessor's
  with the lib wheel from `iss/dist/`). The co-processor suite (`iscp/tests/`) has a smoke test (the app builds; its
  version route answers), the namespace and version tests, the C5 boundary test and the record test.
  The test venvs (`venv-linux-test/`) are kept between runs: each run updates their dependencies and force-reinstalls the
  freshly built wheel (same version number, new contents). CI starts from a fresh checkout every time.
- **Before a Tier 3 run from the checkout, check the lib link** (found 2026-11-11): a build (`make`, `build.bat`)
  installs the lib wheel into `pip_prebundle`, replacing the development junction with a copy of the lib as it was
  when the wheel was built; a later run from `ise/exts` then loads that stale copy and the extension fails to start
  with `No module named 'amt.dtp.iss.<a module added since>'` (the Tier 3 summary reports `extension` FAIL and the
  traceback is in `kit.log`). When `pip_prebundle/amt/dtp/iss` is not a junction (`dir /AL`, or `ls -l`) or lacks the
  lib's current modules, re-run `ise\dev.bat` / `make -C ise dev` first; it removes the copy and recreates the link.
  The driver also refuses to start on a leftover `ise/build/isaac-test/` (`FileExistsError`): remove the folder.
- **The coprocessor starts in the background** (ADR-0053, 2026-11-30). As built:
  - **Lib, `coprocessor/_launcher.py`:** `start_background(port)` returns at once; a worker thread (`AMT DTP
    coprocessor start`) runs the first-start install when `install_needed()` (state `installing`, at most
    `install_timeout` = 900 s), launches the process (`starting`) and asks its version route every `poll_interval`
    until it answers (`ready`; `reported_version`, `ready_after_s` from the launch of the process) or the process
    exits, `ready_timeout` (180 s) passes, or the install fails (`failed`, `error`; the process is terminated).
    `state`, `status()` (one snapshot), `add_state_listener(fn)` (called on the thread that made the change),
    `wait_ready(timeout=60)` (returns the version, or raises `CoProcessorNotReady` with `.state` and `.error`;
    at once while `installing`, since an install takes minutes), `lost` and the worker's watch (every
    `watch_interval` = 1 s it looks at a ready process; an exit without a stop makes the state `failed` with
    `lost` true and the error `The coprocessor stopped unexpectedly (exit code N) …`; a new start clears it),
    `stop()` (also cancels a start; a running install is not interrupted, its worker launches nothing afterwards).
    The blocking `start()` is kept (launch, then the `startup_wait` watch for an early exit; state `starting`
    until `wait_ready` sees the answer). The process's output is relayed to the log only once it is ready, so an
    early exit is reported with its stderr. Tests: `tests/coprocessor/test_launcher_background.py`.
  - **Extension:** `service/coprocessor.py` starts it in the background and never waits; its listener logs each
    change (`Installing the coprocessor …`, the launcher's `Coprocessor ready N s after its launch …`, `Coprocessor
    version … (matches the extension)`, `The coprocessor failed to start: …`); a Kit update subscription shows the
    change on the main thread and ends once the start has settled. `ui/coprocessor_status.py` is the display: a
    notification through Kit's `omni.kit.notification_manager` (imported when used; no declared dependency, and
    nothing is shown when it or the UI is absent), and an `omni.ui` window for a failure.
    `coprocessor/app.py`: `ready_client()` / `ready_client_async()` give the lib's client once the coprocessor can
    take a request (the cosimulators, the debug panel and the Management API's workpiece routes use them; the
    routes answer 503 with the reason). `service.restart()` stops and starts it again. With `autostart_coprocessor`
    off, the service logs a warning and, once `is_app_ready()`, shows a 5 s warning notification (a notification
    that hides by itself is held until the application is ready: the extension starts while Isaac Sim is still
    loading); the state is then `disabled`. `stop()` on the launcher waits for the worker of a background start,
    so a start cancelled before its launch cannot launch afterwards (found on Linux, 2026-11-30). The Management
    API serves
    `GET /api/extension/coprocessor` (`CoProcessorStatus`, with `lost`; `ManagementClient.extension_coprocessor()`).
    The update subscription stays for the life of the service (the watch may report a loss at any time; with
    nothing recorded it returns at once). The error window carries a **Restart** button (`service.restart`) and
    is worded for a failed start or for a lost coprocessor. A timeline `PLAY` subscription logs and shows a 6 s
    warning when Play is pressed while the state is `installing`, `starting`, `failed` or `stopped`; it holds
    nothing.
  - **Measured 2026-11-30, Windows, the `windows-x86_64` zip:** the first start of a freshly unpacked bundle takes
    about 12 s on its own (probe: the bundle unzipped to a new folder, `launch.py` started with Isaac Sim's
    `python.exe -I -S`, time to the first answer: 12.0 s; 1.2 s on the second start; 3.5 s when only the bytecode
    is missing). The cost is the first read of about 4,900 new files plus compiling about 1,100 modules; ❓ how much
    of it is the antivirus scan was not measured.
  - **Why the zips ship no bytecode** (the user, 2026-11-30): a `.pyc` is valid for one CPython minor version only
    (its header's magic number; [PEP 3147](https://peps.python.org/pep-3147/)), so shipped bytecode would tie each
    zip to the exact Python of one Isaac Sim release and silently stop helping on another, for about 2 of the 12
    seconds and a larger download. The build keeps excluding `__pycache__` and installing with `--no-compile`.
  - **Tier 3** also kills the coprocessor's process and expects `failed` with `lost` within 15 s, then `ready`
    again after `service.restart()` (`coprocessor-lost`).
  - **Tier 3** judges `coprocessor-launch` (the first start: 30 s from a bundle, 180 s from the development venv,
    900 s for the first-start install) and `coprocessor-restart` (a second start through `service.restart()`: 10 s
    from a bundle, 30 s otherwise) from the launcher's `ready_after_s`, and `api-coprocessor-state` (the Management
    API reports `ready`). The driver's log-derived `coprocessor-launch` remains as the fallback when the check
    script wrote none.
  - **Not built:** the common error channel through the Management API (draft in the local scratch docs; the
    places that would report to it carry `NOTE (error channel, planned)`); interrupting a running install on
    stop; a progress bar (the installer reports no progress to read).
- **When a lib change alters what a module exports, run the coprocessor suite too** (found 2026-11-12): the
  coprocessor star-imports `amt.dtp.iss.client.coprocessor` (and, through it, `amt.dtp.iss.models`), so names it never
  imported itself (`Tuple`, `Type`, `os`, …) used to arrive through those stars; removing or narrowing an import in the
  lib then breaks the coprocessor at import time, which only Tier 3 or `make -C iscp test` (`test_hello` imports the
  application) shows: the Tier 3 summary reports `coprocessor-launch` FAIL with the `NameError` in `kit.log`. Give the
  coprocessor's modules explicit imports when you touch them, and run `make -C iscp test` after any change to the lib's
  `models` or `client` packages.
- **Tier 3, `make isaac-test` / `ise\isaac-test.bat`** (phase 8 of the build spec, 2026-11-03; spec §11, §13, §14 check 6,
  §6 I4; ADR-0042). Two stdlib scripts in `.github/scripts/`: `isaac-test.py`, the driver (`python3` from the root
  makefile; `ise\isaac-test.bat` runs it with Isaac's own `python.exe -I`, like `ise\isaac-record.bat`), and
  `isaac-test-kit.py`, the checks, run **inside Kit** through `--exec`.
  - **How it launches Isaac Sim:** `ise/isaac-sim/kit/kit.exe` (Linux: `kit/kit`, ❓ not run here) with the app file
    `apps/isaacsim.exp.full.kit` (what `isaac-sim.bat` / `.sh` start, so the extension's dependencies resolve as in
    the user's app; NVIDIA's own headless warm-up uses the base app the same way) and `--no-window --ext-folder
    <ise/exts or the unzipped zip> --enable amt.dtp.ise --/app/settings/loadUserConfig=0 --/app/settings/persistent=0
    --/app/hangDetector/enabled=0 --/app/fastShutdown=1 --/app/file/ignoreUnsavedStage=1
    --/crashreporter/skipOldDumpUpload=1 --/structuredLog/enable=0 --/log/file=<out>/kit.log --/log/fileLogLevel=Info
    --/log/flushStandardStreamOutput=1 --exec <isaac-test-kit.py>`. `loadUserConfig=0` keeps the user's
    `user.config.json` out (its `exts/userFolders` may hold another copy of the extension, which would then be
    registered beside ours; the Tier 3 `extension` check compares the loaded path with the folder under test anyway)
    and `persistent=0` keeps the run from writing it. The extension's configuration is pointed at a fresh file with
    `AMT_DTP_ISE_CONFIG_PATH=<out>/config.json` (defaults: the coprocessor autostarts, kinematics on 8014). The
    output folder `ise/build/isaac-test/` (gitignored with `ise/build/`; `clean` keeps it, `distclean` removes it) is
    wiped per run and holds `kit.log`, `console.log`, `result.json`, `config.json`, `command.txt`, and
    `exts/amt.dtp.ise-<v>/` for a zip (the driver finds the one `amt.dtp.ise[-<v>]` folder in the unzipped zip and
    hands it to the checks as `AMT_DTP_ISAAC_TEST_EXT_PATH`; the extension is still enabled by name, being the only
    one on the path; ADR-0044). The driver refuses when something listens on 8011-8014 (a connect probe) or the Kit executable is missing;
    it kills the process tree at `--timeout` (default 900 s; `taskkill /T /F`, or `killpg` with
    `start_new_session`). Why `--exec` and not `SimulationApp`: it is the app itself with no second launcher, the
    same flags NVIDIA's `warmup.bat` uses (read, not copied), and it needs no Python outside Kit on Windows.
  - **The checks** (`isaac-test-kit.py`, an `asyncio` task on Kit's loop; HTTP polling on worker threads, the task
    only sleeps, per the threading rule): `extension` (the enabled id, its instance from
    `get_amt_dtp_extension_instance()`, its path equals the folder under test), `lib` (`amt.dtp.iss.__file__` under
    `pip_prebundle/`; `__version__` equals the extension's, SKIP when the lib is the dev link), `record-isaac`,
    `record-python`, `record-usd` (I4, through the extension's own `isaac_record` readers and `Usd.GetVersion()`),
    `platform` (listed; the status reported, never failed), `api-isaac` (8011 `/docs`), `api-management` (8012
    `/api/extension/version` = the extension's), `api-coprocessor` (8013 `/api/application/version` = the
    extension's; deadline 180 s; SKIP when it answers `0.0.0`, the version an editable install made without the
    build's `VERSION` file carries, which is the development venv's case (found 2026-11-12, the lib's dev-link
    SKIP's twin); the driver turns that SKIP into a FAIL when Kit's log says the launch path was the bundle or
    the first-start install), `api-kinematics` (8014 `/api/docs`), and the coprocessor's start (`coprocessor-launch`,
    `coprocessor-restart`, `api-coprocessor-state`: "The coprocessor starts in the background" above). Results go to
    `result.json`, then
    `omni.kit.app.get_app().post_quit(code)`; **the code becomes Kit's exit code** (V: exit 1 on the failed run).
    The driver adds `coprocessor-launch` from Kit's log: the extension's "Starting the coprocessor from the …" line
    names the path (dev venv / bundle / first-start install) and its `[N ms]` stamp the launch time; the answer time
    is the extension's own "Coprocessor version …" line (matches or differs) or the check script's marker
    (`[isaac-test] coprocessor answered … at N s after app start`, from `get_time_since_start_s()`; the two clocks
    are both "since app start" ❓ assumed equal within a frame); the budget is 10 s for the bundle, 180 s otherwise.
    `--exec` scripts run after the app is ready and the enabled extensions have started (V: the extension had
    started 19 s in; the script's first line is at 57 s, right after "app ready"); the script waits for the
    instance up to 120 s anyway.
  - **First run (Windows, 2026-11-03, the checkout in built state, so the bundle path):** 58 s wall; Isaac Sim's
    full app ready at 56 s (a warm shader cache; the extension started in 7.7 s, at 12–19 s); 10 of 11 checks PASS:
    the extension, Isaac 6.2.0 / Python 3.12.14 / USD (0, 25, 11) all equal to the record, `windows-x86_64`
    reported `untested` with the one expected warning, all four APIs answering at 57 s, the coprocessor from
    `site-windows-x86_64` on Isaac's interpreter answering 5.1 s after launch with `0.1.0a4`, and the Management API
    reporting `0.1.0-alpha.4`. **FAIL: `lib`**, the `__version__` finding above ("The lib in the extension"); the
    platform therefore stays `untested` until that is fixed and a run is green. Kit's log: 25 k lines, 4.7 MB.
  - **Not covered:** rendering and the UI (manual); the Linux and aarch64 bundles (not yet run on that hardware; the Linux
    launcher path `kit/kit` and `isaac-sim.sh`'s environment are ❓ untried); `--exec` with a checkout path that
    contains spaces (❓ how Kit splits the `--exec` string); a run from WSL against the Windows install (not
    supported by design: `ise\isaac-test.bat` there).

## Package validation (testbeds and assets)

Design and rule catalog in `Specs/package-validation.md`.

- **Module:** `iss/src/amt/dtp/iss/packaging/validation.py`. `check_package_paths(root, use_pxr=True)`
  returns `PathIssue`s (pydantic: `rule`, `severity`, `file` relative to the root, `line`, `path`,
  `context`, `message`, `fix`); `RULES` is the catalog. Pure Python; `pxr` is optional and only used
  to export binary `.usd`/`.usdc` layers to text (otherwise `LAYER-NOT-CHECKED`).
- **Checks:** USD asset paths (findings in `delete` list ops are only info, `PATH-DELETE-LIST-OP`),
  behavior `script_path` in customData (`amt:dtp:behavior:data`; other keys are reported as
  `SCRIPT-PATH-LEGACY-KEY`), URDF/XML `filename=` and `file:`/`package://` values, absolute user paths
  in strings and JSON/YAML/XRDF, and USD files sharing a name stem in one folder (`USD-STEM-DUPLICATE`).
- **Enforced** (ADR-0020): `environment.validate_directory` returns the entry check plus one
  line per error-severity issue (`format_issue(..., with_fix=True)`); `archive()` / `extract()` raise
  `PackageValidationError` (`.errors`); the upload routes answer HTTP 422 with
  `{"message", "errors"}`; the client's `environment_upload` / `asset_upload` raise `HTTPError` listing
  them. Entry layer: `main` + `ENTRY_EXTS` (`.usd`, `.usda`, `.usdc`, `.usdz`), still found with
  `rglob`. Tests: `iss/tests/test_environment.py`.
- **CLI:** `python -m amt.dtp.iss.packaging.validation [--json] [--no-pxr] [--min-severity LEVEL]
  [--list-rules] DIR…`; exit 1 on any error-severity issue.
  - With `pxr` from Isaac Sim (Isaac's `python.bat` does **not** provide `pxr`): run the raw interpreter
    with `PYTHONPATH="iss/src;<omni.kit.pip_archive-*>/pip_prebundle"` and pass
    `--usd-libs ise/isaac-sim/extscache/omni.usd.libs-*` (adds it to `sys.path` and its `bin` to
    the DLL path).
- **Tests:** `iss/tests/test_validation.py`, `iss/tests/test_environment.py` (synthetic fixtures; the
  `pxr` test skips without `pxr`). To run them with `pxr`: Isaac's raw interpreter with `PYTHONPATH`
  = `iss/src`, `pip_prebundle`, `omni.pip.cloud/pip_prebundle`, and a venv's `site-packages` for
  `pytest`; add `omni.usd.libs-*` to `sys.path` and its `bin` to the DLL path before `pytest.main`.

- **Cleanup (separate from validation, which never changes files):** `iss/src/amt/dtp/iss/packaging/cleanup.py`,
  `python -m amt.dtp.iss.packaging.cleanup <dir> [--apply]` (dry run by default). It fixes backslashed
  behavior `script_path` values in `.usda` files; tests in `iss/tests/test_package_cleanup.py`. Design:
  `Specs/package-validation.md`, "Validation is read-only; cleanup is separate".

## Build and checks (root makefile)

Phase 2 of the build spec (`Specs/repository-and-build.md`, B2, B5, S6, S12; 2026-11-03) made the root makefile the
only orchestrator; phase 3 (same day) made the lib an artifact the others consume and removed the version stamping:

- **Targets:** `make` = `make build` then `make check`; `make build` builds `lib-wheel` → `coprocessor-wheel` →
  `docs-zip` → `extension-zip` (declared dependencies, so `make -j4 build` works); `make check` = `license-check` +
  `notices-check` + `content-check` + `binary-check` + `artifact-check` + `docs-check` + `vscode-check` (+ the quality tools in
  `QUALITY_ENFORCE`, none by default); `make quality` / `make quality-<tool>`; `make lint`; `make test`; `make clean`; `make distclean`. CI's
  `build-linux` (`.github/actions/build-linux/action.yml`, shared with the release workflow) runs `make build`,
  asserts that `dist/` holds exactly the artifact list (one platform zip per platform from `isaac-record.py
  --platforms`, the unbundled zip, the docs zip, one lib wheel, one coprocessor wheel; the version from
  `read-version.sh`; nothing else, since the release uploads everything there), then `make check`.
- **`dist/` after `make` (phase 5, 2026-11-03, B3):** `amt_dtp_ise-<v>-linux-x86_64.zip`, `-windows-x86_64.zip`,
  `-linux-aarch64.zip` (the platform zips), `amt_dtp_ise-<v>.zip` (unbundled), `amt_dtp_ise_docs-<v>.zip`,
  `amt_dtp_iss-<v>-py3-none-any.whl`, `amt_dtp_iscp-<v>-py3-none-any.whl` (new: the root copies it from `iscp/dist/`).
  `PLATFORMS ?= $(shell isaac-record.py --platforms)` in the root and `ise/` makefiles (the one list is the script's
  tuple; `make PLATFORMS=windows-x86_64` builds and checks one platform for a quick local look).

**The coprocessor bundles and the zips** (`ise/makefile`, phase 5, 2026-11-03; spec §7.2 C1, §7.3, ADR-0037,
ADR-0038):

- `package` runs `$(MAKE) bundles` = one `bundle-<platform>` per platform (a sub-make, so `make -j` builds them in
  parallel). `bundle-%`: `pip download` of the coprocessor wheel's closure (`../iscp/dist/amt_dtp_iscp-*.whl` with
  `--find-links ../iss/dist` for the lib pin, `-c isaac-constraints.txt`, `--python-version <record.python>
  --implementation cp --only-binary=:all:` and the platform's tag list) into the cache `ise/build/wheels/<platform>/`;
  tried first with `--no-index --find-links <cache>` (no network when the cache is complete), then from the index.
  Our own wheels, which pip copies into the cache, are deleted from it again (they change every build). Then
  `pip install --no-index --find-links <cache> --find-links ../iss/dist --no-compile … --target
  exts/amt.dtp.ise/coprocessor/site-<platform>/`, the `bin/` (or `Scripts/`) folder of console scripts removed (they
  carry the build host's interpreter path and are never used), and `ise/launch.py` copied in. The tag lists:
  x86_64 `manylinux_2_28`, `2_27`, `2_17`, `manylinux2014`; aarch64 the same plus `2_26` (manifold3d) and `2_24`
  (scikit-image); Windows `win_amd64` (a wheel matches one tag exactly, so every level in the closure is listed).
  `pip` under WSL is Python 3.13's; the host never matters, nothing is compiled.
- **The constraints file is used** (`-c`): it holds numpy to the record's 2.3.1 (the unconstrained probe of
  2026-11-03 resolved 2.5.4) and the coprocessor's own click / pydantic / requests pins already equal the record,
  so nothing fights; the bundle therefore carries the same versions the test venvs and the license check use.
- **The three closures are the same 29 third-party distributions at the same versions** (V 2026-11-03): with click
  8.3.3 the Windows closure no longer adds colorama (the spec's note came from click 8.1.7). Only the wheels differ;
  the native content per platform is in `ise/notices-extra.toml` (numpy and scipy: OpenBLAS + libgfortran
  everywhere, libquadmath on Linux x86_64 only, not on aarch64; pillow's 18 `.so` libraries on Linux only, none on
  Windows; `msvcp140.dll` in numpy's `numpy.libs/` and next to manifold3d's module on Windows, both placed by
  delvewheel, V from the wheels).
- **Zips:** the extension folder is zipped once, without any `site-*` folder, as the unbundled
  `amt_dtp_ise-<v>.zip`; each platform zip is a copy of it with `amt.dtp.ise-<v>/coprocessor/site-<platform>` added
  (`zip -r` onto the copy). **The root folder inside every zip is `amt.dtp.ise-<v>`** (ADR-0044, 2026-11-04), the
  `extension.toml` version string exactly: the recipe makes a symlink of that name to `exts/amt.dtp.ise` in
  `ise/build/zip/` and zips through it (Info-ZIP follows a directory symlink unless `-y` is given; V by probe under
  WSL on the mounted checkout, 2026-11-04), then removes the folder (`clean` removes it too). The checkout's folder
  stays `exts/amt.dtp.ise`. So a platform zip = the unbundled zip + one bundle folder, and the `install` / `run`
  scripts are in every zip (a platform zip falls back to the first-start install when its bundle folder is removed).
  Exclusions are exact paths now (`config/requirements.txt`, `config/isaac-constraints.txt`) plus `__pycache__` and
  `.gitignore` files, so a package's own `requirements.txt` inside a bundle is not dropped.
- **Sizes and time** (V 2026-11-03, WSL, `make -j4 build` with a warm wheel cache): see "Phase 5" in the Scratch plan
  for the exact numbers; each platform zip is about 15× the unbundled one, a bundle folder about 300 MB unpacked.
- `make clean` keeps `ise/build/` (the cache); `make distclean` and `ise/distclean.bat` remove it. `ise/build.bat`
  and `ise/build-prebuilt-venv.bat` are gone (B1); `iss/build.bat` stays as the WSL wrapper `iss/test.bat` calls to
  get a wheel (it runs `make` in WSL, it is not a Windows build). `ise/install-spacemouse.bat` and `.sh` are gone too
  (2026-11-04): the SpaceMouse reader is the lib's own and needs no install (ADR-0028, `Reference/spacemouse.md`).
- **Every build rebuilds, nothing is reused:** the root targets are phony, and each subproject's `build` cleans its own
  outputs *inside its recipe* (`$(MAKE) clean` as the first line, not as a prerequisite, which `-j` would run
  concurrently with the build). The former "reuse the coprocessor wheel if one exists" is gone: this checkout had a
  `0.1.0a3` coprocessor wheel next to version `0.1.0-alpha.4` (S6). The root `clean` now also cleans `iscp/`.
- **A subproject makefile never calls a sibling's** (R2), and **never reads a sibling's source tree** (R1, phase 3):
  `ise/makefile` consumes the lib *wheel* (`../iss/dist/`, installed into `pip_prebundle` and copied next to the
  coprocessor wheel), the coprocessor wheel (`../iscp/dist/`) and the docs site (`../docs/dist/`); its `package` target
  stops with a message when any is missing, so `make -C ise` alone needs a prior root `make`. `iscp/makefile`'s test
  venv installs the lib wheel from `../iss/dist/` the same way. `make -C iss`, `make -C iscp`, `make -C docs` stand
  alone. The build-time copies of the lib source (`rsync` into the coprocessor and the extension) are gone.
- **No tracked file is written by the build** (V2, ADR-0035): the only build-time file is the gitignored `VERSION` in
  `iss/` and `iscp/` (`[tool.setuptools.dynamic] version`), written from `read-version.sh` and removed with the
  license copies; setuptools normalizes `0.1.0-alpha.4` to `0.1.0a4` in the wheel name and metadata. The `0.0.0`
  stamp-and-reset of `__init__.py` / `__version__.py` is gone; the tree is clean after `make`, success or failure.
- **Install the build's own wheels by name, never by path** (found 2026-11-30): `pip install <path to a wheel>`
  writes a `direct_url.json` into the distribution's `.dist-info` with the wheel's absolute path on the build host
  ([PEP 610](https://peps.python.org/pep-0610/)), and the build of 2026-11-09 shipped that file, with the builder's
  home folder in it, in every extension zip (the lib in `pip_prebundle`, the coprocessor in each bundle). `ise/makefile`
  now installs `amt-dtp-iss==<version>` and `amt-dtp-iscp==<version>` with `--no-index --find-links <their dist
  folders>`, for which pip writes no such file (V: the rebuilt zips have none, and `RECORD` does not list one).
  `make artifact-check` (`.github/scripts/check-artifacts.py`, part of `make check`) opens every zip and wheel in
  `dist/`, the wheels inside the zips too, and fails on a `direct_url.json` or on the build host's own locations
  (the checkout's path, its Windows forms under WSL, a personal home folder). A generic account's home folder (a CI
  runner's, WSL's default) is not looked for: third-party files name such folders themselves (documentation
  examples, wheels built on the same kind of runner), so it only produced false alarms. When a new step installs
  one of our wheels into something that ships, install it by name the same way.
- **`make check` builds nothing:** `license-check` errors with "run `make build` first" when the wheels are missing
  (`dist/amt_dtp_iss-*.whl`, `iscp/dist/*.whl`); it passes both wheels to one pip call so the coprocessor's pin
  resolves to the lib wheel; `docs-check` runs `make -C docs check` (below).
- **The code-quality tools are configured, none enforced** (ADR-0046, the user, 2026-11-04; user docs: *Extension
  Development › Code Quality*, which carries the tool table, the license verdicts and the baseline counts). Ten
  tools from the `dev` extras of both pyprojects (all passed `check-licenses.py`; `codespell`, `pylint`, `hypothesis`
  rejected: GPL-2.0, GPL-2.0 + LGPL astroid, MPL-2.0, V 2026-11-04 by probe): ruff (lint + `format --check`), mypy,
  vulture, bandit, interrogate, radon + xenon, pip-audit, deptry, import-linter, coverage (pytest-cov); plus
  pytest-timeout, the one that is active (`timeout = 300` in both `[tool.pytest.ini_options]`; the test venvs and
  `iss/test.bat` install it, so `make test` honors it instead of warning about an unknown option).
  - **Targets:** `make quality` runs every tool over the three trees (`iss/`, `iscp/`, `ise/exts/amt.dtp.ise`) and
    never fails (each tool's output, then a table of counts per tool and tree, with an `enforced` column);
    `make quality-<tool>` (`ruff mypy vulture bandit interrogate radon audit deptry imports coverage`) fails on
    findings (the tool's own exit status); `make lint` = `quality-ruff quality-mypy`. **`QUALITY_ENFORCE ?=`** (root
    makefile, defined before `check` because prerequisites expand when read) is the space-separated list of tools
    `check` depends on (`$(addprefix quality-,$(QUALITY_ENFORCE))`); an unknown name is a `$(error)`. Enabling a
    tool = fixing its findings (or deciding its threshold) and adding it there, in one change. Both venvs are
    refreshed first (`quality-venvs` = `make -C iss dev`, `make -C iscp dev`). Windows: `quality.bat` (no argument:
    the report; tool names: failing).
  - **Driver:** `.github/scripts/quality.py` (stdlib only): which tree each tool runs over, from which venv
    (tree-wide tools from the lib's, per-package from their own, import-linter from the coprocessor's, the only venv
    with both packages, with the extension folder on `PYTHONPATH` so `amt.dtp.ise` is a root package grimp parses
    without importing), how findings are counted (ruff: `Found N errors` + files `format --check` would change;
    mypy: `Found N errors`; vulture: lines per tree prefix; bandit: JSON results; interrogate: the TOTAL row, columns
    Total / Miss / Cover / %; radon: `cc -s -n C` blocks + `mi -s -n C` modules, xenon decides with `--max-absolute B
    --max-modules B --max-average A`; pip-audit: `Found N known vulnerabilities` over the two venvs
    (`--skip-editable`; the venv's own pip counts), `-r --no-deps` on the prebundle and docs requirements; deptry:
    `Found N dependency issues`; import-linter: broken contracts; coverage: 1 when below `fail_under`).
  - **Configuration, one place per tool:** root `ruff.toml` (120 columns = the editor rulers; `py311` = the lib's and
    the coprocessor's `requires-python`; select `E F W I UP B N ANN001 ANN201 T201 Q`; `ignore` lists the style draft's must-stay-off
    rules with reasons: `TRY002 TRY003 BLE001 D1 ERA001 UP006 UP035 UP007 UP045 A002` (ruff 0.12+ split
    `Optional[X]` into `UP045` and the typing imports are `UP035`, so both follow the `UP006`/`UP007` decision), plus
    `W191` for the formatter; `T201` off
    in tests, `iscp/` and `setup.py`; `ANN` off in tests; the `[tool.ruff]` sections were REMOVED from both
    pyprojects, since a nearer config wins); root `pyproject.toml` (NOT a package: `[tool.vulture]` with the three
    `paths` and framework decorators ignored, `[tool.bandit]` with tests excluded, `[tool.interrogate]` with
    `fail-under = 80` as a placeholder); root `.importlinter` (root packages `amt.dtp.iss`, `amt.dtp.iscp`,
    `amt.dtp.ise`; `include_external_packages`; contract 1: the lib forbids `omni isaacsim pxr carb warp
    amt.dtp.ise amt.dtp.iscp`, with `ignore_imports` for the two in-function `pxr` imports the test allows,
    `control.transducer.models.pose` and `packaging.validation`; contract 2: the coprocessor forbids
    `amt.dtp.iss.control/.packaging/.devices`, `amt.dtp.ise` and Isaac; a forbidden list is the only way to state an
    allow-list, so a new lib domain must be added there; the bare `amt.dtp.iss` import stays the test's job); per
    package `[tool.mypy]` (non-strict baseline: `packages` + `mypy_path = src` + `explicit_package_bases`, because
    `mypy src` names the module `iss` through the PEP 420 namespace; `ignore_missing_imports`; the strict flags
    commented out one by one), `[tool.pytest.ini_options] timeout`, `[tool.coverage.*]` (`source` by import name,
    branch, `fail_under = 80` placeholder), `[tool.deptry]` (`known_first_party`, `optional_dependencies_dev_groups =
    ["dev"]`; for the coprocessor, whose dependencies are dynamic in `setup.py`, the driver generates
    `iscp/.deptry-pyproject.toml` (gitignored) from the editable install's metadata and passes it with `--config`).
    The extension's mypy is not configured (its imports are Isaac Sim's; no stubs in a venv).
  - **Baseline (2026-11-04):** on the Code Quality page. Headline: ruff 764 / 156 / 1422 lint findings (lib /
    coprocessor / extension) and 76 / 11 / 42 files to reformat; mypy non-strict 313 / 65; vulture 194 / 9 / 223;
    bandit 52 / 0 / 31; interrogate 61.9 % / 0 % / 23.8 % covered; radon 67 / 1 / 78; pip-audit 16 / 12 in the dev
    venvs, 0 in the prebundle, 7 in the docs tooling; deptry 6 / 10 (the coprocessor imports `numpy` without
    declaring it); import-linter 2 kept, 0 broken; coverage 77.37 % / 27.14 %. The whole `make quality` takes a
    few minutes (the coverage runs are the test suites, about 1.5 min; pip-audit needs the network).

**License check** (`make license-check`): `.github/scripts/check-licenses.py` installs everything we depend on,
extras included (spec P1, ADR-0040; since phase 4), as two closures in two runs because they are two environments:
`dist/amt_dtp_iss-*.whl[server,usd,dev]`, `iscp/dist/*.whl[dev]` (never the opt-in `step` extra: cascadio is
`FORBIDDEN`) and the extension's `config/requirements.txt` under the record's constraints file (`-c`); then
`docs/requirements.txt` on its own (its frozen closure pins click 8.5.0 and requests 2.34.2, which the constraints
would refuse: seen 2026-11-03, `ResolutionImpossible`, when the first attempt put all four in one call). Each run
installs into a throwaway venv and reads each package's declared license: the SPDX expression, else a short `License`
field *when it passes*, else the classifiers (since 2026-11-03: `python-dateutil` says "Dual License" and `mergedeep`
"UNKNOWN" in the field while their classifiers and license files say BSD/Apache-2.0 and MIT). Extending the check to
every extra also surfaced `pathspec` (MPL-2.0, via mypy and mkdocs), now a `REVIEWED` entry with certifi's reasoning. Non-permissive or unknown licenses fail unless the package is in the
script's `REVIEWED` list with a reason (`usd-core`, `LicenseRef-TOST-1.0`: Apache-2.0 with a narrower trademark
clause, reviewed from the wheel; `certifi`; numpy and scipy's bundled OpenBLAS / GCC runtime / libquadmath, whose
notes since phase 5 say that we *redistribute* the unmodified wheels and that their license files meet the
obligations); packages in `FORBIDDEN` fail regardless. No extra tool is needed (it reads standard package metadata).
Failures print to the console (no report file); the nonzero exit fails `make` and therefore CI. ADR-0025.

**The second scope, P2 (phase 5, ADR-0040):** `make license-check` also runs `check-licenses.py --installed
ise/exts/amt.dtp.ise/coprocessor/site-<platform>` once per platform: it reads the `*.dist-info/METADATA` files the
build unpacked (or the `*.whl` files of a wheel folder), installs nothing, applies the same verdicts, and for a
Windows bundle prints the `REVIEWED_NATIVE` note for `msvcp140.dll` (the Microsoft Visual C++ runtime inside the
numpy and manifold3d wheels: proprietary, redistributable unmodified under Microsoft's Distributable Code terms,
with the links). **Notices:** `.github/scripts/generate-notices.py` writes the shipped
`ise/exts/amt.dtp.ise/THIRD-PARTY-NOTICES.md` (gitignored) = the tracked `ise/THIRD-PARTY-NOTICES.md` (the
extension's own third-party content: paho, the docs site, what is referenced but not included) + a generated section
"Bundled coprocessor packages (platform zips only)": a table of every distribution in every bundle (name, version,
declared license through `check-licenses.declared`, bundles, home page from the metadata), the native libraries inside
the wheels from the tracked `ise/notices-extra.toml` (`[[native]]`: package, library, license, platforms, files, where
the license text travels, source) and the attributions it must print verbatim (`[[credit]]`: FreeType's credit line,
nanobind, Clipper2, oneTBB, the Microsoft runtime paragraph). One file serves all four zips, the section clearly
marked as not applying to the unbundled zip (chosen over a notices file per zip: the platform zips are the unbundled
zip plus a folder, so one file is what the zip recipe can carry). `make notices-check` (part of `make check`) runs
the generator with `--check`: the shipped file must equal what the build would generate now, name every bundled
distribution and every `[[native]]` and `[[credit]]` entry, and every `[[native]]` entry must name a package present
in each bundle it claims. The lib's `test_isaac_record.py` still greps the tracked base file for Isaac versions.

History: before 2026-10-27 an artifact was rebuilt only when missing, and a stale docs site shipped inside both zips;
until 2026-11-03 the root built docs → extension → lib (the extension build cleaned `lib/`), reused the coprocessor
wheel, and `lib/makefile`'s `clean` removed an undefined `$(lib_dst)` (a copy-paste leftover, now deleted); until
phase 3 the lib's source was copied into both consumers at build time and the folders were `lib/`, `coprocessor/`,
`extension/`.

**Venvs are kept and updated, not rebuilt** (the user, 2026-10-27; per-OS names and the Windows scripts, ADR-0029,
2026-10-28): in `iss/`, `iscp/` and `docs/`, `clean` (`make clean` or `clean.bat`) removes build outputs only.
Each `venv-linux/` reinstalls only when its dependency file changes (`venv-linux/touchfile` depends on `pyproject.toml`
or `requirements.txt`; `iscp/venv-linux/touchfile` also on `setup.py` and `../iss/pyproject.toml`); on Windows,
`iss/dev.bat`, `iscp/dev.bat` and `docs/venv.bat` reinstall when that file differs from the
copy kept inside `venv-windows/`, and `iss/test.bat` updates its test venv on every run, like `make test`. `make
distclean` (root or per subproject) and `distclean.bat` (root, `iss/`, `iscp/`, `docs/`, `ise/`) also remove every venv,
both OSes' build and test venvs and the pre-ADR names, so either one leaves a fresh checkout (ADR-0029); the root
`make distclean` and `iscp/distclean.bat` also remove the co-processor wheel. The `.bat` scripts find Python like the coprocessor's `install.bat` (`python`, `py`, `python3`), and pause
only when run without an argument (`no_pause` when called from another script).

## Content check

`make` also runs `make content-check`: `.github/scripts/check-content.py` scans every file git would commit for
confidentiality and export-control markings, NVIDIA copyright notices, `.mdl` files, the terms of a local
denylist, secrets and personal information, and fails on a match. ADR-0026, ADR-0052.

- **Secrets:** private key blocks, the token formats of AWS, GitHub, Slack, Google, Stripe, OpenAI and Anthropic,
  JWTs, a password in a URL, and a literal assigned to a secret-named key (`password`, `api_key`, `token`, ...).
  Placeholders pass (`<token>`, `${TOKEN}`, `changeme`, `example`, values containing `test`). A matched secret is
  masked in the report (its first four characters), so a CI log doesn't repeat it.
- **Transcripts:** in `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `docs/**.md` and the skills, guidance attributed
  to a person (`the user said`, `per the user`, `live report`) and first-person quotes, outside code spans and fenced
  blocks, wrapped lines included; reviewed exceptions in `ALLOW_TRANSCRIPT`. The patterns are MTConnectExplorer's
  (`tests/test_agent_docs.py`), so the three repositories flag the same phrasing.
- **Machine paths:** any other absolute drive-letter, UNC or WSL `/mnt/<drive>/` path (CellSmith's rule; POSIX system
  paths pass). Reviewed allowances: `ALLOWED_MACHINE_PATHS` (exact strings: the recommended Isaac Sim install folder,
  the folder to avoid, and the Environments page's two examples of a disallowed absolute path) and
  `MACHINE_PATH_EXEMPT` (the three test files that exercise absolute-path handling).
- **Personal information:** paths into a home folder (`<name>` placeholders pass); email addresses, except the
  reserved example domains, no-reply addresses and the script's `ORGANIZATION_ADDRESSES`; and, when `CI` is not
  set, this machine's identity: the OS username, the home folder's name, the hostname, git's `user.name` and
  `user.email`
  (whole words; values shorter than four characters and generic ones such as `runner` are skipped).
  Probed 2026-11-11 with a scratch script: 13 should-flag samples flagged, 14 placeholders and look-alikes
  (`@property`, `react@18.3.1`, a USD `@path@`, the privacy grep's own regex) passed; the repo passes with and
  without `CI=1`.

- **Denylist:** `.claude/confidential-terms.txt` (gitignored) and `~/.claude/confidential-terms.txt`; one term per
  line, `#` comments, plain lines match case-insensitively, `re:` lines are regexes. CI has neither file.
- **Agent hook:** the same script with `--hook` runs before every Write/Edit/MultiEdit/NotebookEdit
  (`.claude/settings.json`) and blocks (exit 2, reason on stderr) a write into a tracked file of this or a sibling
  repository. It needs `python3` on `PATH` (on Windows, the Microsoft Store alias works).
- **Pre-commit (opt-in per clone):** `git config core.hooksPath .githooks` runs `check-content.py --staged`, then
  `check-binaries.py --staged`.
- **Exceptions:** a reviewed false positive goes into the script's `ALLOW` (path -> reason).
- **Not scanned:** binary files (the binary check below covers their integrity, not their content); text written by
  shell commands is caught by `make`/pre-commit, not the hook.

## Binary check

`make check` also runs `make binary-check`: `.github/scripts/check-binaries.py` reads every image, archive, font,
PDF and USD crate file git would commit, by extension, and fails when its structure is broken (ADR-0054). PNG: the
signature, every chunk's CRC, IHDR first and IEND last ([PNG specification](https://www.w3.org/TR/png-3/), 5.2 and
5.3). ZIP and the formats on it (`.zip`, `.whl`, `.usdz`, Office files): `zipfile.testzip()`. JPEG, GIF, WebP, ICO,
PDF, WOFF/WOFF2, TrueType/OpenType, `.usdc` (and `.usd` unless it starts `#usda`): the magic bytes, plus JPEG's EOI,
GIF's trailer, PDF's `%%EOF` and WebP's RIFF length. `--staged` checks the staged versions (the pre-commit hook).
Standard library only.

- **Why:** a binary file that passes through a tool treating it as text is damaged silently. The docs' `banner.png`
  and `icon.png` were committed with every CRLF turned into LF in the docs restructure (`c42035f`), and nothing
  failed until the images didn't show. Git was not the cause: with this repository's settings, `core.autocrlf`
  `input` or `true` and `* text=auto eol=lf` all stored the good PNG unchanged; only a forced `* text eol=lf` made
  the same damage (probe, 2026-12-03, a scratch repository). The conversion happened in the working tree, before
  `git add`; which tool did it is unknown ❓.
- **`.gitattributes`** marks the same formats `binary` (`-text -diff -merge`;
  [gitattributes](https://git-scm.com/docs/gitattributes)), so no clone's line-ending settings and no later `text`
  rule can convert them. It guards git's side only; the check catches the rest.
- **Probed 2026-12-03** (a scratch repository): the committed corrupt icon ("PNG signature lost its CR"), a flipped
  byte in IDAT (wrong CRC), a truncated PNG, a damaged and a CRLF-converted ZIP, a PDF and a JPEG without their
  markers, and a text file named `.usdc` all failed; the repository's four PNGs pass, in `make` under WSL too.
- **When adding a binary file:** copy it byte for byte (`cp`, a file manager, `git show <rev>:<path> > file` in
  bash), since a text editor, a tool that reads text, or Windows PowerShell 5.1's `>` (which re-encodes its output
  as text ❓, from Microsoft's
  [about_Redirection](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection))
  damages it; run the check; add a new format's
  extension to both the script's `_checkers()` and `.gitattributes`.

## Docs

- **Layout (ADR-0045, 2026-11-04; spec `Specs/documentation-structure.md`):** three sibling trees under `docs/`:
  `public/` (the user docs; the public site), `agents/` (this knowledge base), `scratch/` (local, gitignored working
  docs); non-doc working files go to the root `working/` folder (gitignored except its README). Formerly one tree
  `docs/src/` with `Agents/` and `Agents/Scratch/` inside it, hidden from the public build by `exclude_docs`.
- The docs venv is created by `docs/makefile` (`venv-linux/bin/…`). On Windows, run the makefile under
  WSL (`wsl -e bash -c "cd <repo>/docs && make"`), or use `docs/dev.bat` to serve.
  - `make`: the public build, `mkdocs.yml` with `docs_dir: public`; `agents/` and `scratch/` are outside it, so no
    exclusion rule is needed and a public page cannot link into them (MkDocs reports the link as outside the docs
    directory; `hooks/nav_merge.py` adds a warning that names the rule).
  - `make dev`: serves the developer site (`mkdocs.dev.yml`) on `127.0.0.1:4000` (WSL forwards it to Windows).
    MkDocs renders one `docs_dir`, so the dev config points at a staging tree, `docs/.dev/docs/` (gitignored, removed
    by `clean`), that `hooks/dev_stage.py` assembles in `on_pre_build`: `public/` at the root (so every relative link
    resolves exactly as in the public build), `agents/` as `Agent Docs/`, `scratch/` as `Scratch Docs/`; an
    incremental copy (size and mtime; copies, not links: Windows symlinks need privileges). In `on_serve` the hook
    unwatches the stage and watches the three sources, so an edit triggers one rebuild, which re-syncs. MkDocs checks
    that `docs_dir` exists before any hook is imported (`config_options.Dir(exists=True)`, probed 2026-11-04: the
    build fails with "The path '.dev/docs' isn't an existing directory" without it), so `make dev`, `make dev-check`
    and `dev.bat` run `mkdir -p .dev/docs` first. The dev config repeats the parent's `hooks:` list: `INHERIT`
    merges with `mergedeep.merge`, whose default strategy replaces lists (`mkdocs/utils/yaml.py`, V 2026-11-04).
    The nav: the public chapters, then `Agent Docs` and `Scratch Docs` as the last two root entries (`extra.nav_append`
    in the dev config, expanded by `include_dir_to_nav`; `Agent Docs/Reference/` pruned by `extra.nav_exclude`; an
    entry whose folder holds no page, `Scratch Docs` in a clone, is dropped by `nav_merge.py` so strict mode doesn't
    fail on it). On Windows, `docs/dev.bat` does the same with Windows' own Python, no WSL: its own venv
    `docs/venv-windows/`, requirements reinstalled when `requirements.txt` differs from the copy kept in the venv, the
    version read from `extension.toml` with the same one-line rule as `read-version.sh` (minus the semver check);
    `docs/clean.bat` / `distclean.bat` match the makefile's targets. Checked 2026-10-28 (Python 3.13, port changed in a temporary copy): the
    build, agent-docs nav, Mermaid and sidebars all work. **Not `0.0.0.0`:** `mkdocs serve` writes the serve address into the Mermaid script URL, the browser
    refuses `http://0.0.0.0:…` (`ERR_ADDRESS_INVALID`), and Material throws "Invalid script" on every page with a
    diagram, which stops its JavaScript (sidebar heights, TOC tracking). Seen 2026-10-28 in the browser pane on such a page.
    Page URLs end in `.html` (a directory-style URL is a 404 page with an empty TOC).
  - `extra.css` sets no height on `.md-sidebar__scrollwrap`. The old `height: 100%` rule collapsed both sidebars to 0
    whenever Material's script failed (Material sets that height inline from JS at ≥ 76.25em; the sidebar itself is
    `height: 0` there); without it the sidebars fall back to their content height. Measured 2026-10-28 with the script
    failing: 583 px / 951 px without the rule, 0 / 0 with it.
  - **Self-hosted assets:** Material's built-in `privacy` plugin (`mkdocs.yml`) downloads the fonts, Mermaid and the
    search-worker shim at build time into `assets/external/` (cache in `docs/.cache/`, gitignored), so a page view
    contacts only the site. The build therefore needs network access (CI has it). Mermaid's URL is patched inside the
    shared theme bundle as an absolute `site_url` path, so a local build opened from another origin (or the copy inside
    the extension zip) fetches Mermaid from the public site; everything else resolves locally. Checked 2026-10-27 in a
    browser against a scratch build. The shipped assets are listed in `docs/THIRD-PARTY-NOTICES.md`.
- **Strict checks** (broken links, including user docs → `agents/` or `scratch/` links): `make -C docs check` builds
  the public site with `--strict` into a temporary directory (leaving `dist/` alone); it is what the root `make check`
  and CI run (2026-11-03). `make -C docs dev-check` does the same for the developer site; it is **not** part of `make
  check`: it includes the gitignored `scratch/`, so its result depends on the machine (2026-11-04, after the move: two
  warnings, both in `scratch/`, a prototype README outside the nav and a link to a probe folder). By hand:
  `venv-linux/bin/mkdocs build --strict` with `SITE_NAME` set (add `-f mkdocs.dev.yml` for the developer site, after
  `mkdir -p .dev/docs`).
- **Pinned tooling:** `docs/requirements.txt` pins the five direct dependencies *and* their whole closure (28
  sub-dependencies, frozen 2026-11-03 from the venv that builds the site); the makefile and `dev.bat` install it
  without `-U`, so a build never picks up a newer sub-dependency by itself. To upgrade, bump the direct pins, rebuild
  the venv, `pip freeze`, replace the rest.
- Mermaid renders client-side, so mkdocs doesn't validate it. To check a diagram, parse it with
  mermaid.js (e.g. `mermaid.parse` in a browser).

## Container

`container/makefile` (2026-11-03, S7): `make` downloads **one named asset** of the GitHub Release for a tag, from
GitHub's direct URL `releases/download/<tag>/<asset>`
([GitHub: linking to releases](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)),
into `build/exts/` (cleared first, so the Dockerfile's `COPY exts/*` and `unzip *.zip` see one zip). `TAG` defaults to
`v<version>` from `read-version.sh` (`make TAG=v0.1.0-alpha.3` for another release); `ASSET` defaults to the Linux
x86_64 platform zip, `amt_dtp_ise-<tag version>-linux-x86_64.zip` (since phase 5; `make ASSET=amt_dtp_ise-<v>.zip`
installs the unbundled one, whose first-start install is what the Dockerfile's `python3` packages are for). It no
longer reads `releases/latest` (which excludes prereleases) nor needs `jq`. `make dev` copies
`../ise/dist/amt_dtp_ise-<version>-linux-x86_64.zip` (a root `make` builds it; the container never builds it) and
errors if it is missing. `docker-compose.yml` publishes 8011–8014 (8014: the kinematics service). Since phase 4 the base
image tag and the version line in the `user.config.json` path and content come from the environment record through
`container/.env`, written by `make` / `make dev` / `make env` (`ISAAC_SIM_VERSION=…` on the make command line
overrides; section "The Isaac Sim environment record" above); `clean` removes `.env`. Not built or run here: the
image itself (needs Docker on Linux with a GPU).

## Shell quirks (Windows)

- `python` / `python3` may be Microsoft Store stubs that hang; use a venv or Isaac Sim's Python.
- Git Bash rewrites arguments that look like `/paths`; prefix with `MSYS_NO_PATHCONV=1`.
- `.bat` scripts call their siblings by full path (`call "%~dp0clean.bat"`): with `NoDefaultCurrentDirectoryInExePath`
  set (it is in Claude Code's shell, seen 2026-10-28), `cmd` doesn't run a bare `clean.bat` from the current folder
  ("not recognized"), so `call clean.bat || (...)` takes the error branch.
- **`RD /S /Q` failing leaves `ERRORLEVEL` at 0** (e.g. a folder still open in another process), so `RD x || (...)`
  never takes the error branch; and an `exit /b 1` in the same parenthesized block as a failed `RD` makes `cmd /c`
  return 0 (probed 2026-10-28; the same exit from a separate block returns 1). The clean/distclean scripts therefore
  check `IF EXIST` after each `RD`, set a flag, and exit from a block of their own.
- A folder can't be deleted while any process holds a handle on it. Seen 2026-10-28: VS Code's file search
  (`rg.exe --files --no-ignore --follow`, started by a VS Code node service, so `.gitignore` doesn't keep it out of
  venvs) held three folders inside `docs/venv-windows` for hours. Close or reload VS Code, or end those `rg.exe`
  processes, then rerun the distclean.
- In WSL, `ln -s target link` onto an existing link to a directory creates a new link *inside* the target (here: a
  `lib` link inside the lib source). `make -C coprocessor dev` therefore links only when the link is missing (seen
  2026-10-28 after Windows `dev.bat` had made the junction).
- In Git Bash, don't put backticks inside double-quoted `-c "…"` strings (the shell runs them as
  commands); prefer heredocs with a quoted delimiter, or script files.

## Kit interactions found by the first Tier 3 runs (2026-11-03)

- **Package metadata in `pip_prebundle`.** Kit's fast importer serves extension module folders itself and takes
  them off `sys.path`, so `importlib.metadata` doesn't see the `.dist-info` that the build writes next to the lib in
  `pip_prebundle` (V, Kit 110.4 `omni/ext/_impl/fast_importer.py`). The lib's `__init__.py` therefore falls back to
  reading the `.dist-info` beside its own package; a development link has none and reports `0.0.0+unknown`, as
  documented (ADR-0035).
- **A Kit that ends without extension shutdown leaves no coprocessor behind.** `post_quit` with
  `--/app/fastShutdown=1` (what `isaac-test` uses), a crash or a killed process never calls the extension's
  `stop()`. The coprocessor is started with `--parent-pid <Kit's PID>` on every launch path (dev venv, bundle,
  first-start install) and exits by itself when that process is gone (`iscp/src/amt/dtp/iscp/coprocessor.py`,
  `_watch_parent`; test `iscp/tests/test_parent_watchdog.py`). Before this, an orphan held the bundle's DLLs open
  (so `make clean` failed on Windows with "Input/output error") and port 8013 (so the next `isaac-test` refused to
  start): if either symptom appears, look for a leftover `python.exe … launch.py --port 8013`.
