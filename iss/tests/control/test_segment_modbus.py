"""The register map (`control.segment.registers`) on the fake components, and the Modbus segment server served by
pymodbus in-process and driven with pymodbus's own TCP client on a free port (no external service), with its info
HTTP server."""
import struct
import time

import pytest
import requests

pymodbus = pytest.importorskip("pymodbus")  # the `modbus` extra

from pymodbus.client import ModbusTcpClient  # noqa: E402

from amt.dtp.iss.control.segment.modbus import ModbusSegmentServer  # noqa: E402
from amt.dtp.iss.control.segment.registers import (  # noqa: E402
    CONTROL_RESUME,
    CONTROL_WORD,
    DISCRETE_HALTED,
    HEADER_SEQUENCE,
    HEADER_SIZE,
    HEADER_STATE,
    RegisterEntry,
    build_register_map,
    decode,
    encode,
    float32_words,
    uint32_words,
)

from .conftest import free_port  # noqa: E402


def wait_for(predicate, timeout: float = 3.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


# ---- the map -------------------------------------------------------------------------------------------

def test_register_map_allocates_after_the_headers(cell, line):
    map_ = build_register_map({"cell": cell, "line": line})
    names = {(e.table, e.name): e for e in map_.entries}  # the same field name can be an actual and a command
    inputs = [e for e in map_.entries if e.table == "input"]
    assert inputs[0].address == HEADER_SIZE and inputs[0].name == "cell.mill.A1.drive_mode", "model order, after the header"
    position = names[("input", "cell.mill.A1.position")]
    assert position.address == HEADER_SIZE + 1 and position.encoding == "float32" and position.count == 2
    assert names[("input", "cell.mill.A1.drive_mode")].encoding == "uint16"
    assert names[("input", "cell.mill.A1.drive_mode")].choices
    assert names[("input", "cell.mill.Vise.forces.0")].encoding == "float32"  # a fixed tuple of floats
    assert ("input", "cell.probe.distance") in names
    assert names[("holding", "cell.mill.A1.position")].address >= HEADER_SIZE
    command = [e for e in map_.entries if e.component == "cell" and e.transducer == "conveyor"]
    assert [(e.table, e.encoding) for e in command] == [("holding", "float32")]
    assert ("holding", "line.belt.velocity") in names
    for table in ("input", "holding", "coil", "discrete"):
        used = [a for e in map_.entries if e.table == table for a in range(e.address, e.address + e.count)]
        assert len(used) == len(set(used)), table
        assert map_.sizes[table] == (max(used) + 1 if used else HEADER_SIZE)
    assert map_.find("holding", command[0].address + 1) is command[0]
    document = map_.document()
    assert document["header"]["holding"]["control"][0] == CONTROL_WORD
    assert {"name": "line.belt.velocity", "table": "holding", "address": names[("holding", "line.belt.velocity")].address,
            "count": 2, "encoding": "float32"} in document["entries"]


def test_register_map_markdown(cell, line):
    map_ = build_register_map({"cell": cell, "line": line})
    page = map_.markdown("Floor: Modbus register map")
    assert page.startswith("# Floor: Modbus register map")
    assert "## Header" in page and f"| holding registers | {CONTROL_WORD} | uint16 | control word" in page
    assert "## Input registers (actuals, read with function code 4)" in page
    assert "## Holding registers (commands, read 3, write 6 or 16)" in page
    velocity = next(e for e in map_.entries if e.table == "holding" and e.name == "line.belt.velocity")
    assert f"| {velocity.address} | 2 | float32 | `line.belt.velocity` |  |" in page
    assert "position, velocity" in page  # the drive_mode choices


def test_encodings_round_trip():
    f = RegisterEntry("c", "t", ("x",), "holding", 10, 2, "float32")
    assert decode(f, encode(f, 1.5)) == 1.5
    assert encode(f, 1.0) == list(struct.unpack(">HH", struct.pack(">f", 1.0)))
    i = RegisterEntry("c", "t", ("n",), "holding", 12, 2, "int32")
    assert decode(i, encode(i, -70000)) == -70000
    b = RegisterEntry("c", "t", ("on",), "coil", 3, 1, "bool")
    assert encode(b, True) == [1] and decode(b, [0]) is False
    m = RegisterEntry("c", "t", ("mode",), "holding", 14, 1, "uint16", ("position", "velocity"))
    assert encode(m, "velocity") == [1] and decode(m, [0]) == "position"
    with pytest.raises(ValueError):
        encode(m, "torque")
    with pytest.raises(ValueError):
        decode(m, [7])
    assert uint32_words(0x12345678) == [0x1234, 0x5678]
    assert float32_words(0.0) == [0, 0]


# ---- the server, end to end ----------------------------------------------------------------------------

@pytest.fixture
def server(cell):
    s = ModbusSegmentServer(cell, title="Mill Cell", host="127.0.0.1", port=free_port(), info_port=0,
                            poll_interval=0.01)
    s.start()
    yield s
    s.stop()


@pytest.fixture
def client(server):
    c = ModbusTcpClient("127.0.0.1", port=server.port)
    assert c.connect()
    yield c
    c.close()


def read_float(client, address: int, device_id: int = 1) -> float:
    result = client.read_input_registers(address, count=2, device_id=device_id)
    assert not result.isError(), result
    return struct.unpack(">f", struct.pack(">HH", *result.registers))[0]


def test_modbus_serves_actuals_and_takes_commands(cell, server, client):
    map_ = server.register_map
    info = server.info()
    assert info.protocol == "modbus" and info.addresses["device_id"] == 1 and server.commands == "latest"
    assert info.addresses["map"]["entries"], "the map is published"
    assert info.subset.queued_frames is False
    header = client.read_input_registers(HEADER_SEQUENCE, count=2, device_id=1)
    assert header.registers == [0, 0]
    probe = next(e for e in map_.entries if e.table == "input" and e.name == "Mill_Cell.probe.distance")
    assert read_float(client, probe.address) == 0.0
    # a step publishes the actuals and the header
    server.step(0.01, 0.01)
    assert wait_for(lambda: read_float(client, probe.address) == 0.25)
    assert client.read_input_registers(HEADER_SEQUENCE, count=2, device_id=1).registers == [0, 1]
    assert client.read_input_registers(HEADER_STATE, count=1, device_id=1).registers == [0]
    assert client.read_discrete_inputs(DISCRETE_HALTED, count=1, device_id=1).bits[0] is False
    conveyor = next(e for e in map_.entries if e.name == "Mill_Cell.conveyor.velocity")
    assert client.read_holding_registers(conveyor.address, count=2, device_id=1).registers == [0, 0]
    # the client writes a command: the transducer's block is decoded and held as the latest, the next step applies it
    assert not client.write_registers(conveyor.address, encode(conveyor, 0.75), device_id=1).isError()
    assert wait_for(lambda: "Mill_Cell" in server.pending_commands)
    assert server.segment.queue_length == 0
    server.step(0.01, 0.02)
    assert wait_for(lambda: cell.conveyor == 0.75)
    assert cell.writes[-1].conveyor.velocity == 0.75
    # a nested transducer (the mill's joints): writing one joint's position writes the mill's whole block
    a1 = next(e for e in map_.entries if e.table == "holding" and e.name == "Mill_Cell.mill.A1.position")
    assert not client.write_registers(a1.address, encode(a1, 30.0), device_id=1).isError()
    assert wait_for(lambda: "Mill_Cell" in server.pending_commands)
    server.step(0.01, 0.03)
    assert wait_for(lambda: cell.a1 == 30.0)
    assert wait_for(lambda: client.read_input_registers(HEADER_SEQUENCE, count=2, device_id=1).registers == [0, 3])


def test_modbus_halt_and_resume_through_the_control_word(cell, server, client):
    map_ = server.register_map
    conveyor = next(e for e in map_.entries if e.name == "Mill_Cell.conveyor.velocity")
    cell.fail_on_write = True
    client.write_registers(conveyor.address, encode(conveyor, 0.5), device_id=1)
    assert wait_for(lambda: "Mill_Cell" in server.pending_commands)
    server.step(0.01, 0.01)
    assert server.segment.halted
    assert wait_for(lambda: client.read_discrete_inputs(DISCRETE_HALTED, count=1, device_id=1).bits[0] is True)
    assert wait_for(lambda: client.read_input_registers(HEADER_STATE, count=1, device_id=1).registers == [2])
    cell.fail_on_write = False
    client.write_register(CONTROL_WORD, CONTROL_RESUME, device_id=1)
    assert wait_for(lambda: not server.segment.halted)
    assert wait_for(lambda: client.read_holding_registers(CONTROL_WORD, count=1, device_id=1).registers == [0])


def test_modbus_info_server_serves_the_map(cell, server):
    base = f"http://127.0.0.1:{server.info_server.port}"
    page = requests.get(f"{base}/").text
    assert "<title>Mill Cell: modbus segment server</title>" in page
    assert '<a href="/map.md">' in page and '<a href="/map.json">' in page and '<a href="/info">' in page, "the menu"
    assert "<h2>Register map</h2>" in page and "Mill_Cell.probe.distance" in page, "the map is on the page itself"
    assert "<th>endpoint</th>" in page and "<th>device_id</th>" in page
    info = requests.get(f"{base}/info").json()
    assert info["protocol"] == "modbus" and info["addresses"]["info_url"].endswith(f":{server.info_server.port}/")
    page = requests.get(f"{base}/map.md")
    assert page.headers["Content-Type"].startswith("text/markdown") and page.text.startswith("# Mill Cell: Modbus register map")
    assert requests.get(f"{base}/map.json").json()["entries"] == info["addresses"]["map"]["entries"]


def test_modbus_arguments(cell):
    with pytest.raises(ValueError, match="port"):
        ModbusSegmentServer(cell, port=70000)
    with pytest.raises(ValueError, match="device_id"):
        ModbusSegmentServer(cell, device_id=300)
    with pytest.raises(ValueError, match="commands"):
        ModbusSegmentServer(cell, commands="queue")
    s = ModbusSegmentServer(cell, title="Mill Cell", host="127.0.0.1", port=5020)
    assert s.info_server is not None and s.info_server.port == 5021, "the info server sits on port + 1 by default"
    assert ModbusSegmentServer(cell, port=5030, info_port=None).info_server is None
