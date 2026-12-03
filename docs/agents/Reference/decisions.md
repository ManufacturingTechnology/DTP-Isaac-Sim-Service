---
title: 'Decisions (ADR log)'
audience: both
---

# Decisions (ADR log)

Architecture decision records for deliberate, non-obvious choices, especially ones a future agent
might be tempted to "fix". Add an entry whenever a real design fork is decided. Verify against the code;
may lag.

## How to use this file

- **Before reversing a deliberate design, read its entry.** If your change conflicts with it, surface
  the conflict and the entry's **Revisit if** condition to the user, rather than silently overriding or
  silently complying. Re-*evaluating* when an assumption has changed is healthy; re-*litigating* a
  settled decision without new information is not.
- Each entry: **Context · Decision · Alternatives · Revisit if · Confidence · Status**.
- **Confidence:** how firm the decision is (high: defend it; low: stay open). If the user decides
  something without stating confidence and it can't be inferred, ask.
- **Only decided entries live here** (Accepted, or Superseded-by-`<id>`). Proposed, deferred, or parked
  decisions, and details an agent chose that the user hasn't confirmed, stay in the user's local `Scratch/`
  until decided, even when the code already implements them; the specs mark such parts. On reversal, don't
  delete: mark the old entry Superseded and add a new one referencing it.
- Detailed rationale and sources are in `Specs/` (segment protocol, robot control, end-effector package,
  package validation) and the user docs (Asset Development).

---

## ADR-0001: Typed component models, compiled per API, with generated clients
- **Context:** Remote clients need typed models for a specific machine, Swagger needs real schemas, and bad
  input must be a 422, not a 500.
- **Decision:**
  - Each `AutomationComponent` builds dynamic pydantic models (`{Prefix}Actuals` / `{Prefix}Commands`, one
    field per transducer id), and each API compiles them into command and response frames.
  - The API serves a generated `models.py` client module: built-in models are imported, custom ones rendered.
  - Every generated module ends with **fixed aliases** (`Client`, `CommandFrame`, `ResponseFrame`,
    `CommandResponse`, `ComponentCommands`, `ComponentStates`, `ComponentConfigs`, `Configuration`), so client
    code survives a change of the API's title.
  - A schema **fingerprint** (sha256 of the canonical schema, documentation stripped) is checked when a
    client connects.
- **Alternatives:** LLM-generated clients (rejected); building models at client runtime from JSON Schema
  (doesn't work well); hand-written per-machine models.
- **Revisit if:** codegen can't represent a needed type, or pydantic changes break dynamic models.
- **Confidence:** High. **Status:** Accepted. See `Reference/control-apis.md`.

## ADR-0002: Frame-queue control API (one frame per physics step)
- **Context:** Remote control of simulated machines needs synchronized, deterministic application of
  commands.
- **Decision:**
  - Clients write **lists** of frames into a queue; each physics step applies one frame and publishes a
    response frame.
  - A batch is validated all-or-nothing (422 names the frame index); nothing of a bad batch is queued.
  - `clear` empties the queue; actuators keep their last commands.
  - `execute` is a separate blocking endpoint (rather than a `?wait` flag on write).
  - The stream is Server-Sent Events.
- **Alternatives:** direct writes per request.
- **Revisit if:** latency requirements outgrow a queue (e.g. a streaming servo mode).
- **Confidence:** High. **Status:** Accepted.

## ADR-0003: Frames carry deltas; an empty frame is a delay; unknown names are rejected
- **Context:** Clients should send only what changes, and be able to wait.
- **Decision:**
  - Every container level (component, transducer, joint) is optional; omitted or null means unchanged.
  - A single setpoint (joint position, pose, color) is atomic.
  - A frame with no commands takes one step (a delay).
  - All models use `extra="forbid"`, so a typo can't silently become a no-op delay; the API warns about
    custom models that allow extras.
- **Revisit if:** a protocol needs full-image frames (e.g. an adapter to a fieldbus).
- **Confidence:** High. **Status:** Accepted.

## ADR-0004: `step()` runs in `on_physics`; components and APIs are built in `on_play`
- **Context:** `on_update` can span zero or several physics steps; the config editor constructs
  behavior scripts while stopped, when articulations can't be built.
- **Decision:** Call `step(physics_time_step=…, timeline_time=…)` from exactly one behavior script's
  `on_physics`; construct components and APIs in `on_play`. Response frames carry `physics_timestamp`,
  `timeline_timestamp`, and `wall_timestamp`.
- **Confidence:** High. **Status:** Accepted.

## ADR-0005: Cyclic process data vs acyclic configuration
- **Context:** Fieldbuses (EtherCAT, CANopen, PROFINET, EtherNet/IP, IO-Link) and UR RTDE all separate
  cyclic process data from acyclic parameters. "Telemetry" names only the measurement direction (its
  counterpart is telecommand, ECSS).
- **Decision:**
  - Cyclic data is **process data** (the fieldbus term): routes `/process/read|write|clear|execute`,
    `/config/read|write`, `/stream`, under `/api/segment/`.
  - Schemas (process data and configuration) are **fixed while playing**; configuration *values* can
    change while playing.
  - Configuration is optional per transducer: `config_model_type` returns None by default, with
    `config_read()` / `config_write()`. One configuration model per transducer, not split by direction.
  - Large or irregular data (video, files) gets its own channel.
- **Revisit if:** a use case needs schema changes at runtime (then it needs a reconfiguration state, as
  fieldbuses do).
- **Confidence:** High. **Status:** Accepted.

## ADR-0006: Segment (sync domain), with an engine and a `SegmentApi`
- **Context:** The server plays the EtherCAT MainDevice role: one cycle, one frame per cycle, a sorted
  process image.
- **Decision:**
  - A **segment** is one synchronization domain: one frame per physics step, one writer per component.
  - `SegmentEngine` holds the queue, the process image, and `step()`; `SegmentApi` is its HTTP API.
  - Flexibility for distributed (CPPS) control comes from composing segments and services, not from
    loosening the cycle.
- **Confidence:** High. **Status:** Accepted.

## ADR-0007: Names: `AutomationComponent`, command / target / actual, `CoreApi`
- **Context:**
  - "Device" is nebulous and collides with CUDA's `device`; "Node" collides with OmniGraph; bare "Component"
    collides with USD `kind = component` and MTConnect `Component`.
  - IEC 60050-351 "command variable", Sercos "command value", and CiA 402 "target" / "actual value" name the
    directions; "setpoint" fits held values.
  - The API base hosts the server, composes API layers, and self-describes; "controller" would name the wrong
    side (the client is the controller).
- **Decision:**
  - **`AutomationComponent`** (OPC UA FX's term) is the class; "component" is the short word in prose. A
    component **owns its transducers exclusively**. Granularity is free: one component per machine, or one per
    smart sensor.
  - Frames carry **commands**; a joint command's value is a **target** (in prose); read-back values are
    **actual**. "Setpoint" is reserved for held values (a temperature, a configuration parameter). **State** is
    the supertype: a component's state = actuals + command readback + errors.
  - Methods use physical nouns: `actuator_write`, `actuator_read` (readback of commanded targets),
    `sensor_read`, `config_read`, `config_write`. Models use value names: `command_model_type`,
    `actual_model_type`, `config_model_type`.
  - Joint command models name their fields **`position`** and **`velocity`**, like the actual values ("target"
    is implied by being a command).
  - **`CoreApi`** is the machine-control core API (`/api/core/...`); its overlap with Isaac Sim's
    `isaacsim.core` naming is contained by the module path.
  - No deprecated aliases: there are no released users to protect.
- **Alternatives:** Device, Station, Node, Machine, Equipment; `target_position` / `target_velocity` (mirrors
  CiA 402 and USD `targetPosition`, but repeats what the command model already says); ServiceApi, EndpointApi,
  GatewayApi, BaseApi for the core.
- **Revisit if:** a model needs both a target and an actual value in one command (then the distinction must be
  in the field names).
- **Confidence:** High. **Status:** Accepted. Full name list: `Specs/segment-protocol.md` "Names".

## ADR-0008: Outbound `sequence`, `instance_id`, and a retransmission buffer
- **Context:** Streams can drop events or disconnect; clients need to know what they missed and
  continue from there.
- **Decision:**
  - Every response carries a server-assigned **`sequence`** (outbound only; distinct from the client's
    `frame_id`).
  - An **`instance_id`** changes whenever numbering restarts.
  - A small, fixed-size, configurable, optional **retransmission buffer** exists **only to repair or
    resume streams**: streaming is primary, and querying is for repair (the opposite of MTConnect, where
    querying `sample` is primary). The closest match is OPC UA's retransmission queue and Republish.
  - Details as in `Specs/segment-protocol.md`: SSE id `instance_id:sequence`, resume via `Last-Event-ID` or
    `?resume_after=`, `GET /api/segment/retransmit` by list (with `missing`) or range, `OUT_OF_RANGE` with an
    MTConnect-style header, heartbeats with `next_sequence`, the buffer size set in the constructor (0
    disables); per-component `status`, typed `SegmentError`s, configuration as a confirmed service, stream
    events `frame` / `config` / `error` / `status`.
- **Alternatives:** "replay" semantics (wrong intent); MTConnect-style query-first acquisition.
- **Confidence:** High. **Status:** Accepted.

## ADR-0009: Asset ports are assigned at the testbed level
- **Decision:** Every asset may default to the same port (8020). A testbed assigns the real ports
  through each script's configuration (`api_port`).
- **Confidence:** High. **Status:** Accepted.

## ADR-0010: The kinematics service: scene-free, uploaded solvers, port 8014
- **Context:** the robot kinematics API is to be a MoveIt-like service behind a REST API, usable by a controller
  without Isaac Sim, and independent of Isaac Sim's scene.
- **Decision (the user):**
  - `KinematicsApi` (`/api/kinematics/...`) is an Isaac Sim extension service, started and stopped with the
    extension, on its own port **8014** (`kinematics_service_port`), Swagger at `/api/docs`. It is an `ApiHost`,
    not a `CoreApi` (ADR-0024).
  - Clients create, list, and delete `CuMotionKinematicsSolver`s from uploaded URDF/XRDF files (in memory only;
    a registry separate from the testbeds' RobotAPIs), then call batch FK/IK, trajectory sampling (at a
    client-given dt, no execution), tool frames / TCP, self-collision, and other scene-free routes.
  - **Scene-free:** it works with no stage open and no simulation playing. Obstacles **from the USD stage**
    stay in process (the RobotAPI, ADR-0023); **library-neutral** obstacles that external libraries use and
    cuMotion accepts are accepted, with collision-aware planning and checks.
  - **Threading:** its own server thread handles requests **strictly one at a time**; each cuMotion call also
    holds the process-wide `CUMOTION_LOCK` shared with Isaac-thread users.
  - Limits are high by default (1024 solvers, 256 MiB per file, 1 000 000 items per batch, 10 000 000
    trajectory steps), and each can be `None` (no limit). A failure to start (e.g. port in use) is logged,
    shown in the extension's error window, and doesn't stop the extension.
- **Claude's choices** (confirmed by the user): one kinematics wire API (a `RobotApi` serves the same routes for
  its robots as **read-only** solvers, ids = robot ids, writes answer 409 `READ_ONLY`); routes per solver in the
  path (`/api/kinematics/solvers/{solver}/fk`); uploads as multipart or JSON (multipart needs
  `python-multipart`, which Isaac Sim bundles; without it multipart answers 415 and JSON works); the solver id is
  the optional `name`, else generated; extra routes (reachability, Jacobian + manipulability, path check,
  collision spheres, file download, service info); trajectory sampling reuses the RobotAPI's `compile_move`.
- **Evidence:** no cuMotion source states thread safety ❓; pybind11 doesn't release the GIL implicitly, and a
  probe found no errors across 8 threads × 200 iterations (MR-A1, UR10, Franka), so the design relies on its own
  locks. `kinematics_service_probe.py` (12/12): concurrent client requests ran one at a time with answers
  identical to serial; obstacles sent over the API block a straight move and a planned move avoids them; no
  `omni`, `pxr`, `carb`, `isaacsim`, or `warp` module was imported.
- **Alternatives:** a scene/world upload API coupled to USD (rejected by the user); threaded requests with
  per-solver locks; persistent solvers.
- **Revisit if:** one-at-a-time throughput is too low (then a worker per solver); cuMotion documents thread
  safety or releases the GIL; clients need per-request worlds or collision-aware IK.
- **Confidence:** High. **Status:** Accepted.

## ADR-0011: The RobotAPI compiles to segment frames at write time
- **Decision:**
  - TCP targets become joint frames when written; IK runs over the whole batch, rejecting it all-or-nothing.
  - Use batched solving where a backend offers it (parallel seeds plus continuity selection). cuMotion
    1.1.0a2 has no batched plain IK, so its backend solves sequentially with continuity seeding (≈ 28–80 µs
    per pose; `Reference/robots.md`).
  - TCP *definitions* belong to the `KinematicsSolver`; the RobotAPI owns *selection* and the cyclic values.
  - The robot stream is separate and carries the segment frame plus the kinematic data **in one message**.
  - Multi-machine synchronization: other components' commands pass through in the same rows.
  - The planner is part of the RobotAPI ("plan and move", ADR-0023), not a layer above it.
- **Confidence:** High. **Status:** Accepted. Compile details: `Specs/robot-control.md`.

## ADR-0012: End effectors: one solver per combination; XRDF fragments merged at load time
- **Context:** No standard exists for merging description fragments; practice is compose-before-solve
  (xacro + MoveIt configs, Drake model directives, SDFormat includes, per-combination cuRobo configs).
- **Decision:**
  - End effectors ship XRDF fragments, merged with the robot's XRDF at load time (Drake-directive-like).
  - The mount pose comes from the composition; names are prefixed; cross-boundary self-collision ignores are
    generated; the merged XRDF is written out.
  - One solver per combination, built ahead of time. Format: `Specs/end-effector-package.md`.
- **Claude's choices** (confirmed by the user):
  - **Separator `/`** (`g1/tcp`): cuMotion accepts `/`, `_`, `.`, and `:` in XRDF frame names (probe); `/` reads
    like a path. Configurable per combination set.
  - **Generated ignores:** each fragment's mount and one-hop frames ↔ the parent frame, the parent's URDF link,
    the links rigidly attached to it, **and the link across the joint that moves it** (as MoveIt's Setup
    Assistant disables adjacent links); when stacked on another fragment, ↔ that fragment's whole body. Without
    these, a probe's UR10 gripper sphere touched `wrist_2_link`.
  - **Spheres join the robot's collision geometry groups:** into a group with `spheres`, skipping a group that
    already clones it; a group made only of `clone`s gets an extra `<group>_end_effectors` group; a robot without
    spheres gets a `collision_spheres` group for world and self collision.
  - **Written out** deterministically by a small YAML emitter in the lib (no PyYAML dependency), with a header
    listing each source's SHA-256; an unchanged file isn't rewritten.
  - **Combinations** are declared in Python or a combinations file and **selected through the RobotAPI
    configuration** (`RobotConfig.combination`); switching resets the tool frame to the combination's active TCP.
  - **The kinematics service accepts fragments** (JSON `fragments` + `combination`, or multipart files).
- **Revisit if:** cuRobo runtime attachments make one solver per robot sufficient.
- **Confidence:** Medium-high. **Status:** Accepted.

## ADR-0013: The joint-jump check is velocity feasibility from URDF limits
- **Decision:** Reject a compiled path whose per-step joint change exceeds the URDF velocity limit × the
  physics step × a margin; joints without limits fall back to a configured absolute threshold.
- **Revisit if:** real trajectories show false rejections or missed flips. **Re-evaluate once real
  trajectories have run through it.**
- **Confidence:** Medium. **Status:** Accepted (`motion.trajectory.check_steps`, `RobotBinding.max_steps`).

## ADR-0014: Named pose models
- **Context:** Isaac Sim's own libraries disagree on quaternion order (USD, Isaac core, cuMotion, Isaac Lab use
  wxyz; Warp, ROS, and SciPy use xyzw), verified by probe.
