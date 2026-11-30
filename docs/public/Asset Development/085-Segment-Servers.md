---
title: 'MQTT, Kafka and Modbus'
---

# MQTT, Kafka and Modbus

!!! info "In this chapter"

    How a segment's components are served over MQTT, Kafka or Modbus instead of the Segment API: the segment servers,
    what each publishes and accepts, how commands are taken (the latest value wins), which part of the Segment API
    each can and cannot offer, how the Modbus register map is generated and read, and how a testbed developer finds
    the map of an asset someone else wrote.

    **Builds on:** [Automation Components](040-Automation-Components.md),
    [Segments and the Control APIs](050-Segments-and-Control-APIs.md).

The [Segment API](050-Segments-and-Control-APIs.md#segment-api) is one of a family of **segment servers**: each
serves the same components and the same frames to clients, over a different protocol. The HTTP one is for
step-exact, replayable control from Python; the others are for systems that already speak their protocol and for
testbeds that need no step-exact control. One script serves one or several; they are built, started and stopped the
same way.

| You want | Use | Because |
|---|---|---|
| step-exact, replayable control from Python, acknowledged writes, generated clients | the Segment API (`SegmentApi`) | it queues one frame per physics step and answers every write |
| a dashboard, a classroom, Node-RED, a broker the plant already runs | **MQTT** (`MqttSegmentServer`) | one message per step, retained state, any client library |
| a durable record of every step, replay, the platform's event backbone | **Kafka** (`KafkaSegmentServer`) | the topic keeps history; consumers replay from any offset |
| a PLC, an HMI, a trainer that speaks registers | **Modbus TCP** (`ModbusSegmentServer`) | the segment appears as a Modbus server with a generated register map |

## Serving a segment

A server takes the component (or components), exactly as a `SegmentApi` does, and the script steps it once per
physics step:

```python
from amt.dtp.iss.control.segment.modbus import ModbusSegmentServer


class MillCellScript(BehaviorScript):
    def on_play(self):
        self._cell = MillCell(prim=self.prim_path)
        self._server = ModbusSegmentServer(self._cell, port=5020)   # a Modbus TCP server; its page on port 5021
        self._server.start()

    def on_physics(self, current_time, delta_time):
        self._server.step(physics_time_step=delta_time, timeline_time=current_time)

    def on_stop(self):
        self._server.stop()
```

Nothing in a server is asynchronous for the script: the protocol runs on the server's own thread, and `step()` never
waits on a broker. A server that cannot keep up drops its oldest unsent events and counts them (`dropped_events`); the
simulation never blocks.

To serve one segment over several servers at once, build the **engine** first and give it to each; it is the one
clock, the one command queue and the one-writer rule they share, and the script steps the engine:

```python
from amt.dtp.iss.control.segment.engine import SegmentEngine
from amt.dtp.iss.control.segment.mqtt import MqttSegmentServer
from amt.dtp.iss.control.segment.server import SegmentApi


def on_play(self):
    self._cell = MillCell(prim=self.prim_path)
    self._engine = SegmentEngine(self._cell, name="Mill Cell")
    self._servers = [SegmentApi(self._engine, port=8020), MqttSegmentServer(self._engine, host="broker.plant.local")]
    for server in self._servers:
        server.start()


def on_physics(self, current_time, delta_time):
    self._engine.step(physics_time_step=delta_time, timeline_time=current_time)
```

The constructor arguments every server shares are the Segment API's: `title` (the component's name by default),
`description`, `version`, `model_prefix`, `max_queue_length`, `buffer_size`. The messaging servers add
`commands` (how commands are taken, next section), `publish_every` (publish every n-th frame; 1 by default), and
`info_port` (an HTTP port for the server's info document and pages; see *Finding the map*). Each adds its own:

| Server | Arguments |
|---|---|
| `MqttSegmentServer` | `host`, `port` (1883), `root_topic` (the title as a topic segment: `Mill Cell` → `mill-cell`), `qos` (0), `retain_frames` (False), `keepalive` |
| `KafkaSegmentServer` | `bootstrap_servers`, `topic_prefix` (the title as a segment), `group_id` (one per segment instance) |
| `ModbusSegmentServer` | `host` (`0.0.0.0`), `port` (5020; 502 needs privileges), `device_id` (1), `info_port` (`port + 1`) |

Install the extras the script needs outside Isaac Sim: `pip install amt-dtp-iss[kafka]`, `amt-dtp-iss[modbus]`;
MQTT needs nothing extra. The extension ships all three libraries, so inside Isaac Sim nothing is installed.

## How commands are taken: the latest value wins

Over MQTT, Kafka and Modbus a command is taken the way a PLC, a dashboard or a classroom expects: **the newest
command per component received since the last step is applied on the next step**, whatever else arrived in between.
A slider that sends a hundred messages does not play them out over a hundred steps; the last one wins, and the
actuators hold it until the next command. A command names any subset of a component's actuators; the rest keep
their targets.

When a client needs the Segment API's semantics instead, one message per physics step applied in order, construct
the MQTT or Kafka server with `commands="queue"`. Modbus has no queue: registers hold values, not messages. For
step-exact control with acknowledgements and resumable streams, use the Segment API.

## What a server publishes and accepts

The payloads are the Segment API's own JSON: a **response frame** per step (actuals, command readback, status and
errors per component), the **status** event (halted, paused, cleared, stopped), the **configuration** event, and the
**info** document, which carries the components, the segment's fingerprint, the server's subset and its addresses.
Commands are the Segment API's **command frame**, or one component's commands alone.

