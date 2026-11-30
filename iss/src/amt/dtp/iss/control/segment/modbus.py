"""The Modbus TCP segment server: a segment as a Modbus server (`pymodbus`, the lib's ``modbus`` extra; pure Python,
BSD-3-Clause), for PLCs, HMIs and trainers that speak nothing else.

The register map (`registers.py`) is generated from the component models, and the server documents itself with it:
its **info HTTP server** (``port + 1`` by default) shows the map on its page, ``http://<host>:5021/``, with
``/map.md`` and ``/map.json`` as files and ``/info`` as the document; the map is also in `info().addresses["map"]`
and available as `register_map.markdown()` for an asset's folder. Every numeric actual is an
input register block, every numeric command a holding register block, booleans are discrete inputs and coils, with a
header of sequence, step count, physics time, state and a control word. **Latest value wins** (the server's only
command mode): a client writes a transducer's commands by writing any of its registers; on the next poll the server
reads the transducer's whole block, builds its command model, and the next step applies it. Writing bit 0 of the
control word resumes a halted segment, bit 1 clears the queue; the server clears the word.

pymodbus's server is asynchronous; it runs on a second thread of this server with its own event loop, and every
register access from the server thread is a coroutine scheduled on that loop (`run_coroutine_threadsafe`), so reads
and writes never race the request handling. The author's API stays synchronous.
"""
import asyncio
import json
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

from ...logging import _logger
from .engine import SegmentEvent
from .registers import (
    CONTROL_CLEAR,
    CONTROL_RESUME,
    CONTROL_WORD,
    DISCRETE_HALTED,
    HEADER_CONFIG_REVISION,
    HEADER_SEQUENCE,
    RegisterEntry,
    RegisterMap,
    Table,
    build_register_map,
    encode,
    float32_words,
    get_path,
    transducer_values,
    uint32_words,
)
from .servers import MessagingSegmentServer, Pages

Patch = Tuple[Table, int, List[Any]]  # (table, address, the registers or bits to store there)


