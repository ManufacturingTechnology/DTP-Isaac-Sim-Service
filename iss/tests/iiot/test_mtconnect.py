"""The MTConnect adapter (`amt.dtp.iss.iiot.mtconnect`) against a stdlib HTTP server that plays an agent: the probe
and current documents, a multipart `/sample` stream, and the error paths; plus the target resolution and the XML
parsing on their own, with no server."""
import math
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

import pytest
from pydantic import BaseModel, create_model

from amt.dtp.iss.control.transducer.models import (
    PrismaticJointPositionModel,
    RevoluteJointPositionModel,
    RevoluteJointVelocityModel,
)
from amt.dtp.iss.iiot.mtconnect import MtConnectClient, MtConnectClientConfiguration


# ---- a component's commands model, shaped like a real one ---------------------------------------------

MillCommands = create_model(
    "Mill_Commands",
    X_Axis=(Optional[PrismaticJointPositionModel], None),
    A1=(Optional[RevoluteJointPositionModel], None),
    Spindle=(Optional[RevoluteJointVelocityModel], None),
)
LatheCommands = create_model(
    "Lathe_Commands",
    Z_Axis=(Optional[PrismaticJointPositionModel], None),
    A1=(Optional[RevoluteJointPositionModel], None),
)
CellCommands = create_model(
    "CellCommands",
    mill=(Optional[MillCommands], None),
    lathe=(Optional[LatheCommands], None),
    slide=(Optional[PrismaticJointPositionModel], None),
    table=(Optional[RevoluteJointVelocityModel], None),
)


def config(mapping: dict, url: str = "http://127.0.0.1:1", device: str = "Mill") -> MtConnectClientConfiguration:
    return MtConnectClientConfiguration(url=url, interval=10, device=device, map=mapping, commands_model=CellCommands)


# ---- target resolution (no server) ----------------------------------------------------------------------


def test_targets_resolve_bare_joint_dotted_joint_and_single_joint_actuator():
    client = MtConnectClient(config({"Xact": "X_Axis", "Aact": "lathe.A1", "Sact": "slide"}))
    assert client._targets == {
        "Xact": ("mill", "X_Axis", PrismaticJointPositionModel),
        "Aact": ("lathe", "A1", RevoluteJointPositionModel),
        "Sact": ("slide", None, PrismaticJointPositionModel),
    }


@pytest.mark.parametrize("mapping, fragment", [
    ({"A": "A1"}, "a joint of several actuators"),
    ({"S": "Spindle"}, "velocity-driven"),
    ({"T": "table"}, "velocity-driven"),
    ({"Z": "Nope"}, "is not an actuator or articulation joint"),
    ({"Z": "mill.Nope"}, "is not a joint of the component"),
    ({"Z": "nope.X_Axis"}, "is not a joint of the component"),
])
def test_bad_targets_are_rejected_when_the_client_is_constructed(mapping, fragment):
    with pytest.raises(ValueError, match=fragment):
        MtConnectClient(config(mapping))


def test_config_type_is_checked():
    with pytest.raises(TypeError):
        MtConnectClient({"url": "http://127.0.0.1:1"})


def test_command_model_is_built_without_validation_as_a_complete_pose():
    client = MtConnectClient(config({"Xact": "X_Axis", "Aact": "mill.A1", "Sact": "slide"}))
    model = client._construct_command_model({"Xact": 0.3, "Aact": 10.0, "Sact": 0.05})
    assert isinstance(model, CellCommands)
    assert model.mill.X_Axis.position == 0.3 and model.mill.A1.position == 10.0 and model.slide.position == 0.05
    assert model.lathe is None and model.table is None


# ---- XML parsing (no server) ---------------------------------------------------------------------------

PROBE = """<?xml version="1.0" encoding="UTF-8"?>
<MTConnectDevices xmlns="urn:mtconnect.org:MTConnectDevices:2.0">
  <Header creationTime="2026-11-10T00:00:00Z" instanceId="1" bufferSize="131072" sender="agent" version="2.0.0"/>
  <Devices><Device id="d1" name="Mill" uuid="mill-1">
    <DataItems>
      <DataItem id="Xact" name="Xposition" category="SAMPLE" type="POSITION" subType="ACTUAL" units="MILLIMETER"/>
      <DataItem id="Aact" category="SAMPLE" type="ANGLE" subType="ACTUAL" units="DEGREE"/>
      <DataItem id="Sact" category="SAMPLE" type="POSITION" units="INCH"/>
      <DataItem id="Tact" category="SAMPLE" type="TEMPERATURE" units="CELSIUS"/>
      <DataItem id="mode" category="EVENT" type="CONTROLLER_MODE"/>
    </DataItems>
  </Device></Devices>
</MTConnectDevices>"""