### MQTT

Under the root topic:

| Topic | Direction | Payload |
|---|---|---|
| `mill-cell/info` | published, retained | the info document; republished after every status change |
| `mill-cell/frame` | published each step (or every `publish_every`-th) | the response frame |
| `mill-cell/status` | published, retained | the status event |
| `mill-cell/config` | published | the configuration event |
| `mill-cell/errors` | published | a command that was not taken: `{"code": "INVALID_FRAME" or "QUEUE_FULL", "message": …}` |
| `mill-cell/commands` | subscribed | a whole command frame |
| `mill-cell/commands/<component>` | subscribed | one component's commands |

```bash
mosquitto_sub -h broker.plant.local -t 'mill-cell/frame'
```

```bash
mosquitto_pub -h broker.plant.local -t 'mill-cell/commands/Mill_Cell' -m '{"conveyor": {"velocity": 0.5}}'
```

The retained `info` and `status` messages are cleared when the server stops, so a late dashboard never sees a stale
segment.

### Kafka

Topics `mill-cell.info`, `mill-cell.frame`, `mill-cell.status`, `mill-cell.config`, `mill-cell.errors` are
produced; `mill-cell.commands` is consumed. A command message with **no key** is a whole command frame; a message
**keyed with a component id** is that component's commands. The server does not create topics: the cluster's policy
or an administrator does.

```bash
kafka-console-producer --bootstrap-server kafka.plant.local:9092 --topic mill-cell.commands \
    --property parse.key=true --property key.separator=:
Mill_Cell:{"conveyor": {"velocity": 0.5}}
```

Kafka is the platform's backbone rather than a control link: producers batch and consumers poll, so a command
reaches the engine a poll interval late, and every published frame stays in the topic for as long as its retention,
which is what makes a run replayable.

### Modbus

The segment is a Modbus TCP server with a **generated register map**: the next section.

### The subset: what a server cannot do

A server declares, in its info document, which parts of the Segment API it offers:

| | Segment API | MQTT, Kafka (`commands="latest"`, the default) | MQTT, Kafka (`commands="queue"`) | Modbus |
|---|---|---|---|---|
| Commands | one queued frame per physics step, in order | the newest per component, applied on the next step | one message, one queued frame | the newest per transducer block, applied on the next step |
| A write is acknowledged in band | yes | no; rejections on `errors` | no; rejections on `errors` | no; a bad write is a Modbus exception |
| Published events carry the sequence number | yes | yes | yes | yes (the header) |
| Past events can be re-read from the server | yes (the retransmission buffer) | Kafka yes, MQTT no | Kafka yes, MQTT no | no |
| Timing modes | lockstep, as fast as possible | the same | the same | the same |

The simulation keeps the clock in every server. A real controller that expects a paced cycle (soft real time) is
planned, not built; until then a PLC over Modbus drives a simulation that runs at its own pace, which is what
classrooms and HMIs need, not what closed-loop commissioning needs.

## The Modbus register map

