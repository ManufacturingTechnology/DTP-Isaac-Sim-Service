"""The segment servers: one family that serves a segment to clients over a protocol. `SegmentApi` (`server.py`) is
the HTTP one, the Segment API proper; `MqttSegmentServer`, `KafkaSegmentServer` and `ModbusSegmentServer` carry the
same frames over a messaging protocol (`mqtt.py`, `kafka.py`, `modbus.py`). Every one is constructed from the
components (or a `SegmentEngine` built first, to share it), started, stepped once per physics step and stopped.

- `SegmentServer`: what they all share: the engine, the title, the models, `step()`, the queue methods, and the
  info document (`SegmentServerInfo`: identity, the components, the declared `SegmentServerSubset`, the protocol's
  addresses).
- `MessagingSegmentServer`: the base of the protocol servers: a thread that runs the protocol, an outbox the engine's
  events are handed through, the command intake in one of two modes (**latest**, the default: the newest command per
  component since the last step is applied on the next step, the way a PLC, a dashboard or a classroom expects;
  **queue**: every message is one frame, applied one per step in order, as the Segment API does), `publish_every`
  (every n-th frame), and an optional **info HTTP server** (`InfoServer`: `/info` as JSON and the server's pages, for
  the Modbus map, on a port of its own; plain `http.server`, no FastAPI).

No coroutine reaches the author: a protocol library's loop lives inside the server's thread. Design:
`docs/agents/Specs/transducers-and-transports.md`.
"""
import html
import http.server
import json
import queue
import threading
from abc import ABC, abstractmethod
from typing import Any, Callable, ClassVar, Dict, List, Literal, Optional, Tuple, Type, Union

from pydantic import BaseModel, Field, ValidationError

from ...logging import _logger
from ..component import ActuatorOwnedError, AutomationComponentBase
from .engine import DEFAULT_BUFFER_SIZE, ComponentsArg, QueueFullError, SegmentEngine, SegmentEvent
from .models import ComponentDescription, SegmentStatus

TimingMode = Literal["lockstep", "as_fast_as_possible", "paced"]
CommandMode = Literal["latest", "queue"]


class SegmentServerSubset(BaseModel):
    """What a server offers of the Segment API (`segment-protocol.md`): the parts it cannot carry are false."""
    queued_frames: bool = Field(title="Queued Frames", description="Whether commands queue one per step, as the Segment "
                                "API's frames do (false: the latest value wins).")
    acknowledged: bool = Field(title="Acknowledged", description="Whether a command write gets an in-band acknowledgement "
                               "(accepted, queue length) before the step applies it.")
    sequenced: bool = Field(title="Sequenced", description="Whether published events carry the engine's sequence "
                            "numbers, so a consumer can detect gaps.")
    replay: bool = Field(title="Replay", description="Whether a consumer can read past events (the retransmission "
                         "buffer's role) from the server itself.")
    timing_modes: List[TimingMode] = Field(title="Timing Modes", description="The timing modes the server supports "
                                           "(the simulation owns the clock in all of them).")


class SegmentServerInfo(BaseModel):
    """Identity and status of a segment server, published when it connects and on request."""
    protocol: str = Field(title="Protocol")
    title: str = Field(title="Title")
    description: str = Field(title="Description")
    version: str = Field(title="Version", description="The version set by the author.")
    instance_id: str = Field(title="Instance ID", description="The engine's instance id; changes when the segment is rebuilt.")
    fingerprint: str = Field(title="Fingerprint", description="The segment's fingerprint (the structure of the frames).")
    components: List[ComponentDescription] = Field(title="Components")
    subset: SegmentServerSubset = Field(title="Subset", description="What this server offers of the Segment API.")
    addresses: Dict[str, Any] = Field(title="Addresses", description="Where the frames are, in the protocol's terms: "
                                      "a URL, topics, register blocks.")
    extras: Dict[str, Any] = Field(default_factory=dict, title="Extras", description="What else serves this segment, by "
                                   "name: e.g. `ros2`, the ROS 2 bridge's topics, controller managers and joint names.")
    status: SegmentStatus = Field(title="Status")


class CommandRejected(BaseModel):
    """What a server reports back when a command cannot be taken: a validation error, a full queue."""
    code: str = Field(title="Code")
    message: str = Field(title="Message")
    component: Optional[str] = Field(None, title="Component")