def streams(next_sequence: int, items: dict) -> str:
    observations = "".join(
        f'<Position dataItemId="{id}" timestamp="2026-11-10T00:00:00Z" sequence="{i}">{value}</Position>'
        for i, (id, value) in enumerate(items.items(), start=1))
    return (f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<MTConnectStreams xmlns="urn:mtconnect.org:MTConnectStreams:2.0">'
            f'<Header creationTime="2026-11-10T00:00:00Z" nextSequence="{next_sequence}" firstSequence="1" '
            f'lastSequence="{next_sequence - 1}" instanceId="1" bufferSize="131072" sender="agent" version="2.0.0"/>'
            f'<Streams><DeviceStream name="Mill" uuid="mill-1"><ComponentStream component="Axes" componentId="a">'
            f'<Samples>{observations}</Samples></ComponentStream></DeviceStream></Streams></MTConnectStreams>')


def test_probe_parsing_keys_units_by_id_and_by_name():
    client = MtConnectClient(config({"Xact": "X_Axis"}))
    items = client._parse_probe_data_items(PROBE)
    assert items["Xact"] == "MILLIMETER" and items["Xposition"] == "MILLIMETER"
    assert items["Aact"] == "DEGREE" and items["mode"] is None


def test_unit_factors_canonicalize_to_meters_and_degrees():
    assert MtConnectClient._unit_to_canonical_factor("MILLIMETER") == 1e-3
    assert MtConnectClient._unit_to_canonical_factor("INCH") == 0.0254
    assert math.isclose(MtConnectClient._unit_to_canonical_factor("RADIAN"), 180.0 / math.pi)
    assert MtConnectClient._unit_to_canonical_factor("CELSIUS") is None
    assert MtConnectClient._unit_to_canonical_factor(None) is None


def test_observation_values_are_canonicalized_and_non_numeric_skipped():
    client = MtConnectClient(config({"Xact": "X_Axis", "Aact": "mill.A1"}))
    client._to_canonical = {"Xact": 1e-3, "Aact": 1.0}
    document = streams(10, {"Xact": "250", "Aact": "UNAVAILABLE", "Tact": "21.5"})
    assert client._parse_observation_values(document) == {"Xact": 0.25}
    assert client._parse_next_sequence(document) == 10
    with pytest.raises(Exception, match="nextSequence"):
        client._parse_next_sequence("<Root/>")


def test_multipart_boundary_parsing():
    assert MtConnectClient._parse_boundary('multipart/x-mixed-replace; boundary="abc"') == "abc"
    assert MtConnectClient._parse_boundary("multipart/x-mixed-replace;boundary=xyz") == "xyz"
    assert MtConnectClient._parse_boundary("text/xml") is None


# ---- an agent on a stdlib HTTP server -----------------------------------------------------------------