- **Decision:** Classes, not aliases: `Vector3`, `Quaternion(w, x, y, z)` (normalized, zero rejected), `Pose`, a
  framed pose; converters `to_gf` / `to_wxyz` / `to_xyzw` / `from_rotvec`. No bare 4-element arrays
  (`ManipulatorRobotActuatorPose.from_numpy()` is the explicit numpy path).
- **Confidence:** High. **Status:** Accepted (`transducer.models.pose`).

## ADR-0015: Swagger examples and the D6 axis model
- **Decision:**
  - Constrained numeric fields carry `examples` (0 if allowed, else the midpoint, else the nearest bound),
    because Swagger UI otherwise shows the minimum.
  - The D6 actuator model's `axis` is a `Literal` of the driven axes.
  - `JointAxisActuatorModel` requires exactly one of position or velocity.
- **Confidence:** High. **Status:** Accepted.

## ADR-0016: Robot IK failure is silent by default
- **Decision:** `raise_when_unreachable=False` by default on the Lula and cuMotion actuators (behavior-script
  routines rely on silent skips); APIs that need failure reporting set it True. Through the RobotAPI an
  unreachable target is rejected at write time (422 `IK_UNREACHABLE`, nothing queued, no halt); the
  segment-level `IK_UNREACHABLE` + halt (ADR-0021) applies only to actuators with `raise_when_unreachable=True`.
- **Revisit if:** the Lula actuators are removed (expected) or the routines change.
- **Confidence:** Medium. **Status:** Accepted.

## ADR-0017: Agent knowledge base, Scratch, and personal reminders
- **Decision:**
  - Shared technical knowledge lives in `docs/src/Agents/` (tracked, hidden from the public docs build, one-way
    links); see `Agents/index.md`. Shared Claude machinery (`.claude/settings.json`, skills, hooks) is committed.
  - **`docs/src/Agents/Scratch/` is the user's local playground, gitignored on purpose:** exploration, drafts,
    plans, harnesses, and research in progress, worked out with the user before anything is committed. Settled
    results are **promoted** into tracked files (decisions here, designs into `Specs/`, as-built facts into
    `Reference/`, finished research into `Research/`, user-facing knowledge into the user docs). Scratch files
    are not listed in `AGENTS.md`, `CLAUDE.md`, or the tracked indexes; a tracked doc may cite one as a source but must stand
    on its own (a clone has no `Scratch/`).
  - No project management in the repo (no backlog, ledger, priorities, or owners); GitHub Projects and issues
    will handle task tracking. Agents' working plans stay local.
  - **Personal reminders live in each person's Claude memory**, never in repo files.
- **Confidence:** High. **Status:** Accepted; the paths changed 2026-11-04 (ADR-0045): the knowledge base is
  `docs/agents/`, Scratch moved to `docs/scratch/` (still gitignored), and the non-doc playground (probes,
  prototypes, harnesses, downloads) is the root `working/` folder. The rules above are unchanged.
  **Amended by ADR-0052** (2026-11-11): work and bugs are tracked as GitHub issues now.

## ADR-0018: Repository split
- **Decision:**
  - This repo holds the code.
  - Testbeds and demo assets live in `DTP-Isaac-Sim-Service-Alpha-Testbeds` (alpha).
  - **No tutorial or demo files in the docs** (the user, 2026-10-27): tutorial starting files live in the testbeds
    repository under `Assets/<name>/Tutorial/` (e.g. `AMT MR-A1`, its end effectors, and `AMT VM-A1` stripped to
    geometry and colors), demo scenes under `Demos/` (the cup scene: `Demos/cup-1/main.usd`). The user docs link
    to their raw GitHub URLs on `main` (the testbeds repository is public).
  - Later: per-testbed repos, shared git-based asset repositories, and build/bundle tooling.
- **Confidence:** High (direction); the tooling is future. **Status:** Accepted.