Modbus has no names, only numbered registers in four tables, so the server **generates a map** from the component's
models and publishes it. The rules are fixed, so the same component always gets the same map:

1. **Four tables.** Actuals (what sensors measure) go to **input registers** and, for booleans, **discrete inputs**;
   commands go to **holding registers** and, for booleans, **coils**.
2. **A header first** (addresses 0 to 9 of each table): in the input registers the sequence of the latest frame
   (`uint32` at 0), the step count (`uint32` at 2), the physics time (`float32` at 4), the state (`uint16` at 6: 0
   running, 1 paused, 2 halted) and the configuration revision (at 7); discrete input 0 is `halted`; holding register 0
   is the **control word**: write bit 0 to resume a halted segment, bit 1 to clear the queue (the server clears the
   word again).
3. **Components from address 10**, in the order the segment lists them; inside a component each transducer's
   fields are contiguous, in model order, nested models flattened with dotted names (`mill.A1.position`).
4. **Encodings:** a `float` is a `float32` in two registers, high word first; an `int` an `int32` in two; a field
   whose type is a choice of strings (`drive_mode: "position" | "velocity"`) a `uint16` holding the index of the
   choice; a `bool` one coil or discrete input; a fixed tuple of floats that many `float32`. A field of any other
   type is listed under *not mapped* and left out.
5. **Latest value wins, per transducer block.** Writing **any** register of a transducer's command block makes the
   server read the whole block on its next poll, build that transducer's command model and hold it as the newest
   command for its component; the next step applies it. Until a client writes a block, the server keeps the block
   filled with the command readback, so a client that changes one field gets the current values for the rest.

A small component with a conveyor (one command, `velocity`) and a probe (one actual, `distance`) maps to:

| Table | Address | Count | Encoding | Field |
|---|---|---|---|---|
| input registers | 10 | 2 | float32 | `Mill_Cell.probe.distance` |
| holding registers | 10 | 2 | float32 | `Mill_Cell.conveyor.velocity` |

To read the probe, read two input registers at 10 and decode them as a big-endian IEEE 754 float. To run the
conveyor at half speed, write the two registers of `0.5` (`0x3F00 0x0000`) to holding registers 10 and 11; the next
step applies it. A PLC's Modbus client block does the float conversion with its usual "word swap" setting off.

### Finding the map of an asset you did not write

The map is not something to work out by hand. The server publishes it, generated from the engine, and an asset
author is expected to leave it reachable in one of these ways:

1. **The server's own page.** A Modbus server documents itself: open `http://<host>:5021/` (the Modbus port plus
   one, `info_port`) and the page shows what the server is (title, version, state, fingerprint, what it offers of
   the Segment API), its endpoint and device id, its components with their sensors and actuators, and the whole
   register map, tables and all. A menu on the page leads to `map.md` (the map as a file for the asset's folder),
   `map.json` (the same as data for a PLC configuration tool) and `info` (the document as JSON). No Segment API is
   needed, nothing to install: the page comes from the running server, generated from the engine.
2. **A map file next to the asset.** `server.register_map.markdown()` renders the same page; an asset author that
   serves Modbus writes it into the asset's folder beside the generated client module, under a name like
   `mill-cell.modbus.md`, and commits it. A testbed developer reads that file; it is the contract the asset offers.
3. **The MQTT or Kafka `info` message**, or the Segment API's `GET /api/segment/servers`, when those servers run
   too: every server of the segment, with its addresses.

Because the map follows from the component's models, it changes exactly when the models change, which the segment's
**fingerprint** records (the info document carries it, and so does the generated client module). Keep the map file
and the client module from the same version of the asset; a PLC configured from an old map writes the wrong
registers after a model change.

```python
# in a script, once, to produce the map file for the asset's folder
server = ModbusSegmentServer(self._cell, port=5020)
(Path(__file__).parent / "mill-cell.modbus.md").write_text(server.register_map.markdown("Mill Cell"))
```

## Not offered

**OPC UA** is deliberately left out: the only maintained Python library is LGPL-licensed and pulls compiled
packages, so the extension cannot ship it, and a server that only works after a manual install into Isaac Sim's
Python would confuse more than it helps. **MTConnect** publishing waits for a Python library that validates a device
model against the standard. A **paced** timing mode for real controllers in the loop is engine work, planned.
