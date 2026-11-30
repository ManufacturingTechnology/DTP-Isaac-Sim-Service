---
title: 'Interoperability'
---

# Interoperability

!!! info "In this chapter"

    How a simulated cell can stand in for real machines and robots, or work alongside them, and how other
    controllers (ROS 2, vendor robot interfaces, PLCs) connect to it.

    **Builds on:** [Segments and the Control APIs](050-Segments-and-Control-APIs.md),
    [Manipulator Robots](070-Manipulator-Robots.md).

!!! info "Planned"

    Of the adapters described here, the ROS 2 bridge is built and has run inside Isaac Sim 6.2, and the MQTT, Kafka
    and Modbus servers exist; vendor protocol emulation and time coupling for virtual commissioning are planned;
    OPC UA is deliberately not offered.

This page explains how a simulated cell can stand in for, validate, control, or mirror real equipment (machines, robots, controllers),
and how this project's control APIs relate to robot vendor interfaces, ROS 2, and industrial networks.
It summarizes a research study from 2026-10-19.

## Where a swap can happen

"Swap the simulation for the real thing" means different things depending on **which layer** is swapped,
and each layer has different tools and limits:

```mermaid
flowchart TB
    APP["Applications, MES, dashboards<br/>(information layer)"]
    MID["Robotics middleware<br/>(ROS 2 nodes, MoveIt)"]
    CTRL["Controller programs and external apps<br/>(vendor APIs: FANUC Stream Motion/RMI, igus CRI, UR RTDE, ...)"]
    PLC["PLCs and fieldbuses<br/>(EtherCAT, PROFINET, EtherNet/IP, OPC UA)"]
    PLANT["The plant: real cell or the Isaac Sim simulation"]
    APP --> MID --> CTRL --> PLC --> PLANT
```

| Swap layer | What stays the same | Industry name | Recommended approach |
|---|---|---|---|
| **Controller API** | A program or driver written for the real robot | Virtual robot controller (URSim, ROBOGUIDE, RobotStudio) | The simulation **answers the vendor's protocol**. A FANUC Stream Motion emulator is prototyped; igus CRI is the next candidate. |
| **Middleware** | ROS 2 nodes and MoveIt configurations | `ros2_control` hardware plugins | An **adapter**: a ROS 2 bridge (trajectories → frames, states → `/joint_states`), then a hardware plugin if needed |
| **Fieldbus / device** | The PLC and its program | **Virtual commissioning**, hardware in the loop | Couple through existing tools (an OPC UA bridge; stepped time coupling as in PLCSIM Advanced or FMI) rather than emulating fieldbus devices |
| **Information** | Monitoring, MES, dashboards | Digital shadow / twin | MTConnect (supported), OPC UA companion specifications, Asset Administration Shell |

## What real robot interfaces can do

Every streaming robot interface studied is **cyclic** (the controller expects a command every cycle), but
none of them **queues** commands the way this project's frame queue does: they hold the latest command
and interpolate. Each has a deadline and a defined action when it is missed.