## ADR-0019: Docs lead the code; specs match the code
- **Decision:**
  - Two **leading** documents drive development: the **user docs** (`docs/src/` outside `Agents/`: the experience and
    workflow end users will have) and **`Agents/Specs/`** (the technical design behind it: formats, protocols,
    internals). Both are written with decided names, as if the design had landed.
  - **Specs match what is implemented**, with planned, deferred, and parked parts clearly marked; when code lands
    and differs, the docs are corrected to what was built, unless they have moved further ahead.
  - `Agents/Reference/` stays **as-built** (the agent's record of what the code does now), so the gap between
    "projected" and "built" is always findable.
  - Asset Development chapters are **one long page each**, building on each other.
- **Alternatives:** docs as-built only, with specs leading; docs matching the code with a separate design doc set.
- **Revisit if:** released users are confused by planned content (then publish versioned docs), or the docs drift
  too far ahead of the code to be useful.
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0020: Uploads enforce package validation
- **Decision:**
  - `validate_directory` (so `archive()`, `extract()`, `POST /environment/upload`, `POST /asset/upload`, and the
    client) **fails on any error-severity issue**, listing each (rule, file, line, path, fix). Warnings and info
    never fail.
  - The entry layer is `main` with **any USD extension** (`.usd`, `.usda`, `.usdc`, `.usdz`).
  - **No two USD files in one folder may share a name stem** (`USD-STEM-DUPLICATE`, error).
  - Non-portable paths in **`delete` list ops** don't fail (info, `PATH-DELETE-LIST-OP`): they don't affect
    loading.
  - The behavior-script loader's working-directory lookup is kept as is.
- **Alternatives:** warnings only during a transition; enforce only in CI and the packaging tool.
- **Revisit if:** too many existing testbeds are blocked, or the testbeds repo's `default.*` entry naming is
  adopted (open in the spec).
- **Confidence:** High (from the user). **Status:** Accepted. Details: `Specs/package-validation.md`.

## ADR-0021: A failed frame halts the segment's queue
- **Context:** If each component failed on its own and the queue went on, a trajectory would keep running after a
  command had failed (e.g. an unreachable robot target).
- **Decision:**
  - When any component fails to apply its part of a frame (status `failed`), the step finishes (the other
    components are still written and every component is read), the response frame records the failure with
    `halted: true`, and the segment **stops draining the queue**: remaining frames stay queued and actuators hold
    their last commands. Steps keep publishing response frames (`halted: true`), and configuration writes still
    apply.
  - The segment emits a `status` event (`halted`, `frame_failed`) and reports `halted` / `halt` in `info`.
  - The client **resumes** (`POST /api/segment/process/resume`) or **clears** the queue.
- **Alternatives:** continue; clear the queue on failure (loses the client's remaining plan without its consent); a
  per-component or per-frame policy (more to explain and test).
- **Revisit if:** halt-or-continue needs to be chosen per component, per frame, or per API, or a watchdog action
  is needed.
- **Confidence:** Medium. **Status:** Accepted. Details: `Specs/segment-protocol.md` § "A failed frame halts the
  queue".

## ADR-0022: Meters and degrees on the wire, for now
- **Decision:** The wire uses meters and degrees; solvers work in radians, converted at the boundary and stated in
  the schemas.
- **Revisit if:** the general wire-units decision is made (still open).
- **Confidence:** High (from the user) as an interim choice. **Status:** Accepted.

## ADR-0023: Collision-aware planning: a `MotionPlanner` used in process, and a `plan` move
- **Context:** "plan and move" in the RobotAPI with the scene as its world (ADR-0011, ADR-0010).
- **Decision:**
  - **Interface:** `MotionPlanner` (lib `motion/planning.py`) *uses* a `KinematicsSolver` and holds a world of
    library-neutral obstacles: `plan(start, goal or target, frame, attempt)` returns joint waypoints;
    `collisions(q)` / `check_path(q)` check configurations against the obstacles and the robot's own spheres;
    `set_obstacles(obstacles, base_pose)`. Backend: `CuMotionMotionPlanner` (extension `robot/planning.py`):
    cuMotion's graph-based planner (`plan_to_cspace_target`; JtRRT `plan_to_pose_target`) with a cuMotion `World`
    in the robot base frame. Its world comes from the stage through `stage_obstacles(stage, roots, exclude)`
    (Cube, Sphere, Capsule, Cylinder, Mesh colliders, meters), read on Isaac's thread by the behavior script.
  - **A `plan` move** (`PlanMove`: `joints` or `target`, velocity/acceleration scaling, `smooth`, `attempts`) in
    the RobotAPI's commands, plus `POST /api/robot/process/plan` (plan without queueing). Waypoints are timed as a
    **chain of synchronized ptp segments**, blended through the corners when `smooth`, and **every physics-step
    sample is collision-checked**: a blended chain that collides falls back to stopping at each corner; a plan that
    still collides is re-planned with another seed, up to `attempts` (3), then 422 `PATH_IN_COLLISION`. Other
    codes: `NO_PLANNER`, `PLAN_FAILED`, `START_IN_COLLISION`, `GOAL_IN_COLLISION`.
  - The binding holds the planner (`RobotBinding(planner=...)`, one, or one per end-effector combination).
- **Evidence:** cuMotion plans the UR10 around a 15 cm box in ≈ 1–6 ms (probe), ≈ 30 ms per attempt including
  planner creation; its own straight segments graze obstacles by < 1 mm (probe: −0.6 mm with one seed), hence the
  per-step check; planning releases the GIL, and `CUMOTION_LOCK` is held for the call.
- **Alternatives:** the cuMotion trajectory optimizer (smoother but needs tuning); timing the
  planner's dense path at constant speed (velocity jumps at the corners); trusting the planner's path without
  per-step checks.
- **Revisit if:** grazing makes re-plans frequent (add a safety margin), a smoother time parameterization is wanted
  (TOTG / cuMotion's `CSpaceTrajectoryGenerator`), or planning must not hold the lock.
- **Confidence:** Medium. **Status:** Accepted (not yet run inside Isaac Sim).

## ADR-0024: `ApiHost` below `CoreApi`
- **Context:** `CoreApi` is the core for *machine control* (assets, segment layering); the kinematics service
  provides no assets and isn't machine control, but shares the hosting pattern.
- **Decision (the user):** **`ApiHost`** (`lib/src/amt/dtp/ise/lib/control/host.py`) owns the common pattern:
  FastAPI + uvicorn on its own thread with its own asyncio loop, start/stop, `/api/docs`, `/api/redoc`,
  `/api/openapi.json`, error handling and logging, `add_router()`, and an optional bridge to Isaac's main loop
  (`run_coro_on_main_loop`). `CoreApi` and the Management API's `ManagementApi` are `ApiHost` subclasses;
  `KinematicsApi` is one too and never uses the bridge. `CoreClient` and `KinematicsClient` share `HttpClient`.
- **Claude's choices** (confirmed by the user): `start()` waits until the server accepts connections (≤ 10 s); the
  Management API keeps `run_coro_on_isaac_loop` as an alias and logs (doesn't raise) a failure to start. Verified in
  Isaac Sim: the Management API's docs on port 8012 come up.
- **Confidence:** High. **Status:** Accepted. See `Reference/threading-model.md`.

## ADR-0025: Apache-2.0, with a repo-level NOTICE crediting AMT
- **Decision (the user):**
  - The repo is licensed under Apache-2.0 (`LICENSE.TXT`); both Python packages declare `Apache-2.0`, the Apache
    classifier, and AMT as author (`technology@amtonline.org`).
  - A `NOTICE` file at the repo root names AMT - The Association For Manufacturing Technology (copyright
    2025-2026) as the origin. Apache-2.0 §4(d) requires distributed derivative works to carry its attribution
    notices; the licensing guidance asks for NOTICE to stay short and hold only required notices
    ([ASF licensing how-to](https://infra.apache.org/licensing-howto.html), V 2026-10-26). One NOTICE for the
    repo; no per-file headers.
  - Forks keep `NOTICE` as is and may add their own attribution below it (§4(d) allows additions that don't
    modify the license); it is not a template to fill in.
- **Alternatives:** MIT (shorter and GPLv2-compatible, but no patent grant and no NOTICE mechanism). The FSF lists
  Apache-2.0 as compatible with GPLv3 but not GPLv2 ([FSF license list](https://www.gnu.org/licenses/license-list.html),
  V 2026-10-26).
- **Packages:** both `pyproject.toml` files declare the license as an SPDX expression (`license = "Apache-2.0"`,
  `license-files = ["LICENSE.TXT", "NOTICE"]`, PEP 639; build floor `setuptools>=77`; the older table form and license
  classifier were deprecated with a 2027-02-18 deadline, changed 2026-10-27). The `lib` and `coprocessor` builds
  (`make build`) copy `LICENSE.TXT` and `NOTICE` from the repo root into the package folder for the build, so each
  wheel carries them in `.dist-info/licenses/` and its metadata says `License-Expression: Apache-2.0` (checked by
  building both wheels), then remove the copies; an editable install works without them.
- **Third-party content (the user, 2026-10-27, after a license audit):**
  - Only what we **ship** carries other people's license obligations; dependencies that users install (pip, NVIDIA's
    installer) stay under their own terms. Shipped today: paho-mqtt in the extension's `pip_prebundle`
    (redistributed under the Eclipse Distribution License 1.0, its BSD-style option) and the documentation site's
    theme assets. Each subproject has a `THIRD-PARTY-NOTICES.md` (`extension/`, `docs/`, `coprocessor/`, `lib/`,
    `container/`) with two sections: what its artifact **includes** and what it only **references**. The extension
    and docs builds copy theirs, with `LICENSE.TXT` and `NOTICE`, into the extension zip and the site.
  - The docs build excludes the theme's non-English search files (lunr-languages: MPL-1.1; wordcut: LGPL) from the
    site (`docs/hooks/exclude_theme_assets.py`, in `on_files`): the site is English-only, so the search worker never
    loads them (read in the worker; search checked in a browser).
  - `cascadio` (STEP import for trimesh; its wheel bundles OpenCASCADE, LGPL-2.1 with an exception, while declaring
    MIT) is the coprocessor's opt-in `step` extra, not a default dependency. Without it a STEP upload answers 422.
  - **License gate:** `make` (root) ends with `license-check` (`.github/scripts/check-licenses.py`): it installs the
    lib wheel with `server`, the coprocessor wheel, and the extension's prebundle requirements into a throwaway venv
    and fails on any license that isn't permissive, unless the package is in the script's reviewed list (certifi,
    numpy, scipy, each with its reason). `cascadio` is forbidden outright. CI runs `make`, so CI and local builds
    fail the same way.
  - NVIDIA's runtime (Isaac Sim, Kit, cuMotion) is required but never shipped; the install page says so. The
    container image is built locally from NVIDIA's image; `container/readme.md` notes, with the date, that NVIDIA's
    license doesn't permit redistributing Isaac Sim and links it: whether to share a built image is the user's
    call, not ours to forbid. The user accepts NVIDIA's EULA at run time (`ACCEPT_EULA` is no longer baked into the
    image).
  - The user docs carry no screenshots (removed 2026-10-27 to keep binaries out of git); only `docs/src/assets/`
    (banner, logo) remains.
  - The testbeds repository (`DTP-Isaac-Sim-Service-Alpha-Testbeds`) is Apache-2.0 for code **and** assets (the
    user, 2026-10-27, after weighing CC BY 4.0 for assets: Apache-2.0 has a patent grant and one license fits
    folders that mix scripts, generated clients, and USD; CC BY can be revisited for a media-only asset pack). Its
    `AGENTS.md` requires a provenance and license check, and a warning to the user, before anything is added.
  - **Independent review and cleanup (2026-10-27):** a second agent re-examined everything above (report in the
    licensing Scratch folder). Fixed the same day: a window-docking block in `ui/core.py` that had been taken from
    Isaac Sim's extension template without its Apache-2.0 notice (rewritten) and an unused class from the same source
    (deleted); vendor manual titles and controller command/option identifiers in the user docs (genericized);
    placeholder readmes, keywords and extension metadata; the `NOTICE` years; wrong or missing rows in the notices
    files (no `opentelemetry-api` in the closure; `material-design-color`, the unpkg shim and polyfill in the docs site;
    Roboto is served under OFL-1.1; `srl.spacemouse` carries an NVIDIA proprietary sub-notice; `spacenavd`); the
    container readme's NVIDIA note (the Additional license grants no distribution right; NVIDIA's Omniverse terms
    changed in 2026); a trademark statement on the install page; a docs footer with the license. Still open: whether
    "Isaac Sim" stays inside the product title (nominative use vs NVIDIA's brand guidance) and shrinking
    `container/build/user.config.json`.
  - **Docs site self-hosts its assets (the user, 2026-10-27):** Material's `privacy` plugin bundles Roboto (OFL-1.1),
    Mermaid (MIT) and the worker shim (MIT) into the site at build time, so a page view sends nothing to Google or
    unpkg (GDPR exposure of dynamic Google Fonts: LG München I, 3 O 17493/20). The GitHub API badge call (`repo_url`)
    stays. Details: `dev-environment.md`, "Docs".
  - **Contribution terms (the user, 2026-10-27):** inbound = outbound under Apache-2.0 §5, stated in `CONTRIBUTING.md`
    ("Licensing of contributions"), plus a Developer Certificate of Origin sign-off on every commit as a provenance
    attestation; no CLA (AMT needs no relicensing rights). Enforcement (the GitHub DCO app as a required check) is a
    repository setting, not yet configured.
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0026: Confidential and NVIDIA-owned content is kept out by rule and by check
- **Decision (the user, 2026-10-27):** an agent-enforced rule, broader than any one vendor: confidential or
  proprietary information (non-public vendor manuals and specifications, material covered by a nondisclosure
  agreement, customer or partner information, internal business information, personal data, credentials, unreleased
  product details) never enters a tracked file. Private sources may inform the design; tracked files carry only
  generalized conclusions. Research drawing on private sources stays in Scratch (`confidential: true`) until a
  sanitizing pass the user confirms. Standards are cited (body, number, edition, clause, link) with publisher
  attribution; paywalled standards are summarized, never reproduced. NVIDIA material is referenced, never included
  (ADR-0025). Rule text: `AGENTS.md`, "Vendor-confidential material stays out" and "NVIDIA material is referenced".
- **Enforcement, in layers (one script, `.github/scripts/check-content.py`):**
  1. **Agent hook:** PreToolUse on Write/Edit/MultiEdit/NotebookEdit (`.claude/settings.json`) blocks (exit 2) a write
     that would put a match into a file git would track, in this repo or a sibling repository (the testbeds
     repository) written from the same session. Gitignored paths (Scratch) are exempt.
  2. **`make content-check`,** part of `make all`, so CI runs it on every build; and an opt-in pre-commit hook
     (`.githooks/pre-commit`, `git config core.hooksPath .githooks`) that scans the staged versions.
  3. **Skills:** `flush` and `garden` include a confidentiality sweep before anything is promoted out of Scratch.
- **What matches:** generic confidentiality and export-control markings and the stamp of paid standards (in the
  script), NVIDIA copyright notices, `.mdl` files, and a **local denylist** of sensitive terms
  (`.claude/confidential-terms.txt`, gitignored, and `~/.claude/confidential-terms.txt`), which never enters git, so
  CI checks only the generic patterns. Reviewed exceptions go into the script's `ALLOW` with a reason.
- **Known gaps:** binary files (USD crate files, images, CAD) aren't scanned, and shell commands bypass the agent
  hook (not `make` or the pre-commit hook); the agent rules cover both. The 2026-10-27 review's probes added: archives
  and UTF-16 files are skipped; a hook error (e.g. bad JSON) exits 1, which Claude Code treats as non-blocking;
  the stamp list is uppercase-only (`Confidential`, `Proprietary`, `Restricted`, `Not for distribution` pass).
  Fixed since: hook commands run from `$CLAUDE_PROJECT_DIR` (a changed working directory made Python exit 2 and
  block every write), the hook reads stdin as UTF-8, and empty or invalid `re:` denylist lines are skipped with a
  warning. No secrets scanner in CI for now (the user, 2026-10-27).
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0027: `AGENTS.md` is the agent hub; `CLAUDE.md` imports it
- **Decision (the user, 2026-10-27):** the repository's agent guidance (map, routing, rules, ask-first list,
  environment) lives in `AGENTS.md`, the cross-tool convention read by many coding agents
  ([agents.md](https://agents.md/), stewarded by the Agentic AI Foundation under the Linux Foundation; V
  2026-10-27). `CLAUDE.md` holds only `@AGENTS.md` plus the Claude Code specifics (skills, hooks, memory). Claude
  Code reads `CLAUDE.md` and pulls in `AGENTS.md` through the import
  ([Claude Code memory docs, "AGENTS.md"](https://code.claude.com/docs/en/memory); V 2026-10-27). The testbeds
  repository uses `AGENTS.md` alone (it has no Claude-specific setup; Claude Code reads `AGENTS.md` when there is no
  `CLAUDE.md`).
- **Why:** contributors using other agents get the same rules without duplication; the Claude-only machinery stays
  out of the shared file. The skills' `SKILL.md` checklists are plain Markdown any agent can follow.
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0028: Native SpaceMouse support: a clean-room HID reader in the lib
- **Decision (the user, 2026-10-27):** replace the external `srl.spacemouse` extension with our own reader, written
  clean-room (no third-party SpaceMouse code read or copied) from the USB HID 1.11 specification and Usage Tables,
  Microsoft's SetupAPI and HID client documentation, and the Linux hidraw documentation; standard library only (no
  `hidapi`, whose compiled module is tied to the interpreter version), Apache-2.0.
  - **In the lib** (`amt.dtp.ise.lib.devices.spacemouse`), as a `SpaceMouse` class any program can use, so a device on
    one machine can later drive a remote Isaac Sim instance (`SpaceMouseState` is a pydantic model). The extension
    adapts it to camera navigation.
  - **Generic decoding** from each device's own HID descriptor (Generic Desktop / Multi-axis Controller; X/Y/Z,
    Rx/Ry/Rz; Button page), so every model is supported; `TESTED_DEVICES` in the code records what was actually
    tested, with OS and, on Windows, the driver bound to the device and the 3Dconnexion software present. Untested
    models are not listed (they work through the same path and are logged as untested).
  - **Backend selection is a code constant** (`SPACEMOUSE_BACKEND`, default `"native"`), not configuration: `srl`
    stays only until the user has verified the native backend, then is removed.
  - **3Dconnexion's driver is not required:** a laptop without it reads the device through Windows' generic HID
    driver (V, 2026-10-27); with 3DxWare installed, the device is bound to its `3dxhid` driver and shared reads still
    work (V).
  - Windows is tested first; Linux is implemented and unit-tested, to be checked on Linux hardware.
  - Package name `devices` (not `input`, which would shadow a built-in name); each backend owns its axis mapping and
    signs (the native mapping is derived from the HID axis meanings and is unverified until tested; srl keeps its
    verified mapping).
- **Confidence:** High (from the user); the native axis signs are unverified. **Status:** Accepted; native backend
  awaiting a hardware test.
- **2026-11-04:** the external backend was removed (the `srl` axis source, `SPACEMOUSE_BACKEND`, `SPACEMOUSE_COMPARE`,
  `ise/install-spacemouse.*`, its notices rows and `.gitignore` entry, the Install page's "Previous method" note): the
  native reader is the only implementation. **Status:** Implemented.

## ADR-0029: Venvs are named per OS; `clean` keeps them, `distclean` removes them
- **Context:** `lib/` and `coprocessor/` each had one `venv/` that both the Windows `.bat` scripts and the WSL
  makefiles wrote. Windows `clean.bat` deleted it (against the 2026-10-27 rule that venvs are kept), Windows Python ran
  `-m venv` over the Linux venv, and the extension's dev mode looked for a Windows layout inside a Linux venv. Each
  platform broke or deleted the other's venv (found 2026-10-28).
- **Decision (the user, 2026-10-28):** every venv in the repo is named for its OS: `venv-linux/` (makefiles, WSL, CI)
  and `venv-windows/` (`.bat` scripts); test venvs `venv-linux-test/` and `venv-windows-test/`. The coprocessor
  installed into the extension already used `venv-linux/` / `venv-windows/`; dev mode now uses the same folders.
  `clean` (make target or `clean.bat`) removes build outputs only; `distclean` (make target or the new
  `distclean.bat`) also removes **every venv, both OSes'** and the pre-ADR names (`venv/`, `venv-test/`, for older
  clones), so a distclean from either OS leaves a fresh checkout. The per-OS names protect the everyday commands
  (`clean`, `dev`, `test`) from clobbering the other OS's venv; distclean is deliberate and removes everything.
  Removing the other OS's venv works both ways (probed 2026-10-28: Windows `RD /S /Q` removes a WSL-created venv,
  symlinks included; WSL `rm -rf` removes a Windows venv). Test venvs were first named `venv-test-linux/` /
  `venv-test-windows/` and renamed the same day.
- **Alternatives:** one shared `venv/` (the problem); a venv outside the repo for each person (harder to find and clean).
- **Revisit if:** another OS needs its own venvs (macOS), or the Windows scripts stop being maintained.
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0030: The coprocessor's venv is created on first start, never at build time
- **Context:** the coprocessor runs in its own venv because its packages conflict with Isaac Sim's environment. The
  Windows build (`extension/build.bat`) installed `venv-windows` into the build folder after the zip was made, so it was
  never shipped (found 2026-10-28).
- **Decision (the user, 2026-10-28):** the build never creates `venv-windows/` or `venv-linux/` for the coprocessor;
  the extension ships the coprocessor's wheel and installers, and `app.py` runs `install.bat` / `install.sh` on the
  coprocessor's first start (and again if the venv or the package is missing). The build-time tooling is kept,
  separate and experimental: `extension/build-prebuilt-venv.bat` and the makefile's `package-prebuilt-venv` target,
  run by neither `build.bat` nor `make`.
- **Why:** the extension doesn't ship every package the coprocessor depends on; the whole build runs on Linux; and a
  venv records the absolute path of the Python that created it (`home` in `pyvenv.cfg`), so a venv built on the build
  machine may not point at a valid Python on the user's machine (Python's install location varies, especially on
  Windows).
- **Known cost:** the first start needs Python and network access, and the install (~2 minutes) runs during the
  extension's start-up, so Isaac Sim is unresponsive meanwhile. Accepted for now (the user, 2026-10-28);
  moving it off the main loop is a follow-up.
- **Revisit if:** a relocatable Python, or a check of the venv's Python on first start, makes a pre-built venv
  reliable.
- **Confidence:** High (from the user). **Status:** Accepted; **amended by ADR-0037** (2026-11-03): the first-start
  install is now the fallback path of the unbundled artifact only, and goes away with that artifact.

---

ADR-0031 to ADR-0043 record the repository structure and build design of `Specs/repository-and-build.md` (the
spec; accepted by the user on 2026-11-03; the design record is the local
`Scratch/build/plan-8-repository-structure-and-build.md`). The spec holds the rationale, the probes (**V**) and the
sources; each entry below points at its sections.

## ADR-0031: The lib is a dependency, not a copied subtree; `amt.dtp.*` is a namespace; the lib is `amt.dtp.iss`
- **Context:** the lib's source was copied into the extension (`amt.dtp.ise.lib`) and the coprocessor
  (`amt.dtp.iscp.lib`) at build time and linked in development: two import paths for one package, brittle links,
  and a fourth dotted level. The lib and the coprocessor shipped `amt/__init__.py` and `amt/dtp/__init__.py`, which
  stops several `amt.dtp.*` distributions from coexisting.
- **Decision (the user, 2026-11-02/03):** the lib is a declared dependency of the coprocessor and an installed
  package in the extension's `pip_prebundle`; no subproject reads a sibling's source tree (spec §2 R1–R3). `amt` and
  `amt/dtp` are PEP 420 namespace packages in every distribution: no distribution ships an `__init__.py` for them,
  and a wheel test asserts it (§3 N2). Names: the lib is `amt-dtp-iss` / `amt.dtp.iss`, the coprocessor
  `amt-dtp-iscp` / `amt.dtp.iscp`, the extension stays `amt.dtp.ise` as id and import package (§3 N1–N5). Imports
  are absolute. The extension's `title` names the product ("AMT DTP Isaac Sim Service (ISS)").
- **Alternatives:** keep the copy (two import paths, brittle links); a platform-neutral name for the lib now
  (rejected: ISS is Isaac-specific; a neutral core is extracted *then*, if ever, N3); the extension as `amt.dtp.iss`
  (rejected: two regular packages of one name can't both import, N5).
- **Revisit if:** a second simulation platform needs the lib's domain model (then extract a neutral core, N3).
- **Confidence:** High (from the user). **Status:** Implemented (phase 3, 2026-11-03).

## ADR-0032: The coprocessor imports only the lib's geometry models, the models it serves, the client types and logging
- **Context:** the coprocessor's HTTP API is engine-neutral, and a second engine (Unreal, Unity) might one day need
  the same coprocessor. Today it imports three modules from the lib (V).
- **Decision (the user, 2026-11-03):** rule C5 (spec §5.3): the coprocessor imports from the lib only the `geometry`
  domain, the models it serves, the coprocessor client types and `logging`; never `control`, `packaging`,
  `devices`, never `pxr`; enforced by a test. The name ISCP stays Isaac-specific; when a second engine exists, the
  shared models are extracted into a neutral package and the coprocessor renamed, not before.
- **Alternatives:** a neutral models package now (rejected: a third distribution to version and release for a
  consumer that doesn't exist).
- **Revisit if:** a second engine adapter is started.
- **Confidence:** High. **Status:** Implemented (phase 3, 2026-11-03: `iscp/tests/test_boundary.py`).

## ADR-0033: Subproject folders are named by acronym: `iss/`, `iscp/`, `ise/`
- **Context:** `lib/` names a kind, collides with "libraries folder", and says nothing about what the library is;
  renaming it alone would leave an asymmetry with `coprocessor/` and `extension/`.
- **Decision (the user, 2026-11-03):** `lib/` → `iss/`, `coprocessor/` → `iscp/`, `extension/` → `ise/`; `docs/` and
  `container/` unchanged; folder = package acronym, the vocabulary the docs use. Done in phase 3 with the import
  rename (spec §3, folder names). The symlink becomes `ise/isaac-sim`; the extension search path `ise/exts`.
- **Alternatives:** keep the descriptive names; distribution names as folders (`amt-dtp-iss/`); `client/`, `sdk/`,
  `python/` for the lib alone (wrong or still a kind).
- **Revisit if:** never, by intent: a second rename costs more than any name is worth.
- **Confidence:** High (from the user). **Status:** Implemented (phase 3, 2026-11-03).

## ADR-0034: The lib is pure Python
- **Context:** the lib lives in the extension's `pip_prebundle`, which Kit loads as plain folders (no compiler, no
  platform tag), and installs anywhere with `pip`.
- **Decision (the user, 2026-11-03):** the lib is one `py3-none-any` wheel, as an invariant (spec §5.1 L1). Compiled
  needs go to the coprocessor, or into an optional extra the extension never installs (`usd`, `dev`; L3).
- **Alternatives:** compiled extras in `pip_prebundle` (Kit can't install them).
- **Revisit if:** something must be compiled *inside* Isaac's process; that is a new decision then.
- **Confidence:** High. **Status:** Accepted.

## ADR-0035: One version in `extension.toml`; runtime versions from package metadata; the build rewrites no tracked file
- **Context:** the version was stamped into `__version__.py` / `__init__.py` files during `make` and reset to
  `0.0.0`, so the tree was dirty mid-build and nothing checked the coprocessor's version against the extension's.
- **Decision (the user, 2026-11-03):** `[package] version` in `extension/exts/amt.dtp.ise/config/extension.toml` is
  the one source, read by `.github/scripts/read-version.sh` only. The build writes it into the wheels through a
  gitignored build-time `VERSION` file; at runtime the lib and the coprocessor use `importlib.metadata`, the
  extension reads its own `extension.toml`. The extension logs the coprocessor's `GET /application/version` at start
  and warns on a mismatch (which can only happen in development) (spec §4 V1–V3).
- **Alternatives:** tag-driven versions (`setuptools-scm`; rejected: it inverts the release design, where the bump
  is the release); refusing a mismatched coprocessor (rejected: in every shipped zip the versions are equal by
  construction).
- **Revisit if:** a subproject is ever released on its own cadence.
- **Confidence:** High. **Status:** Implemented (phase 3, 2026-11-03; the coprocessor pins the lib through
  `iscp/setup.py`, which reads the same `VERSION` file).

## ADR-0036: The Isaac Sim environment record
- **Context:** the supported Isaac Sim version was stated in about fifteen tracked places and three disagreed;
  several pins exist only to match what Isaac bundles, and nothing checked them without Isaac in CI.
- **Decision (the user, 2026-11-03):** one machine-readable record, `config/isaac-sim.toml` next to
  `extension.toml`, **generated** from the install behind the `isaac-sim` symlink by `make isaac-record` and never
  typed (`make dev` / `dev.bat` only compare and print the diff). It holds the Isaac version line, Python, OpenUSD,
  `[bundled]` (exactly the lib's dependencies not shipped in `pip_prebundle`), and `[platforms]` with a per-platform
  `tested` / `untested` status, the one hand-edited part (it records a Tier 3 run; **dropped 2026-11-09, ADR-0047:**
  the record now lists the shipped platforms and nothing in it is hand-edited). Everything else derives from it
  or is tested against it: the `usd-core` pin, the lib's ranges, the container's base image, the docs (rendered),
  a generated pip constraints file, an extension warning at start, and Tier 3 (spec §6 I1–I5). Committing a changed
  record is the decision to support a new Isaac version; the procedure is the user docs page *Upgrading Isaac Sim*.
- **Alternatives:** keys in `extension.toml`; prose in the install page (the status quo); reading Isaac at test time
  (needs Isaac in CI).
- **Revisit if:** two Isaac versions must be supported at once (two records and a matrix).
- **Confidence:** High (from the user). **Status:** Implemented (phase 4, 2026-11-03: the generator
  `.github/scripts/isaac-record.py` with `make isaac-record` / `isaac-record.bat`, `--check` from `dev`, the
  constraints file, the Tier 1 tests, the docs hook, the container's `.env`, the extension's start-up warning; the first
  record says 6.2.0 / 3.12 / 25.11 with every platform `untested`; `Reference/dev-environment.md`). Tier 3's assertion
  (I4) is built in phase 8 (`make isaac-test`; its first run on Windows found Isaac 6.2.0, Python 3.12 and USD 25.11
  equal to the record); the `tested` statuses wait for green runs.

## ADR-0037: The coprocessor runs on Isaac's interpreter from a per-platform bundle; the first-start install is the fallback
- **Context:** ADR-0030 moved the coprocessor's venv to first start because a venv is not relocatable; that costs a
  ~2-minute install blocking Isaac's start-up and needs network access. Isaac ships a plain CPython with pip on every
  machine the extension runs on (V).
- **Decision (the user, 2026-11-03):** the build installs the coprocessor's wheel closure for each platform into
  `coprocessor/site-<os>-<arch>/` inside the extension from downloaded wheels (`pip download --platform`, `pip
  install --target`), on the one Linux build host, without compiling; the extension launches the coprocessor with
  Isaac's own interpreter under `-I -S` with that folder on its path (spec §7.2 C1–C2; proven end to end on Windows
  and cross-installed in both directions, V). Launch precedence: the dev venv when the dev setting is on; the bundle
  for the running platform when present; otherwise today's first-start install (ADR-0030, amended: it is now the
  fallback of the unbundled artifact, with its `install` / `run` scripts unchanged, C4). The bundle's license review
  is accepted (§7.4): unmodified wheels redistributed with their license files, generated notices covering the
  native code inside them (OpenBLAS, the GCC runtime libraries, FreeType's credit line, Clipper2 / oneTBB /
  nanobind, the Microsoft Visual C++ runtime on Windows).
- **Alternatives:** bundles only (rejected for now: no fallback while they are new); a PyInstaller executable
  (rejected: it bundles only on the OS it runs on, needs hooks for the scientific stack, and is a second packaging
  path; its license is not the obstacle); a venv created from Isaac's Python on first start.
- **Revisit if:** Isaac's interpreter proves unusable on a platform, or the coprocessor is shipped without Isaac.
- **Confidence:** High (from the user). **Status:** Implemented (phase 5, 2026-11-03: `ise/makefile` `bundle-%`
  with the wheel cache `ise/build/wheels/`, `ise/launch.py`, the precedence in `coprocessor/app.py` with the
  interpreter from `sys.prefix` as Kit's own pipapi does, the notices from `ise/notices-extra.toml`; the experimental
  prebuilt-venv tooling deleted; `Reference/dev-environment.md`). Verified outside Kit on Windows from the built zip;
  the Linux and aarch64 bundles are built and unrun until the user's Tier 3.

## ADR-0038: Platform artifacts are `<os>-<arch>`; four extension zips; an untested platform is marked in the record
- **Context:** the bundle makes the extension zip platform-specific; Isaac Sim 6.2 ships for Linux x86_64, Windows
  x86_64 and Linux aarch64 (DGX Spark only); nobody here has the aarch64 hardware.
- **Decision (the user, 2026-11-03):** `amt_dtp_ise-<v>-linux-x86_64.zip`, `-windows-x86_64.zip`,
  `-linux-aarch64.zip` (bundled), and `amt_dtp_ise-<v>.zip` (unbundled: no suffix, builds as today, the fallback and
  the path for platforms without a bundle). `aarch64`, not `arm64`. Venvs stay per OS (ADR-0029): a venv is never
  cross-built. The aarch64 zip ships from the first release, marked `untested` in the record's `[platforms]`,
  rendered on the Install page and warned at start, never flagged in the file name (**the mark was dropped
  2026-11-09, ADR-0047:** the release notes say which platforms were run). Removal rule for the unbundled
  zip: three consecutive releases with Tier 3 passes on every bundled platform and no bundle issue, then one change
  with an ADR (spec §7.3).
- **Alternatives:** one zip carrying every platform (≈ 230 MB); `arm64`; `venv-aarch64`; withholding aarch64 until
  tested; a "testing" flag in the artifact name (it would have to be removed later, renaming the artifact).
- **Revisit if:** Isaac adds a platform, or the removal rule is met.
- **Confidence:** High (from the user). **Status:** Implemented (phase 5, 2026-11-03: the four zips, the one platform
  list in `isaac-record.py --platforms` read by both makefiles and CI's artifact assertion, the container's `ASSET`
  defaulting to the Linux x86_64 platform zip).

## ADR-0039: One Linux x86_64 build; the `.bat` scripts are for development only
- **Context:** `build.bat` and the makefiles were two build implementations; every platform's bundle is downloaded
  wheels unpacked into a folder, which pip does for any platform from any host (V).
- **Decision (the user, 2026-11-02/03):** `make` at the root (CI on `ubuntu-latest`, WSL on Windows) builds every
  artifact for every platform; no Windows or Arm runner; `build.bat` goes away; `dev.bat`, `clean.bat`,
  `distclean.bat` stay (spec §8 B1–B5). The root makefile orchestrates in dependency order from clean inputs; the
  artifact list is the allowlist.
- **Alternatives:** a Python build driver native on both OSes (rejected for now: `make` is documented and works).
- **Revisit if:** anything in the build must run on the target platform (compilation, PyInstaller).
- **Confidence:** High (from the user). **Status:** Implemented (phase 5, 2026-11-03: `ise/build.bat` and
  `ise/build-prebuilt-venv.bat` deleted; `ise/distclean.bat` added for the wheel cache; `iss/build.bat` stays as the
  WSL wrapper that `iss/test.bat` uses to get a wheel, not a Windows build).

## ADR-0040: The license policy has two scopes; `usd-core` passes with a reviewed entry
- **Context:** `check-licenses.py` (ADR-0025) accepted SPDX ids from `ALLOWED` plus `REVIEWED` entries, and its
  numpy/scipy notes said "we don't redistribute it", which ADR-0037 makes false; `usd-core`'s license is
  `LicenseRef-TOST-1.0`, not an SPDX id.
- **Decision (the user, 2026-11-03):** P1, everything we depend on passes the check, extras included (`make check`
  runs it over the lib with every extra, the coprocessor, the docs tooling); P2, everything we redistribute also
  gets its notices, generated by the build from the wheels' metadata plus a tracked file for the native code
  inside wheels. `usd-core` (TOST-1.0: Apache-2.0 with a narrower trademark clause, V from the wheel) is acceptable
  with a `REVIEWED` entry; `LicenseRef-` ids never enter `ALLOWED` (not stable identifiers); the Microsoft Visual
  C++ runtime inside numpy's and manifold3d's Windows wheels gets a `REVIEWED` entry (redistributable unmodified
  under Microsoft's Distributable Code terms). `usd-core` is the lib's `usd` extra, pinned to the record, never a
  hard dependency, never in an artifact (spec §5.4, §7.4).
- **Alternatives:** adding `LicenseRef-TOST-1.0` to `ALLOWED`; exempting extras from the check.
- **Revisit if:** the `usd` extra is ever shipped in an artifact (then its attribution obligations apply).
- **Confidence:** High (from the user). **Status:** Implemented: P1 and `usd-core` in phase 4 (2026-11-03:
  `REVIEWED["usd-core"]`, `make check` over `amt-dtp-iss[server,usd,dev]`, `amt-dtp-iscp[dev]`, the prebundle and docs
  requirements under the record's constraints; the lib's `usd` extra pinned to the record); P2 in phase 5 (same day:
  `check-licenses.py --installed` per bundle, the numpy and scipy notes rewritten for redistribution,
  `REVIEWED_NATIVE["msvcp140.dll"]`, `generate-notices.py` with `ise/notices-extra.toml` and `make notices-check`).

## ADR-0041: VS Code settings are generated from Isaac's own, with a tracked template; a root workspace file
- **Context:** the hand-maintained `settings.windows.json` / `settings.linux.json` listed 657 Isaac paths, 417 of
  which no longer existed in the installed Isaac (V); Isaac ships its own generated `.vscode/settings.json`.
- **Decision (the user, 2026-11-03):** `make dev` / `dev.bat` write `ise/.vscode/settings.json` (gitignored) by
  merging a tracked `settings.template.json` (our paths and keys, the custom entries kept) with Isaac's list
  prefixed `isaac-sim/` and the per-OS interpreter; the two hand-maintained files are deleted; a tracked root
  `DTP-Isaac-Sim-Service.code-workspace` lists the subprojects (spec §9 D3–D4).
- **Alternatives:** the hand list (stale after one upgrade); `pyrightconfig.json` (same data); a venv whose `.pth`
  lists Isaac's paths (kept as a later refinement).
- **Revisit if:** Isaac stops shipping its settings file.
- **Confidence:** High (from the user). **Status:** Implemented (phase 6, 2026-11-03: root `make dev` / `dev.bat`,
  `.github/scripts/vscode-settings.py` with `ise/.vscode/settings.template.json`, the root
  `DTP-Isaac-Sim-Service.code-workspace`; the two hand-maintained files deleted; as-built in
  `Reference/dev-environment.md`, "Development setup"). The Pylance ❓ is closed: `python.analysis.*` settings are
  `resource`-scoped (V, the installed Pylance manifest), so each folder of the workspace keeps its own.

## ADR-0042: Test tiers; Tier 3 runs on a developer machine, never in CI; the container is a deployment
- **Context:** most of the code can be tested without Isaac; the real Isaac run needs a GPU and minutes; the
  organization has no local runners, and GitHub's hosted GPU runners cost money and a plan tier.
- **Decision (the user, 2026-11-03):** Tier 1 (pure Python) and Tier 2 (`usd-core` from PyPI pinned to the record)
  run on every PR; Tier 3 (`make isaac-test`: the extension loads, the lib imports from `pip_prebundle`, the
  coprocessor starts from the bundle, the record matches) runs on a developer machine with the symlink, by a human
  or by an agent only when asked, per platform, before a release. No CI for it, no container tie-in; the container
  is the reference Linux deployment (spec §11–§13).
- **Alternatives:** a self-hosted GPU runner (none exist); GitHub's hosted GPU runners through the container
  (evaluated 2026-11-03, ≈ $1 per run, set aside; the numbers are in the Scratch plan).
- **Revisit if:** the organization gets GPU runners, or releases become frequent enough that manual Tier 3 slips.
- **Confidence:** High (from the user). **Status:** Implemented (phase 8, 2026-11-03: `make isaac-test` /
  `isaac-test.bat` with `.github/scripts/isaac-test.py` and `isaac-test-kit.py`, the `run` skill, the release
  checklist on the Contributing page; `Reference/dev-environment.md` "Tests" › Tier 3). First run on Windows: 10 of
  11 checks pass; the lib's `__version__` is unknown under Kit's fast importer (a lib fix is pending), so every
  platform stays `untested`. **Since 2026-11-04:** the lib reads its version from the `.dist-info` beside the
  package when the metadata lookup fails, and every check passes on Windows, from the checkout and from the
  Windows platform zip (2026-11-04, 2026-11-09). **Amended 2026-11-09 (ADR-0047):** Tier 3 is a best effort asked of
  every contributor before a PR into `main`, not only a release step; no status is recorded.

## ADR-0043: `CONTRIBUTING.md` is a pointer; the docs are the source
- **Context:** `CONTRIBUTING.md` held the branch model, versioning, release procedure and rulesets, with relative
  links that break when rendered into the site; the docs are versioned, embedded offline and strict-checked.
- **Decision (the user, 2026-11-03):** the content moved verbatim to *Extension Development › Contributing*;
  `CONTRIBUTING.md` keeps its purpose line, the links and the contribution-licensing section (which GitHub readers
  need where GitHub shows it) (spec §10 T2). Done 2026-11-03.
- **Alternatives:** a *Branching and Releases* page (rejected: "Contributing" is what GitHub and contributors call
  it).
- **Revisit if:** GitHub renders docs-site links in its contributing flows.
- **Confidence:** High (from the user). **Status:** Accepted.

## ADR-0044: Extension zips unpack to a versioned folder
- **Context:** every extension zip unpacked to `amt.dtp.ise/`, so a second version could not sit in the same
  extension search folder: upgrading meant deleting or renaming the installed folder first, and a release could not
  be tried next to the one in use. Kit keeps its own extensions as `<id>-<version>` folders (`ise/isaac-sim/extscache/`,
  e.g. `omni.kit.window.extensions-1.7.0+187cf21b`), takes the version from `extension.toml` ("Can also be part of
  folder name, but ignored there": [Kit manual, Extensions in-depth](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/latest/guide/extensions_advanced.html), "Extension Id"), names the extension
  `<name>-<version>` (`ise/isaac-sim/kit/kernel/py/omni/ext/_impl/__init__.py`, `get_extension_name`; the discovery
  itself is C++, not read ❓), and its Extension Manager (`omni.kit.window.extensions` 1.7.0: `ext_components.py`,
  `ext_info_widget.py`, `ext_controller.py`) lists every installed version of one name, enables one at a time
  (toggling a version switches the others off; solving fails on the conflict otherwise) and autoloads an exact id
  (`/persistent/app/exts/enabled`). Details: `Reference/dev-environment.md`, "Several versions of the extension side
  by side".
- **Decision (the user, 2026-11-04):** every extension zip's root folder is `amt.dtp.ise-<version>`, `<version>`
  being the `extension.toml` version string exactly (`amt.dtp.ise-0.1.0-alpha.4`); the checkout's folder stays
  `ise/exts/amt.dtp.ise`. `ise/makefile` zips through a symlink of the versioned name in `ise/build/zip/`;
  `isaac-test.py` finds the versioned folder in an unzipped zip and still enables by name (one folder on the path);
  the container unzips as before. **Costs:** each installed version carries its own coprocessor bundle (about 250 MB
  unpacked), so old folders are deleted by hand; two versions must never be enabled together (the Manager prevents
  it; every version serves ports 8011-8014); Kit pins autoload to the exact id, so after an upgrade the new version
  is enabled and autoloaded again by hand; with the checkout's `ise/exts` and an unzipped release both on the search
  path, `--enable amt.dtp.ise` leaves the choice to Kit's version ordering (pre-releases after stable; untested among
  ours ❓), so developers pin with `--enable amt.dtp.ise-<version>`.
- **Alternatives:** the unversioned folder (rejected: one version per search folder, no side-by-side trial, a rename
  by hand on every upgrade); a versioned folder in the checkout too (rejected: a checkout is one version already, and
  every script, doc and the VS Code template name `ise/exts/amt.dtp.ise`).
- **Revisit if:** Kit starts reading the version from the folder name, or the zips gain a tag
  (`<name>-<tag>-<version>`).
- **Confidence:** High (from the user). **Status:** Implemented (2026-11-04).
- **2026-11-09:** the versioned folder is discovered: Tier 3 on Windows unzipped the `windows-x86_64` zip to
  `exts/amt.dtp.ise-0.1.0-alpha.4/` under `--ext-folder` and Kit registered `amt.dtp.ise-0.1.0-alpha.4` from it (11 of
  11 checks passed); Kit's `get_extension_name_and_version` splits the folder name as expected, and the install's
  `exts/` is in the app's `app.exts.folders` and in the folders Kit logs at start. The user's "not shown in the
  Extension Manager" is the Manager's default `@feature` search (an extension in a collection folder lists under the
  `NVIDIA` tab, which that filter hides) rather than discovery; the Install page's note says so. **Confirmed by the
  user in the GUI the same day:** the versioned folder is listed and loads. Evidence: `Reference/dev-environment.md`,
  "Several versions of the extension side by side".

## ADR-0045: Documentation folders: public, agents, scratch; a root working folder
- **Context:** the user docs and the agent knowledge base shared one MkDocs tree, `docs/src/`, with the knowledge
  base at `docs/src/Agents/` kept out of the public site by an `exclude_docs` rule and the gitignored playground
  nested inside it (`docs/src/Agents/Scratch/`). What is published (online and embedded in the extension) was a
  subset of a folder by configuration, not by layout: a public page could link into `Agents/` and only a hook
  warning caught it, the knowledge base's folder was capitalized to serve as a nav label, and agents' non-doc
  working files (probes, prototypes, harnesses, downloads) had no home but Scratch, inside the docs.
- **Decision (the user, 2026-11-04):** three sibling trees under `docs/` and one root folder:
  - `docs/public/`: the user docs, the only input of the public build (`mkdocs.yml`, `docs_dir: public`), published
    online and embedded in the extension;
  - `docs/agents/`: the agent knowledge base (`index.md`, `Reference/`, `Specs/`, `Research/`), tracked, rendered
    only by the developer build;
  - `docs/scratch/`: the local, gitignored working docs (ADR-0017's Scratch, moved out of the knowledge base);
  - `working/` (repo root): agents' non-doc working files, gitignored except a tracked `README.md` that names its
    folders (`probes/`, `prototypes/`, `harnesses/`, `scratchpad/`).

  The developer build (`make dev` / `dev.bat`, `mkdocs.dev.yml`) renders all three docs trees from a gitignored
  staging tree `docs/.dev/docs/` that the hook `docs/hooks/dev_stage.py` assembles before every build (`public/` at
  the root, `agents/` as `Agent Docs/`, `scratch/` as `Scratch Docs/`; copies, not links, so it works on Windows and
  the live reload sees edits; the hook watches the sources instead of the stage). Its navigation ends with the two
  root-level entries *Agent Docs* and *Scratch Docs*, after the public chapters; the public build contains `public/`
  alone. The one-way link rule (public never links to agents or scratch) is now physical: a public page cannot
  reach the other trees inside its `docs_dir`. Spec: `Specs/documentation-structure.md`; user docs: *Extension
  Development › Documentation*.
- **Alternatives:** keep `src/Agents/` with `exclude_docs` (rejected: publication by configuration, a nested
  playground, no place for non-doc work); a separate MkDocs site for the agent docs (rejected: agent pages link to
  user pages by relative path, which one site resolves and strict-checks, and two sites would double the tooling);
  symlinks instead of a staged copy (rejected: Windows file symlinks need privileges, and the watcher would not see
  edits through them on every platform); a MkDocs plugin for multiple docs dirs (rejected: a dependency for what a
  hook and `docs_dir` already do).
- **Revisit if:** MkDocs grows a multiple-`docs_dir` option, or the agent docs need their own published site.
- **Confidence:** High (from the user). **Status:** Implemented (2026-11-04).

## ADR-0046: Quality tools are configured but opt-in; enabling one means fixing its findings first
- **Context:** `make lint` (ruff and mypy, the only quality tools) was deliberately kept out of `make check` because
  the code did not pass it (2026-11-03: 87 ruff findings and 647 `mypy --strict` errors in the coprocessor alone),
  and the spec's B5 ("ruff and mypy run by `make check`") waited for a refactor nobody had scheduled. Meanwhile
  nothing measured dead code, security patterns, docstrings, complexity, known vulnerabilities, undeclared
  dependencies, the package boundaries (two hand-written tests), or test coverage, and a coding-style spec was still
  an unconfirmed draft (two style populations in the code; its ruff rules would pre-empt the user's decisions).
  Every candidate tool went through `.github/scripts/check-licenses.py`: ten passed (ruff, mypy, vulture, bandit,
  interrogate, radon + xenon, pip-audit, deptry, import-linter, coverage + pytest-cov, plus pytest-timeout); three
  were rejected by the policy (codespell GPL-2.0, pylint GPL-2.0 with LGPL astroid, hypothesis MPL-2.0; V by probe,
  2026-11-04).
- **Decision (the user, 2026-11-04):** the tools are **installed (the `dev` extras), configured in one place each
  (root `ruff.toml`, `pyproject.toml`, `.importlinter`; per-package `[tool.*]` sections), and runnable
  (`make quality`: every tool, report only, never fails; `make quality-<tool>`: one tool, fails on findings;
  `quality.bat` on Windows), but none is enforced**: `make check` depends only on the tools named in the root
  makefile's `QUALITY_ENFORCE`, empty by default, so CI is unchanged. **Enabling a tool means fixing its findings
  first** (or, for interrogate and coverage, deciding the threshold): the tool joins `QUALITY_ENFORCE` in the same
  change that brings its count to zero, never before, so the build stays green at every commit and agents can be set
  loose on a tool's findings as a task of its own. The ruff rule set is the conservative subset that does not
  pre-empt the style spec; the rules the draft says must stay off are in `ruff.toml`'s `ignore` with a reason each,
  so the open decisions are visible in the config, and the set changes when the spec is confirmed. The baseline
  counts of 2026-11-04 are on the Code Quality page. One exception is active: pytest-timeout (300 s per test) in
  `make test`, a hang guard, not a finding. The hand-written boundary tests stay next to the import-linter contracts.
- **Alternatives:** enforce now (rejected: every build would fail until a refactor the user does not want now;
  enforcing a provisional rule set would make the style decision by default); no tooling until the style spec is
  confirmed (rejected: the tools' configuration and the baseline are independent of the spec, and the numbers are
  what the decision needs); a separate `lint` CI job that is allowed to fail (rejected: a check that cannot fail is
  noise, and `make quality` gives the same report on demand).
- **Revisit if:** the coding-style spec is confirmed (the ruff set and `ignore` list change with it; a custom
  AST check for member order and module-level constants may join), a tool reaches zero findings (enable it), or a
  rejected tool changes its license.
- **Confidence:** High (from the user). **Status:** Implemented (2026-11-04).

## ADR-0047: Test policy: Tier 3 is a stated best effort, never a gate or a recorded status; agents test what they touch
- **Context:** the record's per-platform `tested` / `untested` status (ADR-0036, ADR-0038) needed a human to flip it
  after a Tier 3 run from each platform's zip, but not everyone can run Windows, Linux x86_64 and a DGX Spark; a
  status nobody flips says "untested" forever and reads as a defect. Tier 3 takes minutes and a GPU, so agents running
  it routinely would slow development badly, and the full suites run on every change for the same reason. `ise/` has
  no test suite (its tests are Tier 3), while 14 of its 45 modules import no Isaac module and the offline harnesses
  already run most of the rest with Isaac stubbed.
- **Decision (the user, 2026-11-09):**
  - **No per-platform tested status.** The record lists the platforms the extension ships for (a top-level
    `platforms` list from the generator's `PLATFORMS`; nothing hand-edited); the extension warns at start only on a
    platform not in the list; the Install page says in prose that the maintainers develop and test on Windows and
    the Linux packages are built the same way. Which platforms a Tier 3 run covered is stated in the PR (the PR
    template asks) or, for a release, in the release notes.
  - **Tier 3 is a best effort asked of the contributor**, from the checkout before a PR into `main` on the platforms
    they have, and from each platform zip someone can run before a release. Never a gate: a PR is not held for a
    platform nobody can run. Not a CI job (ADR-0042 stands).
  - **Agents never run Tier 3 unasked and never treat it as a block:** an agent whose change touches `ise/` asks the
    user to run it before committing, as a request in its closing message.
  - **Agents test what they touch while developing** (one file or `-k` from the subproject's dev venv), then run
    the suite of the subproject they changed, or the root `make test` when the change spans subprojects, as the
    final pass.
  - **Extension tests at Tiers 1 and 2 are deferred** until the lib/extension refactor moves the Isaac-free code
    into the lib, where it is tested as it lands; the stub-based checks of the offline harnesses are the seed of an
    `ise/tests/` suite for what stays.
- **Alternatives:** keep the status as information only, flipped when someone happens to run from a zip (rejected:
  it still needs a hand edit and still misleads when nobody does); a status per release in the notes only (chosen);
  a Stop hook that detects `ise/` changes and warns (rejected: a rule in `AGENTS.md` is enough).
- **Revisit if:** GPU runners appear (then Tier 3 becomes a CI job and the statement is automatic), or a release
  ships broken on a platform nobody ran.
- **Confidence:** High (from the user). **Status:** Implemented (2026-11-09: the generator, the record, the extension's
  reader, the Tier 3 scripts, the docs hook, the lib's record test, `AGENTS.md`, the `run` skill, the Install,
  Repository Structure, Build and Release, Contributing and Upgrading pages, `.github/pull_request_template.md`).

## ADR-0048: The lib/extension refactor: the Isaac-free code moves to the lib, with tests; the services stay
- **Context:** ADR-0047 deferred extension tests until the Isaac-free code moved to the lib, where plain Python
  tests it. The audit of 2026-11-03 (E1, ADR-0031) found three pure-Python extension modules; read per class, three
  Isaac-bound modules also held pure cores (the coprocessor launcher, the behavior script loader, the transducer
  declarations). Plan 10 (local Scratch) mapped the moves and splits; every phase was approved, with the services kept in
  the extension.
- **Decision (the user, 2026-11-10; the shape by Claude, open to review):**
  - **Two lib domains from the extension:** `iiot` (`mqtt`, the renamed `iiot/core.py`; `mtconnect`) and
    `coprocessor` (`launcher`; the HTTP client stays in `client.coprocessor`). Two modules split out of Isaac-bound
    ones: `packaging.scripts` (`BehaviorModel`, `ModuleLoader`) and `control.transducer.declarations` (the
    interfaces `TransducerBase` / `SensorBase` / `ActuatorBase`, `transducer()` / `ref()` / `asset()`,
    `DeclarativeComponentBase`). A module moves with its tests.
  - **`paho-mqtt` is a dependency of the lib** (`>=2.1,<3`; EPL-2.0 OR BSD-3-Clause, the policy takes the BSD
    branch, `check-licenses.py` OK), not an extra: `pip install amt-dtp-iss` then serves every client program. The
    extension keeps shipping it in `pip_prebundle`, so the record's `[bundled]` is unchanged.
  - **The launcher is injected, not Isaac-aware:** `CoProcessorLauncher(application_folder, platform, interpreter,
    terminate_port=None)`; the extension's `CoProcessorApplication` subclass supplies the folder beside the
    extension, the record's platform, Isaac's interpreter and, on Windows, the `psutil` port cleanup. `psutil` is
    not a lib dependency.
  - **The transducer classes keep their names in the extension:** `Transducer` (the prim), `Sensor` and `Actuator`
    are the extension's, each the lib's base plus `Transducer`, so no transducer subclass and no behavior script
    changes; `AutomationComponent` builds on the lib's `DeclarativeComponentBase` and re-exports `transducer`,
    `ref`, `asset`.
  - **No re-export shims for the moved IIoT modules** (breaking changes are fine; the testbeds' scripts change
    their two import lines once, in phase D, with the rest of the overhaul's renames).
  - **The services stay in the extension** (`service/*`, `service/core.py` included): they are the extension's
    lifecycle, and a move needs a testing reason, to be analyzed after the review.
- **Alternatives:** an `mqtt` extra (rejected: one more thing to document, and `import amt.dtp.iss.iiot.mqtt`
  fails without it); the launcher beside the client as `clients/coprocessor_launcher.py` (rejected: a domain
  reads better); lib-owned `Sensor` / `Actuator` with every extension transducer re-based (rejected: churn in
  every subclass and script for nothing); `psutil` as a lib dependency (rejected: one fallback path on one OS).
- **Revisit if:** a service gets a plain-Python test reason; the coprocessor client should join the
  `coprocessor` domain (a second rename of a public path); `paho-mqtt` 3 arrives (the callbacks are its version-2
  API already).
- **Confidence:** High for the moves (the user); Medium for the shape until the user's review.
  **Status:** Implemented 2026-11-10, phases A–C (the lib modules and their tests, the extension rewired,
  `.importlinter`, `AGENTS.md`, `Reference/dev-environment.md` "The refactor of 2026-11-10",
  `Reference/control-apis.md`, the spec's L2 and E2, the Repository Structure and Transducers pages, the lib
  readme); phase D (the testbeds repository's imports, then Tier 3) after the user's review.
  **Amended 2026-11-10 (the user's review):** the lib domain `clients` is `client` (singular domain names, like
  `coprocessor`, `iiot`; the testbeds' two `clients.*` import lines change in D with the rest). The main API
  (port 8012; was the extension's `api/` with `ApiController` and `service/api.py`'s `ApiService`, the lib's
  `client.service` with `ApiClient`, the prose name "ISE API") is the **Management API**: `management/` with
  `ManagementApi`, `service/management.py` with `ManagementService`, `client.management` with `ManagementClient`,
  the Tier 3 check `api-management`. It is the management plane of one Isaac Sim instance (application, extension,
  timeline, environments, assets, workpieces), which the planned orchestrator service (separate) drives a simulation
  session through; named for the plane, not the caller: "Orchestration API" was considered and set aside because
  the orchestrator is one caller among the CLI, tests and people, the word reads as cluster orchestration, and the
  orchestrator may grow an orchestration API of its own; "Simulation API" was weaker. Pairs with the control APIs
  (the control plane). Port and routes unchanged. `models/__init__.py` (five classes in 249 lines) is split into
  `models.configuration`, `models.workpiece` and `models.geometry`, re-exported by the package, which stays the
  public import path (the pattern `control.transducer.models` already used); extension-only modules follow
  ADR-0049.

## ADR-0049: Private lib modules: extension-only code kept in the lib to be tested carries a leading underscore
- **Context:** ADR-0048 moved three pieces of extension-only code into the lib because only there plain Python
  tests them: the model editor's list helpers (`models.editing`), the coprocessor launcher
  (`coprocessor.launcher`) and the behavior script loader (`ModuleLoader` in `packaging.scripts`). Their place in the
  lib needed a rule. The alternatives were a Tier 1 suite for the extension (`ise/tests/`, a third
  suite and conftest for three modules), dropping them to Tier 3 (which never opens the model editor and walks
  one of the launcher's three launch paths, so they would be untested rather than tested later), or keeping them
  in the lib with a marker that says they are not the lib's interface.
- **Decision (the user, 2026-11-10):** a lib module whose only consumer is the extension, kept in the lib so that
  plain Python tests it, carries a **leading underscore**: `models._editing`, `packaging._loader` (`ModuleLoader`,
  split out of `packaging.scripts`, which keeps the public `BehaviorModel`, since tools read the stored schema)
  and `coprocessor._launcher`. The underscore is on the module, never the package (`models` is public). Meaning
  (PEP 8's internal-name convention): not part of the lib's interface, skipped by `import *`, may change without
  notice; imported only by the extension and the lib's tests. Enforced for the coprocessor by
  `iscp/tests/test_boundary.py` (any `_`-prefixed part is an offender) and the import-linter contract (listed by
  name where the domain is allowed). Documented in `AGENTS.md`, the lib readme and the Repository Structure page.
- **Alternatives:** an `ise/tests/` Tier 1 suite with the modules moved back (deferred: one suite and one rule
  for three modules; revisit when the extension accumulates pure modules with no reason to be in the lib);
  underscoring whole packages (rejected: hides public models); Tier 3 only (rejected: untested).
- **Revisit if:** a private module gains a consumer outside the extension (then it is public and loses the
  underscore), or the extension gets a Tier 1 suite.
- **Confidence:** High (the user). **Status:** Implemented 2026-11-10 (the three modules, their tests, the
  extension's imports, the contracts, `AGENTS.md`, the readme, the Repository Structure page, `dev-environment.md`).

## ADR-0050: IIoT transports beside the Segment API: MQTT, Kafka and Modbus in the lib, pure Python, no async for authors
- **Context:** a segment's components need to be reachable over the protocols plants and classrooms already
  speak, beside or in place of the Segment API (use case 1 of the spec `transducers-and-transports.md`): for systems
  that exchange control data that way, and for educational testbeds that need no step-exact control. Constraints
  (the user, 2026-11-10): the libraries must be pure Python so that bundling them cannot disturb Isaac Sim's
  environment; the transport API must be as easy to use as the Segment API, with no async code reaching the author;
  licenses checked; WebSocket/SSE excluded (the Segment API's stream already), ZeroMQ excluded (not used in
  manufacturing); OPC UA examined for its license; MTConnect publishing on the back burner.
- **Decision (the user asked for the implementation; the shape by Claude):**
  - **A transport is a peer of `SegmentApi` on the `SegmentEngine`** (`control/segment/servers.py`,
    `MessagingSegmentServer`): the engine keeps the clock, the queue, the one-writer rule and the halt policy; the transport
    maps the engine's events to messages and messages to command frames, on **its own thread**, like `ApiHost` runs
    uvicorn (ADR-0024). An async protocol library stays inside that thread. Each transport declares the **subset** of
    the Segment API it offers (`SegmentServerSubset`: queued frames, acknowledged, sequenced, replay, timing modes) in
    its info document rather than implying parity.
  - **Three transports, built:** MQTT on `paho-mqtt` (a dependency already, ADR-0048); Kafka on `kafka-python` 3.0
    (Apache-2.0, `py3-none-any`, no dependencies; `confluent-kafka` rejected: a C extension) as the `kafka` extra;
    Modbus TCP on `pymodbus` 3.16 (BSD-3-Clause, `py3-none-any`, no dependencies) as the `modbus` extra, with a
    register map generated from the component models and latest-value-wins per transducer block. Both extras pass
    `check-licenses.py` and are installed by the dev and test venvs; the extension may bundle them.
  - **OPC UA is not added.** `asyncua` is LGPL-3.0-or-later and pulls compiled wheels (`cryptography`, `cffi`). The
    LGPL permits an Apache-2.0 application to use the library (LGPL-3.0 §4; the FSF's position for import-based
    languages), so the route proposed is an `opcua` extra the user installs, never bundled (the ASF's own
    "optional feature" rule for Category X licenses), or a bridge process; the user decides (spec §4.6).
  - **The MQTT adapter for scripts (`iiot.mqtt`) stays**, cleaned up (`publish`, input-topic subscriptions, QoS,
    model payloads); the transport serves whole segments, the adapter a script's own values.
- **Alternatives:** transports as a replacement of the engine (rejected: two clocks, two queues); async transport
  APIs (rejected: the user's constraint); `confluent-kafka` (rejected: not pure Python); WebSocket (excluded);
  ZeroMQ (excluded); pymodbus's classic datastore (rejected: deprecated in 3.16 for `SimDevice`).
- **Revisit if:** a plant needs OPC UA (then spec §4.6 route A, or C), a client needs a paced timing mode (engine
  work), Sparkplug B is wanted (an encoding on the MQTT transport), or codegen should emit topic names and the
  register map into generated clients.
- **Confidence:** High for the shape (it mirrors `ApiHost` and the Segment API); Medium for the Modbus header and
  control word layout until a PLC has used it. **Status:** Implemented 2026-11-10 (the four modules and
  `registers.py`, two test files, the `kafka` and `modbus` extras, the notices, the dev and test venvs, the
  extension's prebundle list, `Reference/control-apis.md`, the Interoperability page, the spec's §4.3–4.6,
  `AGENTS.md`, the lib readme; the same day: `GET /api/segment/servers` and `RegisterMap.markdown()` for
  discovery, and the user page Asset Development › MQTT, Kafka and Modbus).
  **Amended 2026-11-10 (the user's review):** the transports are **one family with the Segment API**, the segment
  servers, in `control/segment/` (`servers.SegmentServer`, the base of every server, `SegmentApi(CoreApi,
  SegmentServer)` included; `MessagingSegmentServer`; `MqttSegmentServer`, `KafkaSegmentServer`,
  `ModbusSegmentServer`; `control/transport/` removed), meant **in place of** the Segment API, each a complete
  server from the components (a shared engine only when a script wants several). **The latest value wins** by
  default for MQTT and Kafka too (the newest commands per component since the last step, applied on the next,
  through the engine's new command sources); `commands="queue"` keeps the Segment API's semantics; the Segment API
  itself is the step-exact server. **Discovery without the Segment API:** the messaging servers' info HTTP server
  (`InfoServer`, `http.server`, `/info` and the pages; Modbus on `port + 1` by default with `/map.md` and
  `/map.json`). **OPC UA is excluded** from the lib and the extension (spec §4.6: distribution and the compiled
  closure, not linking; a script needing a manual install into Kit's Python would fail on every normal
  installation); use case 2 gets a separate package later. Verified: the lib suite, the strict docs build.

## ADR-0051: ROS 2 through Isaac Sim's own bridge plus a shim; actuators owned by another system fail loudly
- **Context:** robots a ROS 2 stack drives (MoveIt 2, ros2_control) must run the same stack in the digital cell and
  the physical one; the research repository (`testbed-happiness/iss-proto-research`) built that on Isaac Sim's own
  ROS 2 support (6.2's in-process ros2_control, Jazzy over Zenoh, Windows). An ISS ROS 2 transport would need custom
  message packages built in a ROS workspace, a process with a ROS install, and a controller layer that ros2_control
  already is, for an interface the real cell does not have. Two writers on one articulation need a rule. An asset
  must be able to match a physical robot's topic structure.
- **Decision (the user, 2026-11-10):**
  - **No ISS ROS 2 transport.** `Ros2Bridge` (the extension, `amt.dtp.ise.ros2`) configures Isaac Sim's bridge from
    the component declaration: a controller manager (`isaacsim.ros2.control`, the default) or the joint-state and
    joint-command nodes per robot, the clock, and JSON publishers for the rest; one naming derived from the component's
    ids (the lib's private `control._ros2` plan, tested), **overridable with an optional topic map** (a dict, or a JSON
    or YAML file beside the script) so an asset matches a physical robot's topics and joint names exactly. The
    ros2_control parameter file is generated by default (the joint names from the articulation, the physics rate, a
    trajectory controller and a state broadcaster, goal tolerances) and may be supplied.
  - **A robot handed to ROS 2 stays in every frame, read-only.** Its actuators are **owned** (`set_actuator_owner`);
    a command for an owned actuator is refused **early** (HTTP 409 with `ACTUATOR_OWNED` and the owner; a
    `CommandRejected` on the messaging servers) and, for a frame queued before the ownership changed, **fails the
    whole component's write at the step** (`failed`, the typed error, the halt, the `frame_failed` status event):
    never silent. The owner is in every server's info document.
  - **The target** is Isaac Sim 6.2 with ROS 2 Jazzy over Zenoh on Windows, the only setup that can be verified
    today; others may follow. **Amendment (2026-11-12):** over Zenoh a Zenoh router must be running before Isaac
    Sim starts (`ros2 run rmw_zenoh_cpp rmw_zenohd` from a ROS 2 Jazzy install, or a container): Isaac Sim 6.2's ROS 2 environment defaults to Zenoh (`rmw_zenoh_cpp`, its `setup_ros_env` script), whose nodes find each other only through a Zenoh router, and 6.2 ships none: its bundled session configuration connects only to `tcp/localhost:7447` with multicast scouting off (V, `ise/isaac-sim/exts/isaacsim.ros2.core/jazzy/share/rmw_zenoh_cpp/config/DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5`);
    without a router every ROS 2 context in the process opens its own session and none sees the others (probe V:
    no clock, no controller manager, no joint states, while the manager itself started). Fast DDS
    (`RMW_IMPLEMENTATION=rmw_fastrtps_cpp`, bundled too) needs nothing else on one machine and is the fallback.
  - **Performance:** the runtime data path is NVIDIA's unchanged; the shim's per-step cost is a joint-state read, a
    set lookup and the JSON of the published transducers (bounded by `publish_every`); expected negligible, to be
    measured in the first Tier 3 run with ROS 2.
- **Alternatives:** an ISS ROS 2 transport with custom messages (rejected: §5.1 of the spec); dropping a ROS-driven
  robot from the frames (rejected: observation and recording are what the segment keeps); ignoring an owned write
  with a warning (rejected: silent); rclpy-free JSON publishing through the bridge's generic node (kept as the
  fallback if the bundled rclpy proves unusable inside the extension ❓).
- **Revisit if:** NVIDIA drops the bridge, a ROS 2 consumer needs ISS's typed contract, or the first Isaac Sim run
  shows the controller manager cannot be set up from a behavior script's `on_play`.
- **Confidence:** High for the bridge (run inside Isaac Sim); the Zenoh path needs the router above. **Status:**
  Implemented 2026-11-10 in the lib (owners, the early and late checks, the plan, tests) and the extension
  (`ros2.py`); **run inside Isaac Sim 2026-11-12** (Windows, Isaac Sim 6.2.0, the bundled ROS 2 Jazzy, headless):
  with `rmw_fastrtps_cpp` the probe's 14 checks all pass (the clock, the controller manager under the planned
  namespace with the generated parameter file, the joint-state broadcaster loaded, configured and activated through
  the manager's services, joint states on the planned topic, the robot's actuals in every frame, the owned robot
  refused by the engine, a clean stop); with `rmw_zenoh_cpp` and no router nothing is discovered (spec §5.6).

## ADR-0052: Instructions, not transcripts; secrets stay out; bugs go to GitHub issues
- **Context:** agents write the repo's knowledge base from conversations, and conversational wording drifts into
  tracked files: quoted remarks, who-asked-for-what narrative, and rules phrased only as prohibitions. The next
  agent needs the behavior to perform and its reason, and quotes and personal narrative don't belong in a shared
  repository. The privacy rule named paths and usernames but not credentials or email addresses.
- **Decision (the user, 2026-11-11):**
  - Guidance is recorded as an instruction in the writer's own words (*when, do, because*), filed where it applies,
    with prohibitions kept for hard limits and paired with the alternative; vague or problem-shaped guidance is
    clarified first, or recorded as *unconfirmed* and raised as an open question. Provenance is a tag. Data (UI
    labels, error messages, tool output, open-license text) is quoted freely within ADR-0026. Rules: `AGENTS.md`,
    "Write instructions, not transcripts"; `flush` and `garden` follow them.
  - Passwords, keys, tokens, email addresses and personal names stay out of tracked files (`AGENTS.md`, "Secrets
    and personal identifiers"); placeholders, environment variables or gitignored config take their place.
    `check-content.py` enforces the common forms in the same layers as ADR-0026 (the agent hook, `make`/CI, the
    pre-commit hook): token formats, private keys, passwords in URLs, literals assigned to secret-named keys,
    home-folder paths, email addresses, and, off CI, the machine's own username, hostname and git identity;
    matched secrets are masked in its report. In the agent-facing docs it also flags guidance attributed to a person
    or quoted in the first person (the patterns MTConnectExplorer's tests use; amended 2026-11-11). It also flags any other absolute drive-letter,
    UNC or WSL path, as CellSmith's check and MTConnectExplorer's test do, with reviewed allowances for the Isaac Sim
    install folders in the user docs and the tests of absolute-path handling (user decision, 2026-11-11).
  - Bugs and work are tracked as GitHub issues (the symptom plus reproduction steps); the issue workflow is to be
    defined, and the tooling assumes issues in the meantime. An agent drafts an issue and files it once the
    user approves.
- **Alternatives:** a bug ledger in the repo (rejected: ADR-0017, no project management in the repo); keeping
  quoted guidance for its exact wording (rejected: the instruction is what the next agent acts on).
- **Revisit if:** the GitHub issue workflow is defined (then `flush` and this entry name it).
- **Confidence:** High. **Status:** Accepted.

## ADR-0053: The coprocessor starts in the background, with a state, a status display and a bounded wait
- **Context:** the extension started the coprocessor on Isaac Sim's main thread while it started itself: a 5 s
  watch on the bundle and development paths, and the whole first-start install of the unbundled zip (minutes, with
  Isaac Sim not responding). It then asked for the version once, 7 s after the launch. Measured 2026-11-30 on
  Windows from the `windows-x86_64` zip: the first start of a freshly unpacked bundle takes about 12 s on its own
  (1.2 s on the second start; 3.5 s when only the bytecode is missing), so that one question went unanswered, the
  log said `Could not read the coprocessor's version`, and Tier 3's 10 s budget for the bundle failed on every run
  from a zip, since it unzips afresh each time.
- **Decision (the user, 2026-11-30):**
  - **Background start.** The launcher's `start_background` returns at once; a worker thread installs when the
    unbundled zip needs it, launches the process and asks for its version until it answers. The extension's start
    and Isaac Sim's UI are never held by the coprocessor.
  - **A state**, on the launcher: `stopped`, `installing`, `starting`, `ready`, `failed` (with the error). The log
    carries every change, `GET /api/extension/coprocessor` on the Management API serves it (`disabled` when the
    extension does not start the coprocessor), and the lib's `ManagementClient.extension_coprocessor()` reads it.
  - **A request that needs the coprocessor waits for it, up to a limit** (60 s by default), then fails with the
    reason (`CoProcessorNotReady`; HTTP 503 from a Management API route). Code in the extension gets its client
    from `coprocessor.app.ready_client()` / `ready_client_async()`.
  - **What the user sees, in the application:** a notification that stays until the coprocessor is ready, shown
    at once for an install and after 2 s for a start that is slow, and a **window** when the start fails, with the
    coprocessor's own message. The notification is the final form (the user, 2026-11-30, after seeing it and the
    error window in the application; a modal progress window was the alternative, not taken). The display is one
    small class (`ui/coprocessor_status.py`).
  - **A coprocessor the extension does not start is announced:** with `autostart_coprocessor` off, the extension
    logs a warning at its start and shows a warning notification for about 5 seconds once the application is
    ready (the user, 2026-11-30: a settings file with the autostart off had looked like an install that did
    nothing).
  - **Limits:** the first-start install may run **15 minutes** before the start fails (its duration is the
    network's); a launched process that has not answered after 180 s fails and is terminated.
  - **Tier 3 budgets:** from a platform's bundle, **30 s for the first start and 10 s for a later start**; the test
    measures both (it restarts the coprocessor once), from the launcher's own clock. 180 s for a first start from
    the development venv, the install's own 900 s for the unbundled zip, 30 s for a later start of either.
  - **The zips ship no bytecode.** `.pyc` files are specific to one CPython minor version (the magic number in
    their header; [PEP 3147](https://peps.python.org/pep-3147/)), so shipping them would tie each zip to the exact
    Python of one Isaac Sim, for about 2 of the 12 seconds, and add size; the rest of the first start is the first
    read of about 4,900 new files, which nothing in the zip can remove.
  - **The unbundled zip stays** for now (the small download, the fallback when a bundle folder is missing, a
    platform without a bundle); whether to drop it is decided later.
  - **A common error channel is planned, not built:** errors that today reach only the log (a failed coprocessor
    start is one) are to be reported through the Management API as well, so that an instance without a GUI can be
    diagnosed remotely. The draft is in the local scratch docs; the code marks the two places that would report
    to it with `NOTE (error channel, planned)`.
  - **Amendment (the user, 2026-11-30): a coprocessor that is not there is reported, and nothing is blocked for
    it.** Play and the Management API are not held until the coprocessor is ready: most scenes never use it, an
    install would hold them for minutes, a disabled coprocessor forever, and the Management API is where a remote
    system reads the state. Instead:
    - the launcher **keeps watching** a ready coprocessor; when its process exits without a stop, the state
      becomes `failed` with `lost` set (the Management API's status carries `lost`);
    - a failed start and a lost coprocessor both open the error window, which now has a **Restart** button
      (no silent automatic restart: a crash loop would hide its cause);
    - a request that arrives **during an install fails at once** with the reason, instead of waiting out its
      limit for something that takes minutes; while the coprocessor is `starting` it still waits;
    - **pressing Play while the coprocessor is not ready** logs a warning and shows one for a few seconds.
    The 5 s warning for a disabled coprocessor stays as it is: that is a setting, not a fault, and the extension
    owns no process to watch then.
- **Alternatives:** keep the blocking start and raise the budget (rejected: the install still freezes Isaac Sim
  for minutes, and nothing tells the user why); fail a request at once while the coprocessor starts (rejected:
  every caller would have to retry); ship bytecode (rejected, above); a modal progress window from the start
  (deferred: it blocks the user although the start no longer does).
- **Revisit if:** the unbundled zip is dropped
  (then `installing` and its timeout go); the error channel is built.
- **Confidence:** High for the mechanism (Tier 1 tests of every state and failure; Tier 3 from the checkout and
  from the Windows zip, 2026-11-30; the install from the unbundled zip, the notification and the error window seen
  in the application by the user the same day). **Status:** Implemented 2026-11-30.

## ADR-0054: Binary files are checked for integrity and marked binary for git
- **Context:** the docs' `banner.png` and `icon.png` were committed damaged in the docs restructure (`c42035f`): a
  tool outside git had turned every CRLF into LF, and nothing failed until the images didn't show. The content check
  skips binary files, and the repository had no `.gitattributes`.
- **Decision (the user, 2026-12-03):**
  - `.github/scripts/check-binaries.py` checks the structure of every image, archive, font, PDF and USD crate file git
    would commit (PNG chunk CRCs, ZIP member CRCs, the other formats' signatures and end markers), in the same layers
    as the content check except the agent hook: `make check` (`binary-check`, so CI) and the opt-in pre-commit hook.
  - `.gitattributes` marks the same formats `binary`, so git never converts or text-diffs them whatever a clone's
    settings are.
  - Details, the probe and how to add a format: `Reference/dev-environment.md`, "Binary check".
- **Alternatives:** `.gitattributes` alone (rejected: the damage happened before git saw the files, so it would not
  have caught this case); folding the check into `check-content.py` (rejected: that script is about what a file says,
  this one about whether it is intact, and its agent hook sees only text writes); Git LFS for binaries (not needed at
  four small images).
- **Revisit if:** the repository starts tracking many or large binaries (then Git LFS), or a format is added that
  needs a deeper check than its signature.
- **Confidence:** High. **Status:** Implemented 2026-12-03.