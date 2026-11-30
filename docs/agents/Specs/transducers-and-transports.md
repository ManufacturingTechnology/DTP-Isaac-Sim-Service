---
title: 'Transducers and transports'
audience: both
---

# Transducers and transports

> **Abstract.** The transducer interfaces and their names across the lib and the extension, the *location*
> abstraction that lets a transducer live somewhere other than a prim, the non-prim transducers it enables, and the
> two ways components reach the plant's data: **IIoT transports** that carry a component's frames over MQTT, Kafka,
> Modbus, OPC UA and others in place of the Segment API (use case 1), and a **supervisory interface** for a
> controller's setpoints and actions (use case 2, deferred). With the protocol feasibility map (license, synchronous
> API, maintenance), the ROS 2 analysis (an ISS connector against Isaac Sim's own bridge), and the rationale, so
> that the reasons travel with the design.

**Backs:** Asset Development › Transducers, › Automation Components, › Segments and the Control APIs, ›
Interoperability. **Status:** draft (2026-11-10): the interfaces as built after ADR-0048 are marked **as built**; the MQTT, Kafka and
Modbus segment servers are **built** (§4.5, ADR-0050; the family renamed and the latest-value command mode added on
the user's review the same day); OPC UA is **excluded** (§4.6, the user's decision); the naming, the location
abstraction, the non-prim transducers and the ROS 2 shim (§5) are **proposed**, from the review of the lib/extension refactor with the
user. Decisions go to `Reference/decisions.md` when taken. Facts from outside the repo
are marked V (verified in the source), ❓ (unverified) or named as a probe.

## 1. The interfaces and their names

**As built** (`iss/src/amt/dtp/iss/control/transducer/declarations.py`, the extension's `transducer/core.py`): the
lib holds the interfaces `TransducerBase`, `SensorBase[T]`, `ActuatorBase[T]` (a name, the model prefix, the dynamic
model cache, optional configuration), the declarations `transducer()` / `ref()` / `asset()` and their collection
(`DeclarativeComponentBase` on `AutomationComponentBase`); the extension adds the prim (`Transducer`, `Sensor`,
`Actuator`) and the whole `AutomationComponent`, which stays there because of three prim-path uses (§2).

**Proposed names.** The repo's convention, from the review (ADR-0048's review notes, `decisions.md`): a **plain noun
is the interface** one types in annotations, and **`Base` marks the class one subclasses for behavior**, as pydantic's
`BaseModel` does. Python has no `I` prefix convention (none in [PEP 8](https://peps.python.org/pep-0008/) V); its
interfaces are plain-noun abstract classes and protocols (`collections.abc.Mapping`, `typing.Iterable` V), and an
abstract class may carry shared behavior (`Mapping` provides `get` and `items` as mixin methods V,
[collections.abc](https://docs.python.org/3/library/collections.abc.html)). The domain term stays
"automation component" (ADR-0007): a bare `Component` collides with USD `kind = component`, MTConnect's `Component`
and Kit components (the glossary's "watch out" column).

| lib (interfaces, the engine's view; type hints) | extension (prim-bound; what Isaac transducers subclass) |
|---|---|
| `Transducer`, `Sensor[T]`, `Actuator[T]` | `PrimTransducer`, `PrimSensor[T]`, `PrimActuator[T]` |
| `AutomationComponent` (concrete, §2; the location resolver injected by the host) | re-exported as is |

**What a behavior script author sees.** One rename of the base class a transducer subclasses (`Sensor` →
`PrimSensor`, `Actuator` → `PrimActuator`; the prefix says what the extension adds: the prim); `AutomationComponent`
unchanged; the declarations `transducer()`, `ref()`, `asset()` unchanged. Everything else is plumbing behind the
scenes. The rename lands **together with §2** so that script-facing names change once, in the same testbeds pass as
the other import rewrites (plan 10, phase D). No aliases (ADR-0048: no re-export shims).

## 2. The location abstraction

**Why the component is still in the extension.** Three uses of the prim path: the `x-prim-path` schema metadata on
every container field, ids and error messages for a sequence of items (`path_to_id(item.prim.GetPath())`), and the
relative paths of declarations (`pxr.Sdf.Path(declared).MakeAbsolutePath(prim_path)`). Everything else in the
component (model building, write fan-out, error reporting; ~380 lines) is plain Python.

**The abstraction.** A transducer has a **location**, an opaque string that says where it lives: the prim path in
Isaac Sim, anything that addresses the thing elsewhere (a topic, a node id, a device address, nothing). The component
then needs only strings, plus one hook for joining a declared path to the component's own location:

```python
# lib (proposed)
class Transducer(ABC):
    def __init__(self, location: Optional[str] = None, name: Optional[str] = None) -> None: ...
    @property
    def location(self) -> Optional[str]: ...
    @property
    def default_model_prefix(self) -> str:                 # no longer abstract
        return path_to_id(self._location or type(self).__name__)

class AutomationComponent(DeclarativeComponent):          # moves to the lib whole
    def __init__(self, name: Optional[str] = None, description: Optional[str] = None,
                 version: Optional[str] = None,
                 items: Optional[Mapping[str, Transducer] | Sequence[Transducer]] = None,
                 location: Optional[str] = None) -> None: ...
    @classmethod
    def resolve_location(cls, declared: str, base: Optional[str]) -> str:
        """Join a declared path to the component's location: '/'-joining here; a host may override."""

# extension (proposed): all that is left
class PrimTransducer(Transducer):
    def __init__(self, prim: pxr.Usd.Prim | pxr.Sdf.Path | str, name: Optional[str] = None) -> None:
        resolved: pxr.Usd.Prim = _resolve_prim(prim)       # validated against the open stage, as today
        super().__init__(str(resolved.GetPath()), name)
        self._prim: pxr.Usd.Prim = resolved                 # the prim object is kept
```

The extension keeps accepting a prim, an `Sdf.Path` or a string; declared paths in `transducer("../Probe")` are
strings today already. USD's rules for `..` and path validity come back through the hook (`Sdf.Path.MakeAbsolutePath`
in the extension's resolver); the lib's default joiner only has to serve tests and non-prim hosts. The resolver is
**injected** (a class attribute or a registration the extension sets at load), not a subclass, so that there is one
`AutomationComponent` and a script subclasses the lib's.

**Costs, stated.** The schema extension `x-prim-path` becomes `x-location` (a wire change: generated-client
fingerprints change; ask-first per `AGENTS.md`, done in the same phase as the rename). Until a second host exists,
"location" is a prim path with the name filed off. One more layer when debugging.

**Why now.** Use case 1 (§4) does not need it; the non-prim transducers (§3) do, and the first of them (test fakes,
IIoT-backed sensors) are wanted with the testbeds tests and the hardware-in-the-loop work, both imminent.

## 3. Non-prim transducers

Candidates, in rough order of likelihood; each is a `Sensor` or `Actuator` subclass in the lib (or a user's script)
with no prim:

| Kind | Examples | Needs |
|---|---|---|
| **IIoT-backed**, hardware in the loop | an MTConnect-current sensor (a real machine's state drives its twin); an MQTT topic sensor and actuator; a Kafka equivalent; a real PLC reading simulated sensors | the lib's `iiot` adapters (ADR-0048) |
| **Test fakes** | a scripted or replayed sensor (a recording), a recording actuator; Tier 1 tests of segment logic and the testbeds repository's tests without Isaac Sim | nothing |
| **Virtual** | a clock or step counter, a timer, a parameter register (recipe values a controller writes), a computed sensor (cycle time, throughput) over the component's other transducers | `ref()` |
| **Discrete-event stand-ins** | a queue or station of a DES model as a transducer, event simulation mixed with Isaac visuals in one component (the testbeds repository has a discrete-event testbed) | a step hook |
| **Co-simulation results** | a process model in the coprocessor (force, temperature) as sensors, its inputs as actuators | the coprocessor client |
| **Vendor-controller forwarders** | an actuator that forwards to a ROS 2 action or an OPC UA node; a sensor that reads one | the transports of §4 |

A component may mix prim and non-prim transducers; the segment engine does not care (it drives the component
interface). A transducer that reads the outside world is sampled on the physics step like any other (the engine's
clock, §4.2).

## 4. IIoT transports for components (use case 1)

**What it is.** The same component models and frames the Segment API serves (ADR-0006/0007; `segment-protocol.md`),
carried over a messaging protocol instead of HTTP and the stream: a client writes commands to a topic or register
block, reads actuals and states from another. Built the way the Segment API is built: from transducers, sensors,
actuators and automation components, on the `SegmentEngine`. Two audiences (the user, 2026-11-10): systems that
exchange control data over the protocols they already speak, and **educational testbeds** that don't need the Segment
API's precision (a class drives a cell from Node-RED, a PLC trainer, a dashboard).

### 4.1 Architecture

- **One family, the segment servers** (the user, 2026-11-10: one naming, in place of the Segment API rather than
  beside it): `control/segment/servers.py` holds `SegmentServer`, what every server shares (the engine, built from the
  components or given; the title, the models, `step()`, the queue methods, the info document), and
  `MessagingSegmentServer`, the base of the protocol servers. `SegmentApi` (`server.py`, HTTP + the stream) is the
  reference member and keeps its name, the protocol's; `MqttSegmentServer`, `KafkaSegmentServer` and
  `ModbusSegmentServer` carry the same frames over their protocols. A script constructs **one** of them from its
  components, exactly as it constructs a `SegmentApi`, and steps it; a script that wants several builds the
  `SegmentEngine` first and gives it to each (one clock, one queue, one writer per component). `SegmentEngine` keeps
  the clock, the frame queue, the one-writer rule and the halt policy; a server maps engine events to messages and
  messages to commands.
- **Each messaging server runs on its own thread**, exactly as `ApiHost` runs uvicorn (ADR-0024,
  `threading-model.md`): the protocol library's loop (async or blocking) lives inside that thread; the engine's step
  callback stays on Isaac's main loop and exchanges frames with the server through the engine. **No async reaches
  the author's code** (the user's constraint): a behavior script constructs a server the way it constructs a
  `SegmentApi` (`MqttSegmentServer(cell, host=…)`, `.start()`, `.step()`, `.stop()`), and a transducer or component
  never sees a coroutine.
- **Commands: the latest value wins by default** (the user, 2026-11-10). The newest command per component received
  since the last step is applied on the next step, whatever else arrived in between: a PLC's, a dashboard's, a
  classroom's semantics, and the MTConnect shadow's. The engine polls its registered **command sources** at the start
  of every step (`SegmentEngine.add_command_source`); a messaging server's source hands over the merged newest
  commands as one frame. `commands="queue"` gives the Segment API's semantics instead (every message one queued
  frame, in order); Modbus is latest-only (registers hold values, not messages). `publish_every` publishes every n-th
  frame for consumers that want 5 Hz from a 60 Hz simulation.
- **Serialization is one mechanism for every protocol:** a frame is a pydantic model; JSON on the wire for
  topic-based protocols (MQTT, Kafka), with the schema the Segment API already publishes; a **register map** for
  Modbus (each numeric field to a register block with a declared encoding, generated from the model, served as a
  page). Codegen emitting topic names and the register map alongside the typed client is not done.
- **Discovery without the Segment API: the server documents itself.** Every messaging server can run a small
  **info HTTP server** (`InfoServer`, the standard library's `http.server` on its own thread, no FastAPI). Its root
  ``/`` is the entry point (the user, 2026-11-10): one HTML page with the server's identity and status, a menu, the
  addresses, the components with their sensors and actuators, and the server's own documentation (`documentation()`:
  for Modbus the register map rendered inline); ``/info`` is the `SegmentServerInfo` document as JSON, and the
  server's files follow (`pages()`: for Modbus ``/map.md`` and ``/map.json``). Modbus runs it on ``port + 1`` by
  default; MQTT and Kafka publish the same document on their ``info`` topic and run the page only when asked
  (`info_port`). Where a Segment API serves the same
  engine, ``GET /api/segment/servers`` lists every server of the segment, itself included.
- **Lives in the lib** (`control/segment/`, Isaac-free), each protocol an **optional extra** of `amt-dtp-iss`
  (`paho-mqtt` is a hard dependency already, ADR-0048; `kafka`, `modbus`), all pure Python so the extension bundles
  them (§4.4). Tested at Tier 1 with fake clients, and Modbus with pymodbus's own client against the in-process server.

### 4.2 The subset, and timing

A server declares the **subset** of the Segment API it offers in its info document (`SegmentServerSubset`), rather
than implying parity:

| Segment API | MQTT, Kafka, latest (default) | MQTT, Kafka, queue | Modbus |
|---|---|---|---|
| One command frame per physics step, queued, numbered | the newest commands per component since the last step, applied on the next (a burst collapses to its last message) | one message, one queued frame, in order | the newest per transducer block, applied on the next step |
| Accepted-then-applied acknowledgement, a failed frame halts the queue | no acknowledgement in band; rejections on ``errors``; the halt is published as the status event | the same | a bad write is a Modbus exception; the halt is discrete input 0 and the state register |
| Stream events, retransmission buffer (`segment-protocol.md`) | a retained last-state message (MQTT); replay where the broker keeps history (Kafka) | the same | polling |
| Working counter (fieldbus role) | dropped, or carried in the frame | the same | dropped |

**Clock.** The simulation owns the clock (`080-Interoperability.md`, "Time"); a server publishes each step's actuals
and takes in the commands that arrived since the last step. The planned timing modes (lockstep, as fast as possible,
paced; `segment-protocol.md`, "Planned") decide what a late or missing command does; a server declares which modes
it supports. A real controller in the loop over Modbus needs the **paced** mode (soft real time), which the engine
does not have yet: the servers target lockstep and as fast as possible (dashboards, education, data capture), and
paced control is a stated later step. Fine-grained, step-exact control is the Segment API's job.

### 4.3 Protocol feasibility

Policy: permissive licenses only; anything else is the user's decision before it is added (`AGENTS.md`, "Ask first";
`check-licenses.py` resolves the closure). Two further requirements from the user (2026-11-10): every library must be
**pure Python** (a `py3-none-any` wheel with a pure closure), so that bundling it in the extension cannot disturb Isaac
Sim's environment, and the transport API must stay as easy as the Segment API, so "Sync API" is whether the library
offers a blocking API usable inside the transport's thread without an event-loop adapter (an async-only library is
still usable, since the thread owns a loop, at the cost of that adapter). Verified 2026-11-10 with the license script
and `pip download` (the wheel tags); re-check before adding anything.

| Protocol | Library | License | Pure Python | Sync API | Verdict |
|---|---|---|---|---|---|
| **MQTT** 5 / 3.1.1 | `paho-mqtt` ≥ 2.1 | EPL-2.0 OR BSD-3-Clause (the policy takes BSD; ADR-0048) V | yes V | yes: `loop_start()` runs the network loop on a thread V | **built** (§4.5); a lib dependency already |
| **Kafka** | `kafka-python` 3.0 | Apache-2.0 V (the script, 3.0.13) | yes V (`py3-none-any`, no dependencies; compression codecs are extras) | yes (blocking producer, polling consumer) | **built** (§4.5), the `kafka` extra; maintained (2.2.x through 2025, 3.0 after V, [PyPI](https://pypi.org/project/kafka-python/)) |
| Kafka (alternative) | `confluent-kafka` | Apache-2.0 V ([LICENSE](https://sources.debian.org/src/python-confluent-kafka/2.12.2-1/LICENSE)); librdkafka BSD-2 ❓ | **no**: a C extension on librdkafka, platform wheels | yes | rejected (not pure Python) |
| **Modbus** TCP | `pymodbus` 3.16 | BSD-3-Clause V (the script, 3.16.2) | yes V (`py3-none-any`, no dependencies; serial is an extra) | yes (blocking clients; the server is asyncio, run on a thread inside the transport) | **built** (§4.5), the `modbus` extra |
| **OPC UA** | `asyncua` 2.1 (opcua-asyncio) | **LGPL-3.0-or-later** V (the script); the rest of its closure permissive V | **no**: pulls `cryptography` (a compiled abi3 wheel) and `cffi` V (`pip download`) | async, with the `asyncua.sync` wrapper V ([FreeOpcUa](https://freeopcua.github.io)) | **proposed, not bundled**: §4.6 (the user's decision) |
| OPC UA (sync) | `python-opcua` (`opcua`) | LGPL-3.0 V | no (the same closure) | yes | no: deprecated, its README points to opcua-asyncio V |
| **MTConnect** (publishing) | SHDR to a cppagent; no device-model library | — | — | — | **back burner** (the user): until a Python library handles the device model and validates input against the standard |
| **ROS 2** | `rclpy` | Apache-2.0 V, but not pip-installable: needs a ROS 2 install | — | — | **not a lib transport**: §5 (Isaac Sim's own bridge plus a shim) |
| WebSocket / SSE | FastAPI on `ApiHost` | MIT V | yes | via `ApiHost` | **excluded** (the user, 2026-11-10): the same thing as the Segment API's stream |
| ZeroMQ | `pyzmq` (BSD-3, bundling libzmq under MPL-2.0 V) | — | no (libzmq) | yes | **excluded** (the user, 2026-11-10): not used in manufacturing |
| AMQP (RabbitMQ) | `pika` | BSD-3-Clause ❓ | yes ❓ | yes: `BlockingConnection` ❓ | not planned; low priority, feasible if asked |
| OPC UA PubSub, EtherNet/IP, PROFINET, EtherCAT | vendor stacks or C libraries on the adapter/server side | — | — | — | out of scope: a simulated device as a fieldbus *slave* is a separate product |

### 4.4 Licensing and bundling

Every extra is checked with `check-licenses.py` before it is added and listed in `iss/THIRD-PARTY-NOTICES.md`. The
extension bundles (`pip_prebundle`) only extras whose closure is permissive **and pure Python** (ADR-0050): `kafka` and
`modbus` qualify; an extra that pulls a compiled wheel or a copyleft license stays an extra the user installs outside
Isaac Sim (or runs as a bridge process). The record's `[bundled]` section (ADR-0036) lists what the extension ships.

### 4.5 As built (2026-11-10, ADR-0050)

`iss/src/amt/dtp/iss/control/segment/` (the family renamed from `control/transport/` the same day on the user's
review), tested in `iss/tests/control/test_segment_servers.py` (the messaging base through a minimal server: modes,
`publish_every`, the outbox, the info server; MQTT on a fake paho client; Kafka on a fake producer and consumer; the
HTTP API as a member of the family) and `test_segment_modbus.py` (the register map; the Modbus server served by
pymodbus in-process and driven with pymodbus's own TCP client on a free port; its info server):

- **`servers.SegmentServer`**: the family's base: the engine (built from the components, or given), `title`,
  `description`, `version`, the model types, `fingerprint`, `latest`, `step()`, `enqueue`, `pending`, `clear`,
  `resume`, `info()` → `SegmentServerInfo` with the declared `SegmentServerSubset` and the protocol's `_addresses()`;
  every server attaches itself to its engine (`SegmentEngine.attach_server`, `servers`). **`SegmentApi(CoreApi,
  SegmentServer)`** is the HTTP member (`protocol = "http"`, the full subset, addresses: the URL, the docs, the client
  module); ``GET /api/segment/servers`` lists every server of its engine.
- **`servers.MessagingSegmentServer`**: the protocol servers' base: `start()` runs `_connect` on the server's thread
  and raises what it raised; `stop()` disconnects and joins. The engine's listener only queues events into an outbox
  (a full outbox drops the oldest event and counts `dropped_events`); the thread publishes them and, when idle for
  `poll_interval`, calls `_poll()` for pull-based protocols. `receive(payload, component=None)` is the command intake
  (a whole frame, or one component's commands), validated by the engine's frame model whatever the mode; in
  **latest** mode (the default) it replaces the component's pending commands (`pending_commands`), which the engine
  pulls as one frame at the start of the next step through its **command source**; in **queue** mode it enqueues.
  A rejected command is a `CommandRejected` (`INVALID_FRAME`, `QUEUE_FULL`) the server reports back where it can.
  `publish_every` publishes every n-th frame (status and config always). `info_port` runs the `InfoServer`.
- **`SegmentEngine.add_command_source`**: the engine polls its sources at the start of every step (with its lock) and
  appends what they return to the queue; a source that fails or exceeds the capacity is logged and skipped.
- **`mqtt.MqttSegmentServer`** (`paho-mqtt`): under a root topic (the title as a topic segment by default) ``info``
  (retained; republished after every status change), ``frame``, ``status`` (retained), ``config``, ``errors``;
  subscribes ``commands`` (a whole frame) and ``commands/<component>``. QoS per server; the retained messages are
  cleared on stop. paho's loop thread delivers commands; publishing is thread-safe.
- **`kafka.KafkaSegmentServer`** (`kafka-python`): topics ``<prefix>.info``, ``.frame``, ``.status``, ``.config``,
  ``.errors``; consumes ``<prefix>.commands`` (a message keyed with a component id is that component's commands).
  Consumer group per segment instance by default; the consumer is polled on the server thread. Topics are the
  cluster's to create.
- **`modbus.ModbusSegmentServer`** (`pymodbus`) with **`registers.py`**: the register map generated from the
  component models (input registers and discrete inputs for actuals, holding registers and coils for commands, each
  transducer's fields contiguous in model order with dotted paths; `float32`, `int32`, `uint16` for string
  `Literal`s, `bool`, fixed tuples of floats; the rest listed as unmapped), a header (sequence, steps, physics time,
  state, config revision; `halted` as discrete input 0; a control word whose bits resume or clear), the map in the
  info document, as `RegisterMap.markdown()` / `html()` for an asset's folder and the info server's page, and on
  the info server (the page at ``/`` with the map inline, ``/map.md``, ``/map.json``, on ``port + 1`` by default). Latest value wins per transducer block: a client's write marks the block
  (pymodbus's device action hook, on the server loop), the next poll reads the block, builds the command model and
  hands it to `receive` as the component's newest commands; the readback stops refreshing a block once the client
  wrote it (decided on the server loop, so the two cannot race). pymodbus's asyncio server runs on a second thread of
  the server; every register access is scheduled on that loop. pymodbus 3.16 deprecates its classic datastore in
  favor of `SimDevice` / `SimData` (used here); its `StartTcpServer` helpers handle one server per process, so the
  server constructs `ModbusTcpServer` itself.
- **User docs:** Asset Development › MQTT, Kafka and Modbus (`085-Segment-Servers.md`): standalone-first, the
  latest-value rule, the map and how a testbed developer finds it.
- **Not done:** codegen does not yet emit topic names or the register map into generated clients (the info document
  carries them); the paced timing mode (§4.2); Sparkplug B; a route on the Management API listing the segments and
  servers of a running instance (today each segment's own servers list themselves).

### 4.6 OPC UA and the LGPL

The only maintained Python OPC UA library, `asyncua` (opcua-asyncio), is LGPL-3.0-or-later, and its closure pulls
`cryptography` and `cffi`, compiled wheels (§4.3). Two questions, answered separately.

**Does the LGPL fit an Apache-2.0 project?** Yes, as a dependency; what matters is how it is conveyed. Under
[LGPL-3.0 §4](https://spdx.org/licenses/LGPL-3.0-only.html) a "Combined Work" (an Application that uses the
Library's interface, combined with it) may be conveyed "under terms of your choice", so our code stays Apache-2.0,
provided: (a) each copy states that the Library is used and is covered by the LGPL; (b) the GPL and LGPL texts are
included; (c) runtime copyright notices, if any, include the Library's; (d) either the Minimal Corresponding Source
is conveyed with the means to relink, **or** "a suitable shared library mechanism" is used that uses a copy of the
Library already on the user's system and works with an interface-compatible modified version; (e) installation
information only where GPL §6 would require it. The FSF's position for languages where linking is an import
([The LGPL and Java](https://www.gnu.org/licenses/lgpl-java.html), read on a mirror 2026-11-10 ❓ the gnu.org copy
rate-limited): an application that imports an LGPL library is a combined work; the distributor must let users relink
with a modified library, must not forbid reverse engineering for debugging it, must ship the library's source **if**
the library itself is shipped, and need not release the application's own source; "the LGPL works as intended with
all known programming languages". Python's `import` of a separately installed package is the §4(d)(1) mechanism:
the user's copy is used, and a modified, interface-compatible `asyncua` drops in.

**What our policy adds.** ADR-0025/ADR-0040 clear only permissive licenses for what we ship; the Apache Software
Foundation's policy, the usual reference, puts the LGPL in Category X (may not be distributed by Apache projects) but
allows relying on it "when they support an optional feature", with instructions for obtaining it
([ASF third-party licenses](https://www.apache.org/legal/resolved.html) V). That is the shape to copy:

| Route | Licensing | Bundling | Verdict |
|---|---|---|---|
| **A. An `opcua` extra, never bundled** | §4(a)-(c) notices in `THIRD-PARTY-NOTICES.md`; §4(d)(1) by import; nothing LGPL in the zip | the user installs `amt-dtp-iss[opcua]` into the environment that runs the transport; inside Isaac Sim that is Kit's Python (its pip support), which also decides whether `cryptography`'s compiled wheel coexists with Kit's own ❓ | **recommended for the lib**: the transport's code is ours (Apache-2.0), the library is the user's |
| **B. Bundle `asyncua` in `pip_prebundle`** | we convey the Library: its license texts and source (the wheel is source) travel with it; relinking is replacing the folder | adds a copyleft license and two compiled wheels to the extension zip | **rejected** (ADR-0025/0040; not pure Python) |
| **C. A bridge process** (like the coprocessor) that consumes the Segment API stream and serves OPC UA | its own distribution with its own notices; the extension zip stays clean | the user runs it beside Isaac Sim; a second process to launch and supervise | the fallback where route A's install into Kit's Python fails; also right for a plant where OPC UA servers live on their own machine |

**Decision (the user, 2026-11-10): OPC UA is excluded from the lib and the extension altogether.** The reasons,
recorded so they travel with the design: (1) distribution, not linking, is the problem: the LGPL permits the use,
but the extension cannot ship the library under ADR-0025/0040, and its closure (`cryptography`, `cffi`) is not
pure Python, which the extension's prebundle rule forbids regardless of license; (2) an `opcua` extra in the lib
would import inside Isaac Sim only after a manual install into Kit's Python, so a behavior script using it would
fail at start on every normal installation, which confuses more than it helps; (3) use case 1 (a segment served
over OPC UA from inside Isaac Sim) is therefore not worth a half-measure, while use case 2 (a controller's
supervisory interface, running outside Isaac Sim, §6) is where OPC UA belongs. **When use case 2 needs it, a
separate package** (for example `amt-dtp-iss-opcua`, Apache-2.0 itself, depending on `amt-dtp-iss` and on
`asyncua`) implements `SegmentServer` like the others and is installed only where it runs; nothing LGPL ever
enters this repository's wheels or the extension zip, and nothing is forked. A different license for that package
is not needed: separate distribution is what isolates the obligations.

## 5. ROS 2: Isaac Sim's own bridge, plus a shim

**What Isaac Sim provides** (6.2.0; V from the research repository's probes on 2026-10-30 and NVIDIA's
[ROS 2 bridge docs](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/py/source/extensions/isaacsim.ros2.bridge/docs/index.html)):
the bridge `isaacsim.ros2.bridge` (OmniGraph nodes that publish joint states, the clock, TF, images, point clouds and
subscribe to joint commands and twists, with service nodes), bundled ROS 2 Humble and Jazzy libraries so no system ROS
2 install is needed, also on Windows; `isaacsim.ros2.sim_control` (ROS 2 services to load a world, play, pause, step,
spawn); and, new in 6.2, `isaacsim.ros2.control`, a ros2_control controller manager **inside** Isaac Sim stepped by
physics, with the articulation as its hardware. Custom message packages need a sourced ROS 2 workspace V. Isaac Sim
6.2 launches with Zenoh as the middleware V.

**The user's current use case** (the research repository `testbed-happiness/iss-proto-research`, read-only; its
"Robot Control", "The Control Chain" and "Control Architectures Compared" pages): one ROS 2 stack (MoveIt 2 and
ros2_control on Jazzy, in a Linux container) drives both the digital cell and the physical cell; only the hardware
plugin changes (Isaac Sim, FANUC's driver, or a mock). Its design is **ISS owns the scene, ROS 2 owns the robots**,
through Isaac Sim's own ROS 2 support; the Segment API sits one layer *below* a controller (between a controller and
the drives, like a fieldbus), so an ISS route for ROS-driven robots means building a controller layer first (its
proposal "Segment API: Behaving Like a Controller"). Kafka sits above the cell as the event backbone, never in the
command loop; commands to a cell are request and reply (its D-0016).

### 5.1 Connector or bridge: the analysis

| | An ISS ROS 2 connector (a transport of §4) | Isaac Sim's own bridge |
|---|---|---|
| What it exposes | component frames (our typed models) as ROS 2 messages | prims: joint states and commands, clock, TF, sensors, in standard messages |
| Message types | **custom**: one `.msg` per component model, built with `ament` in a ROS 2 workspace (rclpy has no runtime-defined messages ❓), or JSON in `std_msgs/String` (loses the typed contract) | standard `sensor_msgs`, `geometry_msgs`, … that MoveIt and ros2_control already speak |
| Dependency | `rclpy` is not pip-installable; the connector runs in a process with a ROS 2 install (a bridge like the coprocessor), bridging to the Segment API over HTTP | none beyond Isaac Sim; NVIDIA maintains it against each release |
| Controllers | we would re-implement what ros2_control is: interpolation, limits, a controller manager | ros2_control inside Isaac Sim (6.2) *is* the controller layer; MoveIt plans against it |
| Fit with the real cell | a second, ISS-shaped interface the real cell doesn't have | the same stack on both cells; sim and real differ by the hardware plugin only |
| What it adds that the bridge lacks | components beyond robots (a mill, a conveyor, a sensor without a prim), ISS's typed contract, the segment clock | — |
| Cost | high (message generation, a ROS 2 process, a controller layer) | zero to low |

**Conclusion.** For robots driven by a ROS 2 stack, use Isaac Sim's own ROS 2 support; do not build an ISS ROS 2
transport. ISS adds a **shim**, below. Revisit if NVIDIA drops the bridge, or if a ROS 2 consumer needs ISS's typed
contract (then the custom-message route, as a separate bridge process).

### 5.2 The ROS 2 adapter (the shim): what it is

An **extension** module (`amt.dtp.ise.ros2`, planned; it drives Kit's bridge extension through Kit's APIs and never
imports `rclpy`, so it is Isaac-bound and never in the lib) with one class, `Ros2Bridge`, that a behavior script
constructs beside its `SegmentApi`, or alone. Its constructor takes what every transport takes, the components or
an engine built first, plus:

| Argument | Meaning |
|---|---|
| `components` / `engine` | the automation component(s), or the `SegmentEngine` the script already built for its Segment API; with components alone the bridge builds an engine internally, as a transport does |
| `namespace` | the ROS 2 namespace every topic and node of this component sits under (`/mill_cell`); defaults to the component's id |
| `robots` | which articulation transducers ROS 2 drives: transducer ids from the component declaration (`["robot"]`), never prim paths (the prim is in the declaration already); the mill's articulation stays on the segment. A dict (`{"robot": "topics"}`) overrides the mode per robot: `"ros2_control"` creates an `isaacsim.ros2.control` controller manager over that articulation, `"topics"` the bridge's joint-state publisher and joint-command subscriber instead |
| `controllers` | the ros2_control parameter file for the `ros2_control` robots, as an `asset()` path beside the script; **optional**: by default the bridge generates one (the joint names from the articulation, the update rate from the physics step, `position` interfaces from the drive mode, a `JointTrajectoryController` and a `JointStateBroadcaster`), prints the controller names and puts them in the info document, since MoveIt's configuration in the container must name them. A file is for setups the default does not cover |
| `publish` | transducer ids whose actuals are published, lossily, as JSON on the bridge's generic publisher (`/<namespace>/<transducer>/actuals`) once per step; anything not a robot a ROS 2 node wants to see |
| `clock` | whether to create the `/clock` publisher from the simulation time, so ROS 2 nodes run with `use_sim_time` |
| `topics` (optional; the user, 2026-11-10) | a **topic map** overriding the derived names, so that an Isaac Sim asset matches a physical robot's topic structure exactly: a dict, or a YAML file beside the script (`asset("ros2/topics.yaml")`), keyed by what the bridge would derive (`robot/joint_states`, `robot/controller_manager`, `probe/actuals`, `clock`) with the name to use instead, absolute or relative to the namespace; joint names may be remapped the same way (`robot/joints: {A1: joint_1, …}`). Unmapped entries keep the derived names; the info document shows the names in effect |
| `mode` | the default for `robots` given as a list: `"ros2_control"` (the default) or `"topics"` |

**Why an engine at all, when the robot's data does not pass through it.** It does not: with `ros2_control` the
controller manager inside Isaac Sim writes the PhysX drives directly, and `/joint_states` comes from the bridge's
own node, not from a frame. The engine is there for three other reasons. It is the **registry**: the component
declaration (`MillCell`) names the transducers once, and the engine is what turns that into ids the bridge derives
topic and joint names from, so the Segment API, the transports and the ROS 2 topics agree on one naming. It is the
**arbiter**: the one-writer rule lives in the engine's step, so marking the robot read-only there is what makes a
Segment API write to the robot fail, whatever transport it came over. And it is the **clock and the frame
source**: the `publish` set and the `/clock` publisher are fed from the engine's step and its frames, so a mill's
state reaches ROS 2 at the same step boundary the Segment API reports it. A script that serves no Segment API and
hands every transducer to ROS 2 still has an engine, built by the bridge; it just never serves it.

**How the topic names follow from the component.** The bridge walks the component's declared transducers: an
articulation transducer `robot` in component `Mill_Cell` under namespace `/mill_cell` gets the controller manager
`/mill_cell/robot/controller_manager` (or the topics `/mill_cell/robot/joint_states` and
`/mill_cell/robot/joint_command`), and its joint names are the transducer's joint ids, the same names the
segment's models use (`A1`, `Spindle`) and that the controllers YAML must name; the bridge prints that map at
start and puts it in the info document. A published transducer `probe` becomes `/mill_cell/probe/actuals`. Nothing
is configured twice: the component declaration is the single source, as it is for the register map.

It does four things:

1. **Configures the bridge from the component definition.** For every articulation transducer the script names, it
   creates Isaac Sim's own pieces for that articulation: either an `isaacsim.ros2.control` controller manager (the
   robot's USD articulation as the hardware, ros2_control's controllers from a YAML the script points at) or the
   OmniGraph publish-joint-state and subscribe-joint-command nodes (the "topics only" route), plus the `/clock`
   publisher, with the topic names and the joint names derived from the component's ids. The author declares the
   robot once and gets both the Segment API and the ROS 2 side, with one naming.
2. **Enforces the ownership rule in the engine.** An articulation handed to ROS 2 is marked **read-only in its
   segment**: the Segment API (and every transport) still observes it (actuals, states, recording), but a command
   frame that writes its actuators fails with a typed error (`ACTUATOR_OWNED`, naming the owner `ros2`), which halts
   the queue like any failed frame. One writer per actuator, enforced where the writes arrive.
3. **Publishes the rest, lossily.** Transducers the script lists under `publish` get the bridge's generic publisher:
   their actuals as JSON in `std_msgs/String` on `/<namespace>/<component>/<transducer>/actuals`, once per step. Not
   typed, documented as the lossy path; a ROS 2 node that wants the mill's state parses JSON.
4. **Documents itself.** What it created (topics, the controller manager, the joint-name map, the read-only
   actuators) appears in the segment API's info document under ``ros2`` and in the Management API's listing.

How the controller manager is configured programmatically (a node, a YAML path, or both) follows NVIDIA's
`isaacsim.ros2.control` documentation at implementation time ❓ (the research repository's demos configure it by
hand today V).

```mermaid
flowchart LR
    subgraph ISAAC["Isaac Sim (the extension)"]
        BS["Behavior script"] --> C["AutomationComponent<br/>mill, robot, conveyor, probe"]
        C --> E["SegmentEngine<br/>(one clock, one queue,<br/>one writer per actuator)"]
        E --> API["SegmentApi<br/>HTTP + stream, port 8020"]
        E --> T["Transports (§4)<br/>MQTT, Kafka, Modbus"]
        BS --> R["Ros2Bridge (the shim)"]
        R -- "creates, names" --> B["Isaac Sim ROS 2 bridge<br/>ros2_control manager, joint state,<br/>clock, generic publisher"]
        R -- "robot: read-only" --> E
        B -- "commands the joints" --> ART["Robot articulation (PhysX)"]
        C -. "reads" .-> ART
    end
    subgraph ROS["ROS 2 graph (a container, Jazzy over Zenoh)"]
        MV["MoveIt 2"] --> JTC["joint trajectory controller<br/>(ros2_control, inside Isaac Sim)"]
        RV["rviz, ros2 CLI, nodes"]
    end
    subgraph CLIENTS["Segment API clients"]
        GC["Generated Python client<br/>(mill, conveyor commands)"]
        PLC["PLC over Modbus,<br/>dashboard over MQTT"]
    end
    JTC --> B
    B -- "/clock, /joint_states, TF,<br/>/…/actuals (JSON)" --> RV
    GC --> API
    PLC --> T
```

### 5.3 From an asset developer's perspective

Today, a script with a cell of a mill, a robot and a conveyor serves one Segment API:

```python
class MillCell(AutomationComponent):
    mill: ArticulationTransducer = transducer("Mill")
    robot: ArticulationTransducer = transducer("Robot")
    conveyor: ConveyorActuator = transducer("../Conveyors/Infeed")
    probe: DistanceSensor = transducer("Probe")


class MillCellScript(BehaviorScript):
    def on_play(self) -> None:
        self._cell = MillCell(prim=self.prim_path)
        self._api = SegmentApi(self._cell, port=8020)
        self._api.start()

    def on_physics(self, current_time: float, delta_time: float) -> None:
        self._api.step(physics_time_step=delta_time, timeline_time=current_time)

    def on_stop(self) -> None:
        self._api.stop()
```

With the shim, the robot is handed to ROS 2 in two lines, the engine is shared, and nothing else changes:

```python
from amt.dtp.ise.ros2 import Ros2Bridge   # planned


class MillCellScript(BehaviorScript):
    def on_play(self) -> None:
        self._cell = MillCell(prim=self.prim_path)
        self._engine = SegmentEngine(self._cell, name="Mill Cell")
        self._api = SegmentApi(self._engine, port=8020)
        self._ros2 = Ros2Bridge(
            self._engine,
            namespace="/mill_cell",
            robots={"robot": "ros2_control"},          # the robot's joints: a controller manager inside Isaac Sim
            controllers=asset("ros2/controllers.yaml"),  # ros2_control's controllers, beside the script
            publish={"probe", "conveyor"},             # the rest: JSON on the generic publisher (lossy)
            clock=True,
        )
        self._api.start()
        self._ros2.start()

    def on_physics(self, current_time: float, delta_time: float) -> None:
        self._engine.step(physics_time_step=delta_time, timeline_time=current_time)

    def on_stop(self) -> None:
        self._ros2.stop()
        self._api.stop()
```

What each side's client then does to move the robot and run the mill:

```python
# A Segment API client (generated): the mill and the conveyor, one frame per physics step, queued.
client = MillCellClient("http://127.0.0.1:8020")
client.write([MillCellCommandFrame(components=MillCellComponentCommands(
    Mill_Cell=MillCellCommands(mill=MillCommands(A1=A1Commands(position=30.0)),
                               conveyor=ConveyorCommands(velocity=0.5))))])
# Writing the robot here fails: {"code": "ACTUATOR_OWNED", "transducer": "robot", "owner": "ros2"}

# A ROS 2 client: MoveIt plans, the controller inside Isaac Sim follows; the usual tooling, nothing from ISS.
from moveit.planning import MoveItPy
robot = MoveItPy(node_name="mill_cell_planner")
arm = robot.get_planning_component("robot")
arm.set_goal_state(configuration_name="home")
arm.plan_and_execute()            # over /mill_cell/robot/joint_trajectory_controller, inside Isaac Sim
```

| From the asset developer's seat | Segment API | ROS 2 through the shim |
|---|---|---|
| What you write in the script | `SegmentApi(cell, port=8020)` | `Ros2Bridge(engine, robots={"robot": "ros2_control"}, …)` beside it |
| Who commands the robot | any client of the generated Python module, one frame per physics step, queued, acknowledged, halting on failure | MoveIt 2 and ros2_control's controllers (inside Isaac Sim), on their own cycle, stepped by physics |
| Message types | the component's pydantic models, generated clients, a fingerprint | standard ROS 2 messages (`JointState`, `FollowJointTrajectory`), no ISS types |
| Timing | the simulation owns the clock; lockstep or as fast as possible | the simulation owns the clock (`/clock`); ROS nodes follow it with `use_sim_time` |
| What the other side sees | the robot's actuals and states in every frame, recorded; writes rejected | `/joint_states`, TF, the clock; the mill and the conveyor as JSON, lossy |
| Tooling | Python, `curl`, the generated client, the docs at `/api/docs` | `rviz`, `ros2 topic`, MoveIt, the research repository's containers |
| What you must know | nothing about ROS 2 | ros2_control's controller YAML; the joint names the shim derives (it prints them) |
| Choose it when | the thing is not a robot (a mill, a conveyor, a sensor), or a client needs step-exact, replayable control | a ROS 2 stack must drive the same robot in simulation and for real |

```mermaid
sequenceDiagram
    participant S as Behavior script
    participant E as SegmentEngine
    participant A as SegmentApi
    participant B as Ros2Bridge / Isaac bridge
    participant M as MoveIt + ros2_control
    S->>E: SegmentEngine(cell)
    S->>A: SegmentApi(engine).start()
    S->>B: Ros2Bridge(engine, robots={"robot": "ros2_control"}).start()
    B->>E: mark robot's actuators read-only (owner ros2)
    B->>B: create controller manager, /clock, joint state nodes
    loop every physics step
        S->>E: step(dt)
        E->>A: frame (mill, conveyor, robot actuals)
        M->>B: joint trajectory (ros2_control writes the drives)
        B-->>M: /joint_states, /clock
    end
    Note over A,E: a client frame that writes the robot fails: ACTUATOR_OWNED
```

### 5.4 Performance against plain ROS 2 and Isaac Sim

The data path at runtime is NVIDIA's bridge unchanged: ros2_control's manager writes the PhysX drives and the bridge's
nodes publish `/joint_states`, `/clock` and TF exactly as they do without ISS. The shim adds work only (a) at start,
creating the nodes and the manager from the component declaration, and (b) per step: the engine reading the robot's
actuals for the frame (a duplicate of the joint-state read the bridge does, microseconds per articulation), the
ownership check (a set lookup per command), and the JSON publication of the `publish` transducers (a few hundred
bytes per transducer per step). None of it is on the ROS 2 side's critical path; the expected difference against
plain ROS 2 + Isaac Sim is negligible, and `publish_every` bounds the JSON cost where it matters. The real
performance variables stay where they are today: the physics rate, the controller manager's update rate inside
Isaac Sim, and the middleware (Zenoh in 6.2) between Isaac Sim and the container. ❓ To be measured in the first
Tier 3 run with ROS 2 (frame time with and without the shim, the research repository's demo as the baseline).

### 5.5 What the shim needs from the engine (lib work, small), and the decisions taken

**Decided (the user, 2026-11-10):**

- **A ROS-driven robot's actuals stay in every frame**, read-only: the Segment API and the messaging servers keep
  observing and recording it; only its actuators are owned.
- **A command for an owned actuator fails the whole frame**, and never silently. The error reaches the caller
  twice, early and late. *Early, at intake:* the engine knows the owners, so `enqueue` / `submit` reject a frame
  that names an owned actuator with `ActuatorOwnedError`; the Segment API answers the write with **HTTP 409** and
  the coded detail (`ACTUATOR_OWNED`, the component, the transducer, the owner), `execute` the same, and a
  messaging server publishes a `CommandRejected` with that code on its ``errors`` topic (Modbus: the control
  word's register write is answered with a Modbus exception, and the rejection is logged). *Late, at the step:*
  a frame that was queued before the ownership changed fails as any failed frame does: the component's status is
  `failed` with the typed `ACTUATOR_OWNED` error in the response frame, the segment **halts**, and the status event
  (`frame_failed`) goes out on the stream and the topics. A halted queue is the opposite of silent: nothing moves
  until the client resumes or clears. Generated clients carry the owner in the actuator field's schema
  (`x-owner`), so a client can tell before writing.
- **The first target is Isaac Sim 6.2 with ROS 2 Jazzy over Zenoh, on Windows**, the setup the research
  repository's demos run and the only one we can verify; others may follow. Over Zenoh a router must run (ADR-0051,
  amendment of 2026-11-12; §5.6); Fast DDS is the no-infrastructure fallback.

**The lib change:** an **owner** per actuator in the component interface, `AutomationComponentBase.actuator_owner(id)
-> Optional[str]` (None: the segment), set by the shim; `SegmentEngine` checks it at intake (`ActuatorOwnedError`)
and at the step (`ComponentWriteError`, code `ACTUATOR_OWNED`) before calling the component, so the rule holds for
every server. That is the only lib change; everything else is the extension's.

### 5.6 As built (2026-11-10, ADR-0051; run inside Isaac Sim 2026-11-12)

- **Lib, `control/component.py`:** `AutomationComponentBase.actuator_owners` / `actuator_owner(id)` /
  `set_actuator_owner(id, owner)` (a dict on the instance; a sensor id or an empty owner is refused), and
  `ActuatorOwnedError` (`error_code = "ACTUATOR_OWNED"`, `.owned` triples, `.component` / `.transducer` / `.owner`).
- **Lib, `control/segment/engine.py`:** `owned_actuators(frame)`, `check_owners(frame)` (the early check: `enqueue`,
  `submit`, `submit_many` raise `ActuatorOwnedError`), and the late check in `step()` (a queued frame naming an owned
  actuator fails that component with a `ComponentWriteError` of `ActuatorOwnedError`s before the component is
  written: status `failed`, errors coded `ACTUATOR_OWNED`, the segment halts, the status event says `frame_failed`);
  `extras`, a dict every server's info document carries (`"ros2"`: the bridge's document). `models.py`:
  `ErrorCode.ACTUATOR_OWNED`, `ComponentDescription.owners`, `SegmentInfo.extras`.
- **Lib, servers:** `SegmentApi` answers a write or execute naming an owned actuator with **HTTP 409** and the coded
  detail (`code`, `component`, `transducer`, `owner`, `owned`); `MessagingSegmentServer.receive` reports a
  `CommandRejected` with `ACTUATOR_OWNED`; `/info` and `/servers` show the owners and the extras.
- **Lib, `control/_ros2.py` (private, ADR-0049):** the bridge's **plan**: `build_plan(component, robots, joints,
  namespace=, publish=, clock=, topics=, update_rate=, controllers=)` → `Ros2Plan` (`robots` → `RobotPlan`: mode,
  USD joints, the ROS joint names, the manager's namespace, the controller, the topics-mode topics, the parameter
  file text; `publishers`; `clock`; `document()`), `controllers_yaml()` (the generated ros2_control parameter file with
  the ``/**/`` keys the research repository found necessary, a `JointStateBroadcaster` and a
  `JointTrajectoryController` with goal tolerances), `load_topic_map()` (JSON always, YAML when PyYAML is importable),
  the name rules (`ros_name`, `resolve`). Tested in `tests/control/test_ros2_plan.py`; the owners in
  `test_actuator_owners.py` (the component, the engine early and late, the HTTP 409, the messaging rejection).
- **Extension, `amt/dtp/ise/ros2.py`:** `Ros2Bridge(SegmentServer)` (protocol ``ros2``; listed by
  ``GET /api/segment/servers`` with the plan as its addresses; one component per bridge). `start()` enables
  `isaacsim.ros2.bridge` (and `isaacsim.ros2.control` when a robot is in `ros2_control` mode), marks the robots'
  actuators owned by ``ros2``, puts the plan under `engine.extras["ros2"]`, creates the clock graph
  (`OnPlaybackTick` → `ROS2PublishClock` with `IsaacReadSimulationTime`), a topics-mode graph per such robot
  (`ROS2PublishJointState`, `ROS2SubscribeJointState` → `IsaacArticulationController`), the generic publishers on
  Isaac Sim's bundled rclpy (`std_msgs/String`, the frame's actuals as JSON), and a Kit update subscription that, once
  the timeline plays and ros2_control's backend is ready, calls `Ros2ControlManager.setup(prim, parameter file,
  namespace=…)` per `ros2_control` robot (the parameter file written to a temp file from the plan). The engine's
  listener only queues the latest frame; the update callback publishes it. `stop()` tears the managers down,
  deletes the graphs, destroys the node, hands the actuators back and clears the extras. Isaac is imported only inside
  `start`, `stop` and the callback, so the module imports anywhere (verified outside Isaac Sim with the fake cell:
  the plan, the owners, the 409 path). The USD joint names come from `ArticulationTransducer.joint_names` (its model
  fields are converted names); `asset("ros2/…")` paths resolve beside the component's module.
- **First run inside Isaac Sim (Windows, 2026-11-12; Isaac Sim 6.2.0, the bundled ROS 2 Jazzy, headless, a local
  probe harness in `working/harnesses/`, gitignored):** a three-link, two-joint articulation built on a fresh stage,
  wrapped in an `AutomationComponent` and a `SegmentEngine` stepped from the physics step event, handed to
  `Ros2Bridge(engine, robots=["robot"])`, observed through Isaac Sim's bundled rclpy from inside Kit.
  - **With `rmw_fastrtps_cpp`, all 14 checks pass:** the plan (namespace `/probe_cell/robot`, the generated parameter
    file), the start (owners `{"robot": "ros2"}`, `extras["ros2"]`), the engine refusing a command for the owned
    robot, `/clock` published, `Ros2ControlManager.setup` once the backend was ready (the manager logged loading and
    initializing the `isaacsim_ros2_control/IsaacSimSystem` hardware), the `controller_manager` node discovered
    under the planned namespace, `joint_state_broadcaster` loaded, configured and activated through the manager's
    services (`before []; after [('joint_state_broadcaster', 'active')]`), joint states on
    `/probe_cell/robot/joint_states` with names `['J1', 'J2']`, the robot's actuals in every frame, the bridge listed
    as server `ros2` with its extras, and `stop()` handing the owners back and tearing the manager down. Kit exited
    0, 27 s wall.
  - **With `rmw_zenoh_cpp` (Isaac Sim's default) and no router, nothing is discovered:** Isaac Sim 6.2's ROS 2 environment defaults to Zenoh (`rmw_zenoh_cpp`, its `setup_ros_env` script), whose nodes find each other only through a Zenoh router, and 6.2 ships none: its bundled session configuration connects only to `tcp/localhost:7447` with multicast scouting off (V, `ise/isaac-sim/exts/isaacsim.ros2.core/jazzy/share/rmw_zenoh_cpp/config/DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5`); each
    ROS 2 context in the process (Isaac Sim's clock graph, the controller manager, the probe's node) logged `Unable
    to connect to a Zenoh router` and none saw the others: no clock, no manager node, no joint states, although the
    manager itself started and loaded its hardware. Over Zenoh a router is a deployment requirement (ADR-0051).
  - **Rule for code inside Kit that waits on the controller manager:** yield to Kit's update loop every iteration
    (`await omni.kit.app.get_app().next_update_async()`), because the manager's cycles are triggered by the ROS clock
    Isaac Sim publishes per frame (its log: `Using ROS clock for triggering controller manager cycles`); a wait that
    only spins rclpy blocks Kit's loop and the manager never answers (`load_controller` hung 15 s that way).
  - ❓ `/clock` read `0.3 s` at the fifth message although the timeline had played for longer; not investigated.
- **Decisions taken (the user, 2026-11-10):** §5.5. **Not yet done:** the research repository's live demo as the
  baseline and the performance measurement of §5.4; a run over Zenoh with a router; `x-owner` in the generated
  client's schema (the owner is in the info document today); the topics-mode graph's QoS and the generic publisher's
  QoS are the nodes' defaults.

## 6. The supervisory interface (use case 2): deferred, and the overlap

**What it is.** A controller (its own process or container) that holds the control logic exposes **supervisory** data
to the outside: setpoints to adjust, actions to execute (start, stop, change recipe), status to read. Sensors and
actuators are never exposed directly: the control logic is a firewall between control data (transducers) and
supervisory data. A helper that gets such an interface up quickly, on the same protocols as §4.

**Deferred.** It is a separate workstream: a second declarative layer (`setpoint()`, `action()`, `status()` in a class
body, the way `transducer()` declares transducers), a request-and-reply semantic (an action is accepted or rejected,
then completes or fails; a setpoint is validated before it is applied) that §4's cyclic frames do not have, and a
state machine the controller author owns. None of it blocks §4, and designing it needs the user's thought on what a
controller is in this platform (the research repository's "task runner" and link A are one answer). It is listed as
planned, with this section as its placeholder.

**Overlap with use case 1**, so that §4 is built to be reused:

| Shared (build once, in §4) | Different |
|---|---|
| the transport thread and lifecycle (`start`/`stop`, reconnect, a declared capability list) | what is exposed: supervisory models vs component frames |
| publishing a pydantic model on a topic / register block / address space, and reading one back; the schema-to-register and schema-to-node-id generation | request and reply for actions and validated setpoints, with ids and outcomes, vs cyclic frames |
| the declaration machinery (`DeclarativeComponentBase`'s pattern) and codegen of typed clients, topic names, register maps | where it runs: the controller process, on the generated segment client, vs the extension on the engine |
| the extras, licenses and notices; the Tier 1 fakes | the state machine and the firewall rules |

Roughly, the transport layer (§4.1's four points) is the larger half of any protocol's code and is shared whole; the
layers above differ. Building §4 with `publish_model` / `subscribe_model` primitives per protocol, with the frame
mapping on top, is what makes §6 cheap later.

## 7. Acceptance (for §4's first transport)

- A component with a fake sensor and a fake actuator (§3) served over MQTT with a fake paho client: each step
  publishes the actuals; a command message is applied on the next step; a failed write appears in the published
  state; the transport reports its subset and timing modes in its info document.
- The same component served by `SegmentApi` and the transport at once: one writer per component is enforced.
- Codegen emits the topic names and the JSON schemas for the component; a generated client round-trips a frame.
- Tier 1 only; no broker, no Isaac Sim. The user docs' Interoperability page carries the user-facing part.

## 8. Open questions

- The names of §1: confirm `Prim*` for the extension's bases, or keep the plain names in the extension and suffix
  the lib's interfaces.
- `x-location` in the schema (a fingerprint change) with §2, or keep `x-prim-path` where the location is a prim path
  and add `x-location` only for others.
- The OPC UA route (§4.6: A now, C later) and its install into Kit's Python; the `opcua` extra's name.
- The ROS 2 shim's configuration of `isaacsim.ros2.control` (a node, a YAML, or both), and the actuator owner
  in the component interface (§5.4).
- The paced timing mode for a real controller over Modbus or OPC UA (engine work, `segment-protocol.md` "Planned").
- Sparkplug B's metric naming for component frames.