| Interface | Cycle | Commands | Notes |
|---|---|---|---|
| FANUC Stream Motion | 8 ms (125 Hz; 1 ms on R-50iA with an option) | joint (or Cartesian ❓) targets each cycle, in degrees; I/O in the same packet | Needs the Stream Motion controller option (see the `fanuc_driver` system requirements), a running TP program, AUTO mode. FANUC publishes the protocol as Apache-2.0 code ([fanuc_driver](https://github.com/FANUC-CORPORATION/fanuc_driver)). |
| FANUC Remote Motion Interface (RMI) | event-driven | queued motion instructions (linear, joint, circular, with blending), registers, I/O; 8-instruction buffer | JSON over TCP; FANUC's own planner sets the timing |
| igus CRI ([CRI V17](https://wiki.cpr-robots.com/images/8/81/CPR_RobotInterfaceCRI_V17.pdf)) | keep-alive ≤ 1 s; status about 10 Hz ❓ | jog, single moves, uploaded programs; mm and degrees | No position streaming; the iRC PC simulation serves the same protocol |
| igus Position Interface ([V1](https://wiki.cpr-robots.com/images/7/70/CPR_PositionInterface_V1.pdf)) | 10–20 ms feedback; 10–500 ms input | joint or Cartesian position streaming | Single client; no acknowledgements |
| Universal Robots RTDE + `servoj` ([RTDE](https://docs.universal-robots.com/tutorials/communication-protocol-tutorials/rtde-guide.html)) | up to 500 Hz | joint targets; Cartesian via IK | Watchdog with action: ignore, pause, or stop |
| ABB EGM | about 4 ms ❓ | joint or pose targets, or path corrections | Paid option ❓ |
| KUKA RSI / FRI | 4 or 12 ms / 1 ms | corrections / absolute targets | Late replies stop the robot |

Queued motion (FANUC RMI, igus programs, UR `movel`, KUKA mxAutomation) and streamed targets (Stream Motion,
igus Position Interface, `servoj`, EGM, RSI) are the two universal modes, so a robot-level API needs
both.

## Time: who owns the clock

The simulation can run **in lockstep** (one step when told) or **as fast as possible**, as long as it owns
the clock. A real controller in the loop owns the clock instead: the simulation must keep up in **real
time**, or resample between its physics step and the controller's cycle. No vendor tool studied
(ROBOGUIDE, the igus iRC simulation) lets an external clock step it ❓.

| Mode | Available when |
|---|---|
| Lockstep (per step, or by timespan) | the simulation owns the clock: emulated controllers, reactive clients, co-simulation (FMI `doStep`, PLCSIM Advanced "timespan synchronized") |
| As fast as possible | the simulation owns the clock |
| Paced (soft real time) | a person or a wall-clock client is in the loop |
| Hard vendor cycle | a real controller is in the loop (e.g. 8 ms for FANUC Stream Motion) |

The supported modes are a **declared capability** of each connection, not a restriction applied to all of
them.

## ROS 2

ROS 2 is the de facto robotics-software interface:
- most major robot vendors maintain ROS 2 drivers (e.g. [FANUC](https://github.com/FANUC-CORPORATION/fanuc_driver),
  [Universal Robots](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver),
  [Yaskawa](https://github.com/Yaskawa-Global/motoros2));
- MoveIt plans against the same controllers for simulated and real hardware.

It is not an industrial control standard:
- no safety certification;
- Linux and real-time-kernel-centric drivers;
- a new distribution every year, with no cross-distribution compatibility guarantee
  ([releases](https://github.com/ros2/ros2_documentation/blob/rolling/source/Releases.rst));
- several vendors without official drivers.

The recommendation is to keep this project's APIs as the cross-platform contract and **add ROS 2 as an
adapter**, rather than replace them. This is a proposal awaiting a decision.

For robots driven by a ROS 2 stack (MoveIt 2, ros2_control), the shorter path is Isaac Sim's own ROS 2 support:
its bridge publishes joint states, the clock and TF and subscribes to joint commands in the standard messages those
tools speak, and Isaac Sim 6.2 runs a ros2_control controller manager inside the simulation. This service's ROS 2
adapter is therefore a **shim**, not a second ROS 2 interface: `Ros2Bridge` hands a component's robots to Isaac
Sim's own bridge, configured from the component declaration.

!!! note "Status: built and run inside Isaac Sim 6.2 (Windows)"

    The bridge is written against Isaac Sim 6.2 (ROS 2 Jazzy, Windows) and the live demos it mirrors. Headless in
    Isaac Sim 6.2.0 with the bundled ROS 2 Jazzy, a two-joint test articulation handed to the bridge publishes the
    clock, brings its controller manager up under the derived namespace, loads and activates the joint-state
    broadcaster through the manager's services, publishes joint states, and keeps its actuals in every segment
    frame while the segment refuses to command it.

!!! warning "Zenoh needs a router"

    Isaac Sim's ROS 2 environment defaults to Zenoh (`RMW_IMPLEMENTATION=rmw_zenoh_cpp`), and Zenoh nodes find each
    other only through a Zenoh router, which Isaac Sim does not ship: its bundled session configuration connects
    to `tcp/localhost:7447` and has multicast scouting off. Without a router every ROS 2 node in Isaac Sim, the
    bridge's included, runs alone: no clock, no controller manager, no joint states appear anywhere, and each logs
    `Unable to connect to a Zenoh router`. Either start a router before Isaac Sim (`ros2 run rmw_zenoh_cpp
    rmw_zenohd` from a ROS 2 Jazzy install, or a container that exposes port 7447), or set
    `RMW_IMPLEMENTATION=rmw_fastrtps_cpp` in Isaac Sim's environment: Fast DDS is bundled too and needs nothing else
    on one machine.

```python
from amt.dtp.ise.ros2 import Ros2Bridge
from amt.dtp.iss.control.segment.engine import SegmentEngine
from amt.dtp.iss.control.segment.server import SegmentApi


class MillCellScript(BehaviorScript):
    def on_play(self):
        self._cell = MillCell(prim=self.prim_path)
        self._engine = SegmentEngine(self._cell, name="Mill Cell")
        self._api = SegmentApi(self._engine, port=8020)             # the mill and the conveyor, as before
        self._ros2 = Ros2Bridge(self._engine, robots=["robot"],     # the robot: ros2_control inside Isaac Sim
                                publish=["probe"], clock=True)
        self._api.start()
        self._ros2.start()

    def on_physics(self, current_time, delta_time):
        self._engine.step(physics_time_step=delta_time, timeline_time=current_time)

    def on_stop(self):
        self._ros2.stop()
        self._api.stop()
```

What the bridge does, and what each argument means:

| Argument | Meaning |
|---|---|
| the component, or an engine | the automation component; the engine the script built, when other servers share it |
| `namespace` | the ROS 2 namespace everything sits under; `/<component id, lowercase>` by default (`/mill_cell`) |
| `robots` | the articulation transducers ROS 2 drives, by their ids in the component declaration (never prim paths); the mill's articulation stays on the segment |
| `mode` | `"ros2_control"` (the default): a controller manager inside Isaac Sim over the articulation, so MoveIt and `ros2 control` work as on a real robot; `"topics"`: the bridge's joint-state publisher and joint-command subscriber instead |
| `controllers` | the ros2_control parameter file; **generated by default** (the joint names from the articulation, the physics rate, a joint trajectory controller and a state broadcaster, goal tolerances so a jammed move aborts) and printed, since MoveIt's configuration must name the controllers; a file beside the script (`asset("ros2/controllers.yaml")`) for anything else |
| `publish` | transducers whose actuals go out as JSON (`std_msgs/String`) once per step, for ROS 2 nodes that want to see a probe or a conveyor; lossy by design |
| `clock` | publish `/clock` from the simulation time, so ROS 2 nodes run with `use_sim_time` |
| `topics` | **optional topic map**: a dict, or a JSON or YAML file beside the script, that overrides the derived names so an asset matches a physical robot's topic structure exactly, joint names included (`robot/namespace: /fanuc/crx10`, `robot/controller: arm_controller`, `robot/joints: {J1: joint_1}`, `probe/actuals: sensors/probe`, `clock: /clock`) |

The names the bridge derives, before any map: the controller manager `/mill_cell/robot/controller_manager` with the
controller `robot_trajectory_controller`, the joint names being the articulation's USD joint names; in topics mode
`/mill_cell/robot/joint_states` and `/mill_cell/robot/joint_command`; `/mill_cell/probe/actuals` for a published
transducer; `/clock`. The names in effect appear in every server's info document (under `ros2`) and in the segment's
`GET /api/segment/servers`, where the bridge lists itself.

**One writer per actuator.** A robot handed to ROS 2 keeps appearing in every frame, so the Segment API and the
other servers still observe and record it, but its actuators belong to ROS 2: a command for them is refused with
**409** and the code `ACTUATOR_OWNED` (on MQTT or Kafka, a rejection on the `errors` topic), and a frame that was
queued before the hand-over fails at its step and halts the segment, with the typed error in the response frame and
a status event. Nothing about it is silent.

**Performance.** The runtime data path is NVIDIA's bridge unchanged; the shim adds a joint-state read for the frame,
an ownership check and the JSON of the published transducers per step. The expected difference against plain ROS 2
with Isaac Sim is negligible; it will be measured in the first run.

## MQTT, Kafka and Modbus

A segment's components can also be served over a messaging protocol in place of the Segment API, for systems that
already speak the protocol and for educational testbeds that need no step-exact control: the **segment servers**
(`amt.dtp.iss.control.segment`: `MqttSegmentServer`, `KafkaSegmentServer`, `ModbusSegmentServer`), constructed and
stepped exactly like a `SegmentApi`. Commands are taken the way a PLC or a dashboard expects, the latest value wins;
the Modbus server publishes a register map generated from the component's models, on its own small HTTP page. How to
use them, what each offers of the Segment API and how a testbed developer finds the map are in
[MQTT, Kafka and Modbus](085-Segment-Servers.md).

**OPC UA** is deliberately not offered: the only maintained Python library is LGPL-licensed and pulls compiled
packages, so the extension cannot ship it. **MTConnect** publishing waits for a Python library that validates a
device model against the standard.

