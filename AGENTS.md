# AGENTS.md

Guidance for AI coding agents (and people) working in this repository: the **AMT DTP Isaac Sim Service** (ISS),
an NVIDIA Isaac Sim extension plus libraries for simulating manufacturing cells (machines, robots,
workpieces) and controlling them over web APIs. This file is the **hub**: map, rules, environment. The
depth lives in the agent knowledge base, `docs/agents/` (start at `docs/agents/index.md`).

## Map

| Path | What |
|---|---|
| `iss/` | The lib, `amt-dtp-iss` (import `amt.dtp.iss`): pure Python (no Isaac Sim dependency), the Python interface to the service, organized by domain: `models` (`configuration`, `workpiece`, `geometry`), `control`, `client` (`management`: the Management API's client; `coprocessor`), `packaging` (`environment`, `validation`, `cleanup`, `scripts`: the behavior script model), `geometry`, `devices`, `iiot` (`mqtt`, `mtconnect`: the adapters behavior scripts use), `coprocessor` (`_launcher`: starts and supervises the coprocessor process; the Isaac-specific parts are injected by the extension), `logging`. Modules with a leading underscore (`models._editing`, `packaging._loader`, `coprocessor._launcher`) are **private**: extension-only code that lives in the lib to be tested at Tier 1; only the extension and the lib's tests import them (ADR-0049). The control APIs (`iss/src/amt/dtp/iss/control/`: `ApiHost` (`host.py`, the server-on-its-own-thread base of every API), `AutomationComponentBase`, `transducer.declarations` (the prim-free `SensorBase` / `ActuatorBase`, the declarative layer `transducer()` / `ref()` / `asset()`, `DeclarativeComponentBase`), `CoreApi`, `SegmentEngine` + `SegmentApi`, the segment servers (`segment.servers`: the family's base, `SegmentApi` included; `segment.mqtt`, `segment.kafka` with the `kafka` extra, `segment.modbus` with the `modbus` extra: the same frames over MQTT, Kafka and Modbus, the latest value wins; ADR-0050), clients, codegen, frame merging; the kinematics service `KinematicsApi` (an `ApiHost`, not a `CoreApi`: uploaded solvers, neutral obstacles, no Isaac scene; the extension serves it on port 8014) and `RobotApi` with pose models, trajectory compiling, the `MotionPlanner` interface, and end-effector fragment merging), logging, and `devices.spacemouse` (a dependency-free HID SpaceMouse reader any app can use). Tests in `iss/tests/`. The coprocessor depends on its wheel; the extension carries it in `pip_prebundle` (linked from `iss/src` in dev). |
| `ise/` | The Isaac Sim extension `amt.dtp.ise` (`ise/exts/amt.dtp.ise/`): transducers (`transducer/`: the prim-bound `Transducer`, `Sensor`, `Actuator` and `AutomationComponent`, on the lib's bases), behavior scripts (`scripting.py`, `entity/behavior.py`, on the lib's `packaging.scripts` and `packaging._loader`), entities, the coprocessor launcher's Isaac side (`coprocessor/app.py`), the ROS 2 bridge (`ros2.py`: `Ros2Bridge`, a component's robots handed to Isaac Sim's own ROS 2 support with the actuators owned in the engine; ADR-0051; run in Isaac Sim 2026-11-12 with Fast DDS, over Zenoh a router is required), UI, the Management API (`management/`: `ManagementApi` on `ApiHost`, port 8012, the management plane of the instance that an orchestrator drives: application, extension, timeline, environments, assets, workpieces; never machine control). Imports the lib absolutely (`from amt.dtp.iss… import …`), from `pip_prebundle`. |
| `iscp/` | The Isaac Sim Co-Processor (ISCP), `amt-dtp-iscp` (`amt.dtp.iscp`): a separate application, launched and managed by the extension, for capabilities whose Python packages conflict with Isaac Sim's environment; the lib has its API client (`amt.dtp.iss.client.coprocessor`). It imports from the lib only `geometry`, `models`, `client` and `logging` (ADR-0032, tested). |
| `container/` | Container deployment (Docker Compose, Linux). |
| `docs/` | Three sibling trees (ADR-0045): `public/`, the MkDocs user docs (the public site, published online and embedded in the extension); `agents/`, the agent knowledge base (`index.md`, `Reference/`, `Specs/`, `Research/`; tracked, rendered only by the developer build as *Agent Docs*); `scratch/`, the local, gitignored working docs (*Scratch Docs* in the developer build; see Rules). |
| `working/` | The root working folder for agents' **non-doc** working files (`probes/`, `prototypes/`, `harnesses/`, `scratchpad/`): gitignored except its `README.md`, which says what goes where. |
| `.claude/` | Claude Code machinery: `settings.json` (hooks), `skills/` (`flush`, `garden`, `diagnose`, `run`; their `SKILL.md` files are plain checklists any agent can follow), `hooks/`. Machine-local files are gitignored. `CLAUDE.md` imports this file and adds the Claude-specific parts. |

Testbeds and demo assets live in a separate repository, `DTP-Isaac-Sim-Service-Alpha-Testbeds` (ADR-0018).

## Routing: read before working on…

| Task | Read |
|---|---|
| anything non-trivial | `docs/agents/index.md`, then `docs/agents/Reference/decisions.md` |
| control APIs, automation components, segments, frames, generated clients | `docs/agents/Reference/control-apis.md`, `docs/agents/Specs/segment-protocol.md`; user docs `docs/public/Asset Development/050-Segments-and-Control-APIs.md` |
| robots, cuMotion, tool changers, kinematics, the kinematics service (port 8014) | `docs/agents/Reference/robots.md`, `docs/agents/Specs/robot-control.md`, `docs/agents/Specs/end-effector-package.md`; user docs `docs/public/Asset Development/070-Manipulator-Robots.md` |
| interoperability (industrial robot controllers, ROS 2, fieldbuses, OPC UA), clock ownership, timing modes | `docs/agents/Specs/segment-protocol.md` "Planned (not built)"; user docs `docs/public/Asset Development/080-Interoperability.md` |
| transducer interfaces and names, the location abstraction, non-prim transducers, IIoT transports (MQTT, Kafka, Modbus, OPC UA, …) beside the Segment API, ROS 2 (Isaac Sim's bridge plus a shim), the supervisory interface | `docs/agents/Specs/transducers-and-transports.md` (draft, with the rationale and the protocol feasibility map); user docs `docs/public/Asset Development/085-Segment-Servers.md` |
| user docs structure | `docs/agents/Reference/decisions.md` (ADR-0019: docs lead the code), `docs/public/Asset Development/` |
| the documentation folders, the two site builds, where working files go, promotion | `docs/agents/Specs/documentation-structure.md`; user docs `docs/public/Extension Development/07-Documentation.md` |
| the model editor UI (config / custom-data forms) | `docs/agents/Reference/model-editor.md` |
| the SpaceMouse, HID input devices, camera navigation | `docs/agents/Reference/spacemouse.md`; user docs `docs/public/Getting Started/020-Install.md` "SpaceMouse" |
| new APIs, servers, threads, anything that calls Isaac Sim from outside a callback | `docs/agents/Reference/threading-model.md` |
| setting up, running tests, docs or the code-quality tools (`make quality`, none enforced: ADR-0046) | `docs/agents/Reference/dev-environment.md` |
| terms that seem overloaded | `docs/agents/Reference/glossary.md` |

## Rules

- **The knowledge base is durable memory; the chat is not.** After any non-trivial code change, update the
  matching `docs/agents/Reference/` page (and `decisions.md` if a decision changed) **in the same turn**.
  Before ending a session or compacting your context, write down everything the session decided or learned that
  isn't on disk yet (decisions, corrections, open questions, research; the checklist is
  `.claude/skills/flush/SKILL.md`, which Claude Code runs as the `flush` skill).
- **Write instructions, not transcripts** (ADR-0052). Files here hold instructions that help the next agent do the
  right thing, not a record of conversations. When you record guidance:
  - **State it in your own words, as an instruction:** *when [situation], do [behavior], because [reason]*, specific
    enough to act on and to check. Store the instruction, never the wording that prompted it, quoted or not.
  - **Say what to do.** Keep a prohibition only for a hard limit (safety, data loss, irreversible actions, licensing,
    confidentiality, privacy), and pair it with what to do instead.
  - **Clarify before recording.** When guidance names a problem rather than a behavior (a correction, a complaint,
    something vague), ask until you can state the behavior that would satisfy it, and record that. If you can't ask,
    record your best reading marked *unconfirmed* and raise it as an open question.
  - **File it where it applies:** rules for working on the repo → this file or the subsystem's `docs/agents/` page;
    decisions → `docs/agents/Reference/decisions.md`, with the rationale and the date; bugs → a GitHub issue, as the
    observable symptom plus reproduction steps; personal working preferences (pace, tone, detail) → that person's own
    agent memory, outside the repo.
  - **Record the rule, not the story:** what to do and why; leave out who said what, how anyone felt, and anyone's
    workload. Where provenance matters, a tag is enough: `(the user, YYYY-MM-DD)`.
  - **Quote data freely** (UI labels, error messages, tool output with personal paths redacted, open-license text),
    within the confidentiality rules below: paywalled standards and private sources are summarized, not quoted.

  A worked example is in `docs/agents/index.md`, Conventions.
- **Cite sources** for claims that come from outside the repo (standards, vendor docs, library behavior),
  in the artifact itself. Mark claims verified in the source V, unverified ❓; a probe (code you ran) is
  a source.
- **Docs lead the code** (ADR-0019): the user docs (projected user experience) and `docs/agents/Specs/`
  (projected technical design) are written ahead of the code with decided names, and drive
  implementation; when code lands, correct them to what was built unless they have moved further ahead.
  `docs/agents/Reference/` stays as-built.
- **Threading: keep Isaac Sim's event loop fast.** Isaac Sim's main thread runs the event loop that drives
  rendering, the timeline, physics callbacks, and behavior scripts, and many Isaac libraries must be called on
  it. Every API is an `ApiHost` (lib `control/host.py`): its HTTP server runs **on its own thread**, and it
  schedules **only** the Isaac-touching calls as short coroutines on **Isaac's main loop**
  (`run_coro_on_main_loop`; the Management API's alias `run_coro_on_isaac_loop`); everything else stays off the loop. The kinematics service is the exception (it touches no Isaac state). Details:
  `docs/agents/Reference/threading-model.md`.
- **One-way links:** user docs (`docs/public/`) must never link into `docs/agents/` or `docs/scratch/` (the public
  build doesn't contain them); agent pages may link to user docs. Layout, builds and promotion: user docs
  *Extension Development › Documentation*, spec `docs/agents/Specs/documentation-structure.md` (ADR-0045).
- **No project management in the repo:** no backlogs, ledgers, priorities, or owners; track work and bugs as
  GitHub issues (the issue workflow is still being defined; ADR-0052). **Personal reminders** belong in that person's own agent memory, never in repo files.
  Agents' own working plans stay local (the agent's plan folder or scratchpad).
- **Non-promoted work lives in two gitignored places** (ADR-0017, ADR-0045): **working docs** (exploration, drafts,
  plans, dated research in progress, by topic) in `docs/scratch/`, the user's local playground, rendered as *Scratch
  Docs* by the developer docs build; **working non-docs** (probes, prototypes, scratch scripts, test harnesses,
  downloaded things) in the root `working/` folder (`working/README.md` says what goes where). Both are worked out
  with the user before anything is committed. Settled results are **promoted** out of them into tracked files:
  decisions into `Reference/decisions.md`, designs into `Specs/`, as-built facts into `Reference/`, finished research
  into `Research/`, user-facing knowledge into the user docs, code into a subproject and its tests. Because they are
  local and temporary, **don't list their files in this file, `CLAUDE.md`, or the tracked indexes**. A tracked doc
  may cite a scratch or working file as its source, but must stand on its own without it: a clone has neither.
  Agents may read and write in both freely.
- **Vendor-confidential material stays out** (ADR-0026). Confidential or proprietary information never enters a
  tracked file: vendor manuals and specifications that aren't public (e.g. robot controller interface manuals),
  anything covered by a nondisclosure agreement, customer or partner information, internal business information,
  personal data, credentials, unreleased product details. For every source you read, decide **public or
  private**; when unsure, treat it as private and ask the user.
  - Private sources may inform the design, but tracked files carry only **generalized conclusions**
    (capabilities, limitations, impact on our interfaces): no command names, message formats, register or part
    numbers, document titles or file names, and no quotes.
  - Research that draws on private sources stays in `docs/scratch/` with `confidential: true` in its
    front matter, and is promoted only after a sanitizing pass the user confirms.
  - **Standards:** cite every standard you use (body, number, edition or year, clause, title, link) and give its
    publisher attribution. Paywalled standards (ISO, IEC, ASME, …) are summarized in our own words; quote at most a
    short phrase, never tables, figures, or clauses. Open specifications follow their own license's attribution
    terms.
  - **Enforcement:** `.github/scripts/check-content.py` scans for confidentiality markings, locally denylisted
    terms, NVIDIA-owned content, secrets and personal information (the next two rules below; ADR-0052). `make` and CI run it on every file git would commit, the opt-in pre-commit hook
    on staged files, and in Claude Code a PreToolUse hook blocks any Write/Edit that would put a match into a
    tracked file, here or in a sibling repository. If it flags your change, don't work around it: rewrite, move it
    to Scratch, or ask the user. The terms list is local and never committed (`.claude/confidential-terms.txt`,
    `~/.claude/confidential-terms.txt`).
- **NVIDIA material is referenced, never included** (ADR-0025). Isaac Sim, Kit, cuMotion, Lula, their extensions,
  and NVIDIA's assets (robots, props, environments, MDL materials, textures, HDRIs, sample scenes, from the asset
  server or the install) are not ours to redistribute. A USD reference or payload to an asset-root path, or
  `@OmniPBR.mdl@` resolved from the user's install, is fine; copying the bytes into this repo or the testbeds
  repository, flattening or exporting a stage that pulls them in, or pasting NVIDIA source with its header is not.
  Before adding any asset, check its composition arcs and asset-valued attributes for NVIDIA or vendor content;
  for NVIDIA code under Apache-2.0 (Isaac Sim's own source), keep its header and list it in the subproject's
  `THIRD-PARTY-NOTICES.md`, and tell the user first.
- **Privacy and portability: repo-relative paths only.** Never write an absolute path, a username, a home
  folder, or any other machine-specific location into a tracked file (docs, research reports, code
  comments, configs, harnesses). Use repo-relative paths (e.g. the `ise/isaac-sim` symlink to the
  Isaac Sim install), `${workspaceFolder}`-style variables, or a path computed from `__file__`. Refer to
  other repositories **by name only**, and to per-user locations generically (`~/.claude/`, "the session
  scratchpad"). Redact tool output (logs, tracebacks, probe output) before saving it in the repo.
  Check before finishing; this should print nothing:
  `git grep -nIE '[A-Za-z]:[\\/][Uu]sers[\\/]|/(home|Users)/[^/ ]+/|/mnt/[a-z]/[Uu]sers/' -- .`
- **Secrets and personal identifiers stay out of tracked files.** Treat the repository as public: whatever is
  committed stays in its history, forks, clones and pull requests after it is deleted. Passwords, API keys, tokens,
  private keys, connection strings with credentials, people's email addresses, real people's names, account names,
  hostnames, and internal IP addresses never go into a tracked file (code, configs, tests, fixtures, docs, saved
  logs, commit messages, PR text). Use placeholders (`<token>`, `<host>`, `user@example.com`), environment
  variables, or a gitignored local config instead, and redact tool output before saving it. When checking a secret,
  report whether it is set and its length, never its value. Commit with a no-reply author address (GitHub's
  `<id>+<handle>@users.noreply.github.com`). The organization's published contact address (package metadata) is
  the one allowed address. If a secret reaches a tracked file, stop and tell the user: it must be rotated, not only
  deleted. `.github/scripts/check-content.py` catches the common forms (token formats, private keys, passwords in
  URLs, home-folder and other absolute drive-letter or UNC paths, email addresses, and locally this machine's username, hostname and git identity) and,
  in the agent-facing docs, guidance attributed to a person or quoted in the first person.

## Ask first (in addition to your global defaults)

Stop and ask before:

- contradicting an entry in `docs/agents/Reference/decisions.md`;
- **editing testbed or scene USD files** (they are edited by the user; describe the change needed instead);
- adding a dependency (Python packages, Isaac Sim extensions, docs plugins, JavaScript, vendored or copied code,
  assets, models, fonts). **Check its license first, including everything it pulls in or bundles**: for a Python
  package run `python3 .github/scripts/check-licenses.py <package>` (it resolves the full dependency closure; the
  same policy `make` enforces), and read the package's own license files for libraries its wheel bundles (metadata
  can understate them). If anything isn't permissive (GPL, AGPL, LGPL, SSPL, MPL, EPL, non-commercial, proprietary,
  or unknown), **tell the user before adding it**: the license, what it would mean for what we ship, and the
  alternatives (an optional extra, another package). ADR-0025. The same applies to an asset or model added to the
  testbeds repository (its `AGENTS.md`);
- changing a stored format, a wire format, or a model schema in a way that changes generated-client
  fingerprints, unless the current task is exactly that;
- deleting files you didn't create in this session, or rewriting git history;
- committing, pushing, or opening PRs (unless asked).

These add to the global "finding an option is not permission to take it" defaults; they don't replace them.

## Environment (summary)

Details and commands: `docs/agents/Reference/dev-environment.md`.

- Isaac Sim is reached through the **`ise/isaac-sim` symlink** (gitignored; create it per checkout); Isaac Sim's
  extension search path points at `ise/exts`.
- **Set a checkout up** with `make dev` (Linux, WSL) or `dev.bat` (Windows) at the root (ADR-0041): the venvs, the
  links in the extension, the generated `ise/.vscode/settings.json` (from `settings.template.json` and the installed
  Isaac Sim; to change it, edit the template and re-run) and the record diff. It refuses without the symlink; re-run it freely.
- Lib tests: `iss/test.bat` (Windows) or `make -C iss test` (Linux); coprocessor tests: `make -C iscp test` (needs
  the lib wheel from a root `make`). **While developing, test only what you touch** (ADR-0047): one file or a `-k`
  expression with the subproject's dev venv, which `dev.bat` / `make dev` create with the package editable and pytest
  (`iss\venv-windows\Scripts\pytest iss\tests\control -k segment`, `iss/venv-linux/bin/pytest …`; the coprocessor's
  venv has the lib editable too; USD tests skip there). **When done, run the suite** of the subproject you changed
  (`iss/test.bat` / `make -C iss test`, `make -C iscp test`), or the root `make test` when the change spans
  subprojects. `ise/` has no suite of its own: its tests are Tier 3, so a change there ends with a **request** to the
  user to run Tier 3 before committing, said plainly in your closing message (green Tiers 1 and 2 prove nothing
  about the extension's code); run it only when asked, and report a missing run rather than blocking on it.
- **Tier 3, the real Isaac Sim, headless** (ADR-0042): `make isaac-test` (Linux) / `ise\isaac-test.bat` (Windows), from
  the checkout's `ise/exts` or a built zip (`ZIP=…` / the zip as argument). It needs a GPU, minutes, and ports
  8011-8014, so **agents run it only when asked**, once, after checking that no Isaac Sim is running and the ports
  are free (the `run` skill). A pass is stated in the PR or the release notes, never recorded in a file (ADR-0047).
- Offline (no Isaac Sim running): `pxr` from Isaac Sim's bundled USD libraries, or `usd-core` (the lib's `usd`
  extra, pinned to the record; the test venvs install it); offline harnesses, where a checkout has them, are local in
  `working/harnesses/` (gitignored).
- **The Isaac Sim environment record** (`ise/exts/amt.dtp.ise/config/isaac-sim.toml`, ADR-0036) states the one Isaac
  Sim version the service is built and tested against; `make isaac-record` / `ise\isaac-record.bat` regenerate it from
  the install behind the symlink, never edit it; the tests, the docs, the container and the extension read it. Details: `docs/agents/Reference/dev-environment.md`.
- Docs: `cd docs && make` (the public site, `public/` alone) or `make dev` (serves the developer site: `public/` +
  `agents/` as *Agent Docs* + `scratch/` as *Scratch Docs*; `docs/dev.bat` does the same with Windows' Python);
  otherwise on Windows run under WSL. Strict checks: `make check` (public; the root `make check` and CI run it) and
  `make dev-check` (developer site, by hand after editing `agents/`).
- **Venvs are named per OS** (ADR-0029): `venv-linux/` (makefiles, WSL, CI), `venv-windows/` (`.bat` scripts), and
  `venv-linux-test/` / `venv-windows-test/`. `clean` (make or `.bat`) keeps venvs; `distclean` (make or `.bat`) removes every venv, both OSes'. The
  coprocessor's venv in the extension is created on first start, never by the build (ADR-0030).
- **One version** (ADR-0035): `ise/exts/amt.dtp.ise/config/extension.toml`, read by `.github/scripts/read-version.sh`; the
  build writes it into a gitignored `VERSION` file per wheel and rewrites no tracked file; at runtime
  `amt.dtp.iss.__version__` / `amt.dtp.iscp.__version__` come from the package metadata (`0.0.0+unknown` when not
  installed) and the extension reads its `extension.toml`.
- Branching, versioning, releases: `CONTRIBUTING.md`.