class SegmentServer(ABC):
    """What every segment server shares. Subclasses: `SegmentApi` (HTTP) and `MessagingSegmentServer`.

    :param components: One AutomationComponent, a ``{id: component}`` mapping or a sequence, or a `SegmentEngine`
        built elsewhere (to serve one segment over several servers at once, build the engine first and pass it to
        each: one clock, one queue, one writer per component).
    :param title: The server's title; defaults to the engine's name.
    :param description: Defaults to the component's description if there is one component.
    :param version: The version set by the author.
    :param model_prefix, max_queue_length, buffer_size: See `SegmentEngine` (used when the engine is built here).
    """

    protocol: ClassVar[str] = ""

    def __init__(
        self,
        components: Union[ComponentsArg, SegmentEngine],
        title: Optional[str] = None,
        description: Optional[str] = None,
        version: str = "0.1.0",
        model_prefix: Optional[str] = None,
        max_queue_length: int = 10_000,
        buffer_size: int = DEFAULT_BUFFER_SIZE,
    ):
        if isinstance(components, SegmentEngine):
            engine = components
            if model_prefix is not None and model_prefix != engine.model_prefix:
                raise ValueError(f"model_prefix {model_prefix!r} differs from the engine's ({engine.model_prefix!r})")
        else:
            engine = SegmentEngine(components, name=title, model_prefix=model_prefix,
                                   max_queue_length=max_queue_length, buffer_size=buffer_size)
        if title is None:
            title = engine.name
        if not isinstance(title, str) or not title.strip():
            raise TypeError("title must be a non-empty str")
        single = next(iter(engine.components.values())) if len(engine.components) == 1 else None
        if description is None:
            description = single.description if single is not None else ""
        if not isinstance(description, str):
            raise TypeError("description must be a str")
        if not isinstance(version, str) or not version.strip():
            raise TypeError("version must be a non-empty str")
        self._segment = engine
        self._title = title
        self._description = description
        self._version = version
        engine.attach_server(self)

    # ---- identity -----------------------------------------------------------------------------------

    @property
    def title(self) -> str:
        return self._title

    @property
    def description(self) -> str:
        return self._description

    @property
    def version(self) -> str:
        return self._version

    # ---- the segment --------------------------------------------------------------------------------

    @property
    def segment(self) -> SegmentEngine:
        """The segment engine this server serves."""
        return self._segment

    @property
    def components(self) -> Dict[str, AutomationComponentBase]:
        """The served components, by id."""
        return self._segment.components

    @property
    def model_prefix(self) -> str:
        return self._segment.model_prefix

    @property
    def component_commands_model(self) -> Type[BaseModel]:
        """The row of commands in a command frame, e.g. ``MachiningCellComponentCommands``."""
        return self._segment.models.component_commands

    @property
    def component_states_model(self) -> Type[BaseModel]:
        """The row of component states in a response frame, e.g. ``MachiningCellComponentStates``."""
        return self._segment.models.component_states

    @property
    def component_configs_model(self) -> Type[BaseModel]:
        """The configuration by component id, e.g. ``MachiningCellComponentConfigs``."""
        return self._segment.models.component_configs

    @property
    def configuration_model(self) -> Type[BaseModel]:
        return self._segment.models.configuration

    @property
    def command_frame_model(self) -> Type[BaseModel]:
        return self._segment.models.command_frame

    @property
    def response_frame_model(self) -> Type[BaseModel]:
        return self._segment.models.response_frame

    @property
    def command_response_model(self) -> Type[BaseModel]:
        return self._segment.models.command_response

    @property
    def fingerprint(self) -> str:
        return self._segment.fingerprint

    @property
    def latest(self) -> Optional[BaseModel]:
        """The response frame of the latest step, or None if no step has run yet."""
        return self._segment.latest

    def step(self, physics_time_step: float, timeline_time: Optional[float] = None,
             physics_time: Optional[float] = None) -> BaseModel:
        """Advance one physics step; see :meth:`SegmentEngine.step`. Call it once per physics step, from one
        behavior script's ``on_physics`` (once per engine, whichever server you call it on)."""
        return self._segment.step(physics_time_step, timeline_time=timeline_time, physics_time=physics_time)

    def enqueue(self, frames: List[Any]) -> BaseModel:
        """Append command frames to the queue (all or nothing)."""
        return self._segment.enqueue(frames)

    def pending(self) -> List[BaseModel]:
        """The command frames waiting in the queue, in execution order."""
        return self._segment.pending()

    def clear(self) -> List[BaseModel]:
        """Remove every command frame from the queue and return them; releases a halt."""
        return self._segment.clear()

    def resume(self) -> SegmentStatus:
        """Release a halt (after a failed frame), or a pause (a preview feature)."""
        return self._segment.resume()

    # ---- the info document ----------------------------------------------------------------------------

    @property
    @abstractmethod
    def subset(self) -> SegmentServerSubset:
        """What this server offers of the Segment API."""

    @abstractmethod
    def _addresses(self) -> Dict[str, Any]:
        """Where the frames are, in the protocol's terms (for the info document)."""

    def info(self) -> SegmentServerInfo:
        engine = self._segment
        return SegmentServerInfo(
            protocol=self.protocol, title=self._title, description=self._description, version=self._version,
            instance_id=engine.instance_id, fingerprint=engine.fingerprint,
            components=[
                ComponentDescription(id=id, name=c.name, description=c.description, version=c.version,
                                     sensors=c.sensor_ids, actuators=c.actuator_ids,
                                     configurable=c.config_model is not None, owners=c.actuator_owners)
                for id, c in engine.components.items()
            ],
            subset=self.subset, addresses=self._addresses(), extras=dict(engine.extras), status=engine.status(),
        )

    @abstractmethod
    def start(self, timeout: float = 10.0) -> None:
        """Start serving; raises when the server cannot start."""

    @abstractmethod
    def stop(self, timeout: float = 5.0) -> None:
        """Stop serving (a no-op when not running)."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._title!r})"


# ---- the info HTTP server -------------------------------------------------------------------------------

Pages = Dict[str, Tuple[str, str]]  # path (without the leading slash) -> (content type, text)


class InfoServer:
    """A small HTTP server (the standard library's, on its own thread) that makes a messaging server self-documenting
    without a Segment API: ``/`` is one HTML page (the server's identity and status, a navigation menu, the
    addresses, and the server's own documentation, for Modbus the register map rendered inline), ``/info`` the
    `SegmentServerInfo` document as JSON, and ``/<name>`` the server's pages as files (``map.md``, ``map.json``)."""

    def __init__(self, host: str, port: int, info: Callable[[], SegmentServerInfo], pages: Callable[[], Pages],
                 body: Callable[[], str]):
        self._host = host
        self._port = port
        self._info = info
        self._pages = pages
        self._body = body
        self._server: Optional[http.server.ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        return self._port

    def start(self) -> None:
        info_server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 (http.server's name)
                path = self.path.split("?", 1)[0].strip("/")
                try:
                    if path == "":
                        self._send(200, "text/html; charset=utf-8", info_server.index_html())
                    elif path == "info":
                        self._send(200, "application/json", info_server._info().model_dump_json())
                    else:
                        page = info_server._pages().get(path)
                        if page is None:
                            self._send(404, "text/plain; charset=utf-8", f"no page {path!r}; try /info\n")
                        else:
                            self._send(200, page[0], page[1])
                except Exception as ex:
                    self._send(500, "text/plain; charset=utf-8", f"{type(ex).__name__}: {ex}\n")

            def _send(self, status: int, content_type: str, body: str) -> None:
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (http.server's name)
                _logger.trace(f"info server: {format % args}")

        self._server = http.server.ThreadingHTTPServer((self._host, self._port), Handler)
        self._server.daemon_threads = True
        self._port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name=f"info server :{self._port}", daemon=True)
        self._thread.start()

    def index_html(self) -> str:
        """The page at ``/``: identity and status, the menu, the addresses, the components, the documentation."""
        info = self._info()
        pages = self._pages()
        menu = "".join(f'<li><a href="/{html.escape(name)}">{html.escape(name)}</a></li>' for name in sorted(pages))
        addresses = "".join(
            f"<tr><th>{html.escape(str(key))}</th><td><code>"
            f"{html.escape(value if isinstance(value, str) else json.dumps(value))}</code></td></tr>"
            for key, value in info.addresses.items() if key != "map")
        components = "".join(
            f"<tr><td><code>{html.escape(c.id)}</code></td><td>{html.escape(c.name)} v{html.escape(c.version)}</td>"
            f"<td>{html.escape(', '.join(c.sensors))}</td><td>{html.escape(', '.join(c.actuators))}</td></tr>"
            for c in info.components)
        subset = ", ".join(f"{key}: {value}" for key, value in info.subset.model_dump().items())
        title = f"{html.escape(info.title)}: {html.escape(info.protocol)} segment server"
        return (
            "<!doctype html>\n"
            f'<html lang="en"><head><meta charset="utf-8"><title>{title}</title>\n'
            "<style>\n"
            "body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 64rem; padding: 0 1rem; line-height: 1.45; }\n"
            "nav ul { list-style: none; padding: 0; display: flex; gap: 1rem; flex-wrap: wrap; }\n"
            "table { border-collapse: collapse; margin: 0.5rem 0 1rem; } th, td { border: 1px solid #ccc; padding: 0.2rem 0.6rem; text-align: left; }\n"
            "th { background: #f3f3f3; } code { background: #f6f6f6; padding: 0 0.2rem; }\n"
            "</style></head><body>\n"
            f"<h1>{html.escape(info.title)} <small>({html.escape(info.protocol)} segment server v{html.escape(info.version)})</small></h1>\n"
            f"<p>{html.escape(info.description)}</p>\n"
            f'<nav><ul><li><a href="/">this page</a></li><li><a href="/info">info (JSON)</a></li>{menu}</ul></nav>\n'
            "<h2>Status</h2>\n"
            f"<table><tr><th>state</th><td>{html.escape(info.status.state)}</td></tr>"
            f"<tr><th>queue</th><td>{info.status.queue_length}</td></tr>"
            f"<tr><th>instance</th><td><code>{html.escape(info.instance_id)}</code></td></tr>"
            f"<tr><th>fingerprint</th><td><code>{html.escape(info.fingerprint)}</code></td></tr>"
            f"<tr><th>offers</th><td>{html.escape(subset)}</td></tr></table>\n"
            f"<h2>Addresses</h2>\n<table>{addresses}</table>\n"
            "<h2>Components</h2>\n"
            f"<table><thead><tr><th>id</th><th>component</th><th>sensors</th><th>actuators</th></tr></thead><tbody>{components}</tbody></table>\n"
            f"{self._body()}\n"
            "</body></html>\n"
        )

    def stop(self) -> None:
        server, thread, self._server, self._thread = self._server, self._thread, None, None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(5.0)


# ---- the protocol servers ------------------------------------------------------------------------------

class MessagingSegmentServer(SegmentServer):
    """The base of the protocol servers (MQTT, Kafka, Modbus). Construct it like a `SegmentApi`, `start()` it, call
    `step()` once per physics step, `stop()` it.

    The contract with a subclass (`_connect`, `_publish`, `_poll`, `_disconnect`, `_addresses`): all run on the
    server's thread, one after the other, never concurrently; `_poll` is called whenever the outbox has been empty for
    `poll_interval`, so a pull-based protocol (Kafka's consumer, a Modbus register scan) reads its commands there. A
    push-based protocol (paho's callbacks) hands commands to `receive` from its own thread.

    The engine calls `_on_event` on the simulation thread with its lock held, so it only queues; encoding and sending
    happen on the server's thread. A full outbox drops the oldest event and counts the drop (`dropped_events`): a
    server that cannot keep up loses frames, never blocks the simulation.

    :param commands: ``"latest"`` (the default): the newest command per component received since the last step is
        applied on the next step, whatever else arrived in between (a PLC's, a dashboard's, a classroom's semantics);
        ``"queue"``: every command message is one frame, applied one per step in order, as the Segment API does.
    :param publish_every: Publish every n-th response frame (1: every step); status and configuration events always.
    :param poll_interval: How long the server thread waits for an event before polling the protocol (seconds).
    :param outbox_size: The most events waiting to be sent; the oldest is dropped when it is full.
    :param info_port: Serve the info document (and the server's pages) over HTTP on this port (`InfoServer`); None
        for no info server. ``0`` picks a free port (`info_server.port` says which).
    :param info_host: The info server's bind address.
    """

    _timing_modes: ClassVar[List[TimingMode]] = ["lockstep", "as_fast_as_possible"]
    _acknowledged: ClassVar[bool] = False
    _replay: ClassVar[bool] = False
    _command_modes: ClassVar[Tuple[CommandMode, ...]] = ("latest", "queue")

    def __init__(
        self,
        components: Union[ComponentsArg, SegmentEngine],
        commands: CommandMode = "latest",
        publish_every: int = 1,
        poll_interval: float = 0.02,
        outbox_size: int = 1024,
        info_port: Optional[int] = None,
        info_host: str = "0.0.0.0",
        **kwargs: Any,
    ):
        super().__init__(components, **kwargs)
        if commands not in self._command_modes:
            raise ValueError(f"commands must be one of {self._command_modes}")
        if not isinstance(publish_every, int) or publish_every < 1:
            raise ValueError("publish_every must be a positive int")
        if not isinstance(poll_interval, (int, float)) or poll_interval <= 0:
            raise ValueError("poll_interval must be a positive number of seconds")
        if not isinstance(outbox_size, int) or outbox_size < 1:
            raise ValueError("outbox_size must be a positive int")
        if info_port is not None and (not isinstance(info_port, int) or not 0 <= info_port < 65536):
            raise ValueError("info_port must be a TCP port, 0 for a free one, or None")
        self._commands: CommandMode = commands
        self._publish_every = publish_every
        self._poll_interval = float(poll_interval)
        self._outbox: "queue.Queue[SegmentEvent]" = queue.Queue(maxsize=outbox_size)
        self._frames_seen = 0
        self._dropped = 0
        self._latest: Dict[str, Any] = {}      # component id -> its newest commands (latest mode)
        self._latest_frame_id: Optional[int] = None
        self._latest_lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stopping = threading.Event()
        self._ready = threading.Event()
        self._failure: Optional[BaseException] = None
        self.info_server: Optional[InfoServer] = (
            InfoServer(info_host, info_port, self.info, self.pages, self.documentation) if info_port is not None else None)
        self._segment.add_listener(self._on_event)
        self._segment.add_command_source(self._take_latest)

    # ---- properties ---------------------------------------------------------------------------------

    @property
    def commands(self) -> CommandMode:
        return self._commands

    @property
    def subset(self) -> SegmentServerSubset:
        return SegmentServerSubset(queued_frames=self._commands == "queue", acknowledged=self._acknowledged,
                                   sequenced=True, replay=self._replay, timing_modes=list(self._timing_modes))

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def dropped_events(self) -> int:
        """Events dropped because the outbox was full (the server could not keep up with the steps)."""
        return self._dropped

    @property
    def pending_commands(self) -> Dict[str, Any]:
        """Latest mode: the newest commands per component received since the last step (applied on the next one)."""
        with self._latest_lock:
            return dict(self._latest)

    def pages(self) -> Pages:
        """The files the info server serves besides ``/info`` (path -> (content type, text)); none by default."""
        return {}

    def documentation(self) -> str:
        """The server's own documentation as an HTML fragment, shown on the info server's page; none by default."""
        return ""

    # ---- lifecycle ----------------------------------------------------------------------------------

    def start(self, timeout: float = 10.0) -> None:
        """Connect and start serving on the server's thread; raises what `_connect` raised, within ``timeout``."""
        if self.running:
            raise RuntimeError(f"{self!r} is already running")
        self._stopping.clear()
        self._ready.clear()
        self._failure = None
        self._thread = threading.Thread(target=self._run, name=f"{self.protocol} server {self._title}", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            self._stopping.set()
            raise RuntimeError(f"{self!r} did not connect within {timeout} s")
        if self._failure is not None:
            failure, self._failure = self._failure, None
            self._thread = None
            raise RuntimeError(f"{self!r} failed to connect: {type(failure).__name__}: {failure}") from failure
        if self.info_server is not None:
            try:
                self.info_server.start()
            except OSError as ex:
                self.stop()
                raise RuntimeError(f"{self!r}: the info server could not listen on port {self.info_server.port}: {ex}") from ex

    def stop(self, timeout: float = 5.0) -> None:
        """Disconnect and stop the thread (a no-op when not running)."""
        if self.info_server is not None:
            self.info_server.stop()
        thread = self._thread
        if thread is None:
            return
        self._stopping.set()
        thread.join(timeout)
        if thread.is_alive():
            _logger.warning(f"{self!r}: the server thread did not stop within {timeout} s")
        self._thread = None

    # ---- the engine's side (simulation thread) ------------------------------------------------------

    def _on_event(self, event: SegmentEvent) -> None:
        # Called with the engine's lock held: queue only. A full outbox drops the oldest event.
        if event.event == "frame":
            self._frames_seen += 1
            if self._frames_seen % self._publish_every != 0:
                return
        try:
            self._outbox.put_nowait(event)
        except queue.Full:
            try:
                self._outbox.get_nowait()
            except queue.Empty:
                pass
            self._dropped += 1
            if self._dropped in (1, 100, 1000) or self._dropped % 10_000 == 0:
                _logger.warning(f"{self!r}: outbox full, {self._dropped} event(s) dropped so far")
            try:
                self._outbox.put_nowait(event)
            except queue.Full:
                pass

    def _take_latest(self) -> Optional[Dict[str, Any]]:
        """The engine's command source (called at the start of every step, with its lock): the newest commands
        received since the last step, as one frame, or None."""
        with self._latest_lock:
            if not self._latest:
                return None
            frame = {"frame_id": self._latest_frame_id, "components": self._latest}
            self._latest = {}
            self._latest_frame_id = None
            return frame

    # ---- the protocol's side (server thread, or the protocol library's) ----------------------------

    def receive(self, payload: Union[bytes, str, Dict[str, Any], BaseModel], component: Optional[str] = None,
                ) -> bool:
        """Take a command from the protocol: a whole command frame (JSON text or bytes, a dict, or the frame model),
        or, with ``component``, that component's commands alone. In latest mode it replaces the component's pending
        commands; in queue mode it is queued as one frame. Returns whether it was taken; a rejected command is
        reported through `_report` (and logged)."""
        try:
            if isinstance(payload, (bytes, bytearray)):
                payload = payload.decode("utf-8")
            if isinstance(payload, str):
                payload = json.loads(payload)
            if isinstance(payload, BaseModel):
                payload = payload.model_dump(mode="json", exclude_unset=True)
            if component is not None:
                if component not in self._segment.components:
                    raise KeyError(f"unknown component {component!r}")
                payload = {"components": {component: payload}}
            frame = self._segment.coerce_frame(payload)  # validation, whatever the mode
            self._segment.check_owners(frame)
            if self._commands == "queue":
                self._segment.enqueue([frame])
                return True
            row = frame.components
            with self._latest_lock:
                for id in (row.model_fields_set if row is not None else ()):
                    value = getattr(row, id)
                    if value is not None:
                        self._latest[id] = value
                if frame.frame_id is not None:
                    self._latest_frame_id = frame.frame_id
            return True
        except ValidationError as ex:
            self._report(CommandRejected(code="INVALID_FRAME", message=str(ex), component=component))
        except ActuatorOwnedError as ex:
            self._report(CommandRejected(code="ACTUATOR_OWNED", message=str(ex), component=ex.component))
        except QueueFullError as ex:
            self._report(CommandRejected(code="QUEUE_FULL", message=str(ex), component=component))
        except (ValueError, KeyError, TypeError) as ex:
            self._report(CommandRejected(code="INVALID_FRAME", message=f"{type(ex).__name__}: {ex}", component=component))
        return False

    def _report(self, error: CommandRejected) -> None:
        """A rejected command: logged; a server that can send errors back overrides this and calls it."""
        _logger.warning(f"{self!r}: command rejected ({error.code}): {error.message}")

    def _run(self) -> None:
        try:
            self._connect()
        except BaseException as ex:
            self._failure = ex
            self._ready.set()
            return
        self._ready.set()
        try:
            while not self._stopping.is_set():
                try:
                    event = self._outbox.get(timeout=self._poll_interval)
                except queue.Empty:
                    event = None
                if event is not None:
                    try:
                        self._publish(event)
                    except Exception as ex:
                        _logger.error(f"{self!r}: publishing {event!r} failed", exception=ex)
                    continue
                try:
                    self._poll()
                except Exception as ex:
                    _logger.error(f"{self!r}: polling failed", exception=ex)
        finally:
            try:
                self._disconnect()
            except Exception as ex:
                _logger.error(f"{self!r}: disconnecting failed", exception=ex)

    @abstractmethod
    def _connect(self) -> None:
        """Open the protocol's connection or server (server thread); raise to fail `start()`."""

    @abstractmethod
    def _disconnect(self) -> None:
        """Close it (server thread)."""

    @abstractmethod
    def _publish(self, event: SegmentEvent) -> None:
        """Send one engine event: ``frame`` (a response frame), ``status`` or ``config`` (server thread)."""

    def _poll(self) -> None:
        """Read commands from a pull-based protocol (server thread); the default does nothing."""
