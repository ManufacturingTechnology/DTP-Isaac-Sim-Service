---
title: 'Specs'
audience: both
---

# Specs

The **leading technical design** (ADR-0019): formats, protocols, and internals that the code will follow.
Specs are written ahead of the code, with decided names as if they had landed, and corrected to what was
built when the implementation differs (unless the spec has moved further ahead).

**Split with the user docs:** the user docs describe what a user sees and does (concepts, workflow, API
usage); a spec describes how it works inside and what an implementer must honor (wire details, merge
rules, state machines, acceptance tests). The user docs can't link here (one-way rule), so each spec
names the user-docs page it backs, not the other way round.

Each spec starts with an abstract and a status line: `draft` (under discussion), `accepted` (decided,
not built), `implemented` (matches the code; `Reference/` says so), or `partially implemented`.

## Contents

| Spec | Backs (user docs) | Status |
|---|---|---|
| `segment-protocol.md`: names, acknowledgements and errors, the halt-on-failure policy, pause, step monitors, the stop policy, optimistic writes, configuration writes, stream events, sequence numbers, the retransmission buffer, the engine/API split | Asset Development › Segments and the Control APIs | implemented; units, timing modes open |
| `robot-control.md`: kinematics service, RobotAPI, batch IK, jump check, interpolation and timing, the MotionPlanner, execution semantics (blending, CIRC, jerk, tolerances, stop policy), compile-then-merge, TCPs and solvers, pose models, streams, several robots per segment | Asset Development › Manipulator Robots | implemented; servo mode planned |
| `end-effector-package.md`: package layout, XRDF fragment schema v0.1, merge rules, validation | Asset Development › Manipulator Robots (Package an End Effector) | implemented v0.1 |
| `package-validation.md`: rule catalog (relative paths, script paths, entry layer, archives), issue format, where validation runs, USD list-op and binary-layer handling | Getting Started › Environments (Rules) | partially implemented (path and USD-stem rules, CLI, enforced on upload) |
| `documentation-structure.md`: the three docs trees (`public/`, `agents/`, `scratch/`) and the root `working/` folder, their invariants (one-way links, what each may contain, nothing cited as the only source from an ignored folder), the developer build's staging hook and nav rule, the build outputs, the promotion flow, the acceptance checks | Extension Development › Documentation | implemented (2026-11-04, ADR-0045) |
| `transducers-and-transports.md`: the transducer interfaces and their names (lib interfaces, extension `Prim*` bases), the location abstraction (a transducer's location as an opaque string, the component in the lib), non-prim transducers (IIoT-backed, test fakes, virtual, DES, co-simulation), the segment-server family (`SegmentServer`; MQTT, Kafka and Modbus in place of the HTTP Segment API: one thread per server and no async for authors, the latest value wins, the info HTTP server for discovery, the subset and timing, the protocol feasibility map with licenses, bundling, OPC UA excluded and why), the ROS 2 analysis (Isaac Sim's own bridge plus a shim, no ISS connector), the supervisory interface (deferred, overlap) | Asset Development › Transducers, › Automation Components, › Segments and the Control APIs, › Interoperability | draft (2026-11-10) |
| `repository-and-build.md`: subprojects and the dependency direction, the `amt.dtp.*` namespace and the lib's name (`amt.dtp.iss`), the pure-Python lib and the lib/extension rule, one version without source stamping, the license policy's two scopes (`usd-core`), the Isaac Sim environment record (generated, with a constraints file), the coprocessor bundle on Isaac's interpreter per platform (`<os>-<arch>`, aarch64, the unbundled fallback, the license review of the bundle), one Linux build for every platform, generated VS Code settings, CI tiers with Tier 3 local only, the container, acceptance checks, ADR drafts | Extension Development › Repository Structure, › Build and Release, › Contributing, › Upgrading Isaac Sim | implemented (2026-11-03, ADR-0031 to ADR-0043); Tier 3 passed on Windows, pending on Linux and DGX Spark |