class ModbusSegmentServer(MessagingSegmentServer):
    """A segment as a Modbus TCP server. ``ModbusSegmentServer(cell, port=5020)``, then `start`, `step`, `stop`.

    :param host, port: Where the server listens (502 needs privileges on most systems; 5020 by default).
    :param device_id: The Modbus unit (device) id clients address.
    :param info_port: The info HTTP server's port (``/info``, ``/map.md``, ``/map.json``); ``port + 1`` by default,
        None for no info server.
    :param access_timeout: How long a register access from the server thread waits for the server loop (seconds).
    """

    protocol = "modbus"
    _command_modes = ("latest",)

    # Function codes that select a table in pymodbus's device core (reads; the core writes through the same codes
    # when the server stores values) and the write codes a client uses, by table.
    _FC_TABLE: Dict[Table, int] = {"coil": 1, "discrete": 2, "holding": 3, "input": 4}
    _FC_WRITES: Dict[int, Table] = {5: "coil", 15: "coil", 6: "holding", 16: "holding", 22: "holding", 23: "holding"}

    def __init__(self, components: Any, host: str = "0.0.0.0", port: int = 5020, device_id: int = 1,
                 info_port: Optional[int] = -1, access_timeout: float = 2.0, **kwargs: Any):
        if not isinstance(port, int) or not 0 < port < 65536:
            raise ValueError("port must be a TCP port")
        if info_port == -1:
            info_port = port + 1 if port + 1 < 65536 else None
        super().__init__(components, info_port=info_port, **kwargs)
        if not isinstance(host, str):
            raise TypeError("host must be a str")
        if not isinstance(device_id, int) or not 0 <= device_id <= 255:
            raise ValueError("device_id must be 0..255")
        self._host = host
        self._port = port
        self._device_id = device_id
        self._access_timeout = float(access_timeout)
        self._map: RegisterMap = build_register_map(self.components)
        self._dirty: Set[Tuple[Table, int]] = set()
        self._dirty_lock = threading.Lock()
        self._client_written: Set[Tuple[str, str]] = set()
        self._internal = False  # set while the server itself stores values (the action hook ignores those)
        self._server: Any = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server_thread: Optional[threading.Thread] = None
        self._server_ready = threading.Event()
        self._server_failure: Optional[BaseException] = None

    @property
    def register_map(self) -> RegisterMap:
        return self._map

    @property
    def port(self) -> int:
        return self._port

    def _addresses(self) -> Dict[str, Any]:
        addresses: Dict[str, Any] = {"endpoint": f"{self._host}:{self._port}", "device_id": self._device_id,
                                     "map": self._map.document()}
        if self.info_server is not None:
            addresses["info_url"] = f"http://{self._host}:{self.info_server.port}/"
        return addresses

    def pages(self) -> Pages:
        return {
            "map.md": ("text/markdown; charset=utf-8", self._map.markdown(f"{self.title}: Modbus register map")),
            "map.json": ("application/json", json.dumps(self._map.document(), indent=2)),
        }

    def documentation(self) -> str:
        return "<h2>Register map</h2>\n" + self._map.html()

    # ---- the server (its own thread and loop) ------------------------------------------------------

    def _connect(self) -> None:
        self._server_ready.clear()
        self._server_failure = None
        self._server_thread = threading.Thread(target=lambda: asyncio.run(self._serve()),
                                               name=f"modbus server {self.title}", daemon=True)
        self._server_thread.start()
        if not self._server_ready.wait(10.0):
            raise RuntimeError("the Modbus server did not start within 10 s")
        if self._server_failure is not None:
            raise RuntimeError(f"the Modbus server could not listen on {self._host}:{self._port}: "
                               f"{type(self._server_failure).__name__}: {self._server_failure}")
        self._client_written.clear()
        self._run_on_loop(self._store([self._header_patch(None)]))

    async def _serve(self) -> None:
        from pymodbus.server import ModbusTcpServer
        from pymodbus.simulator.simdata import DataType, SimData
        from pymodbus.simulator.simdevice import SimDevice

        sizes = self._map.sizes
        device = SimDevice(
            id=self._device_id,
            simdata=(
                [SimData(0, count=max(sizes["coil"], 16), values=False, datatype=DataType.BITS)],
                [SimData(0, count=max(sizes["discrete"], 16), values=False, datatype=DataType.BITS)],
                [SimData(0, count=sizes["holding"], values=0, datatype=DataType.REGISTERS)],
                [SimData(0, count=sizes["input"], values=0, datatype=DataType.REGISTERS)],
            ),
            action=self._action,
        )
        try:
            server = ModbusTcpServer(device, address=(self._host, self._port))
            await server.serve_forever(background=True)
        except BaseException as ex:
            self._server_failure = ex
            self._server_ready.set()
            return
        self._server = server
        self._loop = asyncio.get_running_loop()
        self._server_ready.set()
        try:
            await server.serving
        except asyncio.CancelledError:
            pass

    async def _action(self, function_code: int, start_address: int, address: int, count: int,
                      current_registers: List[int], set_values: Any) -> Any:
        """pymodbus calls this on every access; a client's write marks its registers dirty for the next poll."""
        if set_values is None or self._internal:
            return None
        table = self._FC_WRITES.get(function_code)
        if table is None:
            return None
        addresses = range(address, address + max(len(set_values), 1))
        # The client now owns these transducers' command registers: no more refreshing them from the readback.
        # Decided here, on the server loop, where the refresh patches are stored too, so the two cannot race.
        for a in addresses:
            entry = self._map.find(table, a)
            if entry is not None:
                self._client_written.add((entry.component, entry.transducer))
        with self._dirty_lock:
            self._dirty.update((table, a) for a in addresses)
        return None

    def _run_on_loop(self, coroutine: Any) -> Any:
        if self._loop is None:
            raise RuntimeError("the Modbus server is not running")
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(self._access_timeout)

    async def _store(self, patches: List[Patch]) -> None:
        core = self._server.context
        self._internal = True
        try:
            for table, address, values in patches:
                if table in ("holding", "coil"):
                    entry = self._map.find(table, address)  # a readback refresh: skipped once the client wrote the block
                    if entry is not None and (entry.component, entry.transducer) in self._client_written:
                        continue
                result = await core.async_setValues(self._device_id, self._FC_TABLE[table], address, values)
                if result is not None:
                    _logger.warning(f"{self!r}: storing {len(values)} value(s) at {table}[{address}] failed: {result}")
        finally:
            self._internal = False

    async def _load(self, table: Table, address: int, count: int) -> List[Any]:
        core = self._server.context
        self._internal = True
        try:
            result = await core.async_getValues(self._device_id, self._FC_TABLE[table], address, count)
        finally:
            self._internal = False
        if not isinstance(result, list):
            raise RuntimeError(f"reading {table}[{address}:{address + count}] failed: {result}")
        return result

    def read(self, table: Table, address: int, count: int = 1) -> List[Any]:
        """The current registers (or bits) of a table, as a client would read them (any thread)."""
        return self._run_on_loop(self._load(table, address, count))

    # ---- the engine's events -----------------------------------------------------------------------

    def _header_patch(self, event: Optional[SegmentEvent]) -> Patch:
        engine = self.segment
        status = engine.status()
        state = {"running": 0, "paused": 1, "halted": 2}[status.state]
        model = event.model if event is not None and event.event == "frame" else None
        sequence = event.sequence if event is not None else 0
        physics_time = float(model.physics_timestamp) if model is not None else 0.0
        words = ([0] * HEADER_SEQUENCE) + uint32_words(sequence)
        words += uint32_words(engine.steps)
        words += float32_words(physics_time)
        words += [state, engine.config_revision & 0xFFFF]
        assert len(words) == HEADER_CONFIG_REVISION + 1
        return ("input", 0, words)

    def _frame_patches(self, model: Any) -> List[Patch]:
        patches: List[Patch] = []
        components = model.components
        for entry in self._map.entries:
            state = getattr(components, entry.component, None)
            if state is None:
                continue
            source = state.actuals if entry.table in ("input", "discrete") else state.commands  # `_store` skips
            # the readback of a block the client wrote
            value = get_path(source, (entry.transducer,) + entry.path)
            if value is None:
                continue
            try:
                words = encode(entry, value)
            except (ValueError, TypeError) as ex:
                _logger.warning(f"{self!r}: {entry.name} = {value!r} cannot be encoded: {ex}")
                continue
            patches.append((entry.table, entry.address, [bool(w) for w in words] if entry.encoding == "bool" else words))
        return patches

    def _publish(self, event: SegmentEvent) -> None:
        patches: List[Patch] = [self._header_patch(event)]
        if event.event == "frame":
            patches += self._frame_patches(event.model)
            patches.append(("discrete", DISCRETE_HALTED, [bool(event.model.halted)]))
        elif event.event == "status":
            patches.append(("discrete", DISCRETE_HALTED, [event.model.state == "halted"]))
        self._run_on_loop(self._store(patches))

    # ---- the client's writes -----------------------------------------------------------------------

    def _poll(self) -> None:
        with self._dirty_lock:
            dirty, self._dirty = self._dirty, set()
        if not dirty:
            return
        if ("holding", CONTROL_WORD) in dirty:
            self._control_word()
        transducers: Dict[Tuple[str, str], List[RegisterEntry]] = {}
        for table, address in sorted(dirty):
            entry = self._map.find(table, address)
            if entry is None or entry.table not in ("holding", "coil"):
                continue
            key = (entry.component, entry.transducer)
            if key not in transducers:
                transducers[key] = [e for e in self._map.by_transducer(entry.component, entry.transducer)
                                    if e.table in ("holding", "coil")]
        for (component, transducer), entries in transducers.items():
            try:
                values = transducer_values(entries, lambda table, address, count: self.read(table, address, count))
            except Exception as ex:
                _logger.warning(f"{self!r}: decoding {component}.{transducer} failed: {ex}")
                continue
            self.receive({transducer: values}, component=component)  # latest mode: applied on the next step

    def _control_word(self) -> None:
        word = self.read("holding", CONTROL_WORD, 1)[0]
        if word & CONTROL_RESUME:
            self.segment.resume()
        if word & CONTROL_CLEAR:
            self.segment.clear()
        if word:
            self._run_on_loop(self._store([("holding", CONTROL_WORD, [0])]))

    # ---- shutdown ----------------------------------------------------------------------------------

    def _disconnect(self) -> None:
        server, loop, thread = self._server, self._loop, self._server_thread
        self._server = self._loop = self._server_thread = None
        if server is not None and loop is not None:
            try:
                asyncio.run_coroutine_threadsafe(server.shutdown(), loop).result(self._access_timeout)
            except Exception as ex:
                _logger.warning(f"{self!r}: shutting the server down failed: {ex}")
        if thread is not None:
            thread.join(5.0)