class Agent:
    """A fake MTConnect agent: `/<device>/probe`, `/<device>/current`, and a `/<device>/sample` multipart stream
    that sends the queued documents and then stays open until stopped."""

    def __init__(self):
        self.probe = PROBE
        self.current = streams(5, {"Xact": "100", "Aact": "30", "Sact": "1"})
        self.documents: "queue.Queue[str]" = queue.Queue()
        self.stop = threading.Event()
        self.requests: list[str] = []
        self.status = 200
        agent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                agent.requests.append(self.path)
                if agent.status != 200:
                    self.send_error(agent.status)
                    return
                if self.path.endswith("/probe"):
                    self._document(agent.probe)
                elif self.path.endswith("/current"):
                    self._document(agent.current)
                elif "/sample?" in self.path:
                    self._stream()
                else:
                    self.send_error(404)

            def _document(self, body: str):
                data = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/xml")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _stream(self):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace;boundary=agentboundary")
                self.end_headers()
                sequence = 100
                while not agent.stop.is_set():
                    try:
                        document = agent.documents.get(timeout=0.1)
                    except queue.Empty:
                        # The heartbeat the client requests: an empty document on an idle stream. It is also what
                        # delivers the previous part, since a part is complete only when the next boundary arrives.
                        sequence += 1
                        document = streams(sequence, {})
                    data = document.encode()
                    part = (b"--agentboundary\r\nContent-type: text/xml\r\nContent-length: "
                            + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
                    try:
                        self.wfile.write(part)
                        self.wfile.flush()
                    except OSError:
                        return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def agent():
    with Agent() as a:
        yield a


def next_model(client: MtConnectClient, timeout: float = 5.0) -> BaseModel:
    return client.queue.get(timeout=timeout)


def test_start_seeds_a_full_pose_from_current_then_streams_updates(agent):
    client = MtConnectClient(config({"Xact": "X_Axis", "Aact": "mill.A1", "Sact": "slide"}, url=agent.url))
    client.start()
    try:
        seed = next_model(client)
        assert math.isclose(seed.mill.X_Axis.position, 0.1) and seed.mill.A1.position == 30.0
        assert math.isclose(seed.slide.position, 0.0254)
        # Every request is scoped to the device, and the stream starts at current's nextSequence (the stream opens
        # on the client's thread after start() has returned, so wait for it).
        assert agent.requests[0] == "/Mill/probe" and agent.requests[1] == "/Mill/current"
        deadline = time.monotonic() + 5.0
        while len(agent.requests) < 3 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert agent.requests[2].startswith("/Mill/sample?from=5&interval=10&heartbeat=")
        agent.documents.put(streams(6, {"Xact": "200"}))
        update = next_model(client)
        assert math.isclose(update.mill.X_Axis.position, 0.2)
        assert update.mill.A1.position == 30.0, "the queued model is the complete pose, not the delta"
        agent.documents.put(streams(7, {"Aact": "UNAVAILABLE"}))
        agent.documents.put(streams(8, {"Aact": "45"}))
        update = next_model(client)
        assert update.mill.A1.position == 45.0 and math.isclose(update.mill.X_Axis.position, 0.2)
        assert client.exception is None
    finally:
        client.stop()
    assert client.exception is None
    with pytest.raises(RuntimeError, match="already started"):
        client._thread = threading.Thread()
        client.start()


def test_stop_unblocks_the_stream_and_a_second_start_works(agent):
    client = MtConnectClient(config({"Xact": "X_Axis"}, url=agent.url))
    client.start()
    next_model(client)
    started = time.monotonic()
    client.stop()
    assert time.monotonic() - started < 3.0
    client.start()
    next_model(client)
    client.stop()


def test_a_device_name_with_spaces_is_quoted_in_the_path(agent):
    client = MtConnectClient(config({"Xact": "X_Axis"}, url=agent.url + "/", device="Mill 1"))
    client.start()
    client.stop()
    assert agent.requests[0] == "/Mill%201/probe"


def test_a_missing_data_item_fails_start_with_the_ids(agent):
    client = MtConnectClient(config({"Xact": "X_Axis", "Nope": "mill.A1"}, url=agent.url))
    with pytest.raises(Exception, match=r"missing dataItemIds: \['Nope'\]"):
        client.start()
    assert client._thread is None, "the dead thread is cleaned up so start() can be retried"


def test_an_unconvertible_unit_fails_start(agent):
    client = MtConnectClient(config({"Tact": "X_Axis"}, url=agent.url))
    with pytest.raises(Exception, match="CELSIUS"):
        client.start()


def test_an_http_error_fails_start(agent):
    agent.status = 404
    client = MtConnectClient(config({"Xact": "X_Axis"}, url=agent.url))
    with pytest.raises(Exception, match="HTTPError 404"):
        client.start()


def test_an_unreachable_agent_fails_start():
    client = MtConnectClient(config({"Xact": "X_Axis"}, url="http://127.0.0.1:9"))
    with pytest.raises(Exception, match="URLError"):
        client.start()


def test_a_stream_the_agent_closes_surfaces_as_the_client_exception(agent):
    client = MtConnectClient(config({"Xact": "X_Axis"}, url=agent.url))
    client.start()
    next_model(client)
    agent.stop.set()  # the handler returns: EOF on the stream
    deadline = time.monotonic() + 5.0
    while client.exception is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert client.exception is not None and "closed by server" in str(client.exception)
    with pytest.raises(Exception, match="closed by server"):
        client.stop()
