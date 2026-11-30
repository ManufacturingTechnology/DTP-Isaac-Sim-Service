"""The segment servers (`amt.dtp.iss.control.segment.servers`) on the fake components, without a broker or a
cluster: the messaging base's thread, outbox, command modes (latest, queue), `publish_every` and info server through
a minimal server; the MQTT server on a fake paho client; the Kafka server on a fake producer and consumer; the HTTP
Segment API as a member of the family (`/api/segment/servers`)."""
import json
import threading
import time
from typing import Any, List, Optional

import paho.mqtt.client
import pytest
import requests

from amt.dtp.iss.control.segment.engine import SegmentEngine
from amt.dtp.iss.control.segment.kafka import KafkaSegmentServer
from amt.dtp.iss.control.segment.mqtt import MqttSegmentServer, topic_segment
from amt.dtp.iss.control.segment.server import SegmentApi
from amt.dtp.iss.control.segment.servers import (
    CommandRejected,
    MessagingSegmentServer,
    SegmentServer,
    SegmentServerInfo,
    SegmentServerSubset,
)

from .conftest import free_port


def wait_for(predicate, timeout: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


# ---- the messaging base --------------------------------------------------------------------------------

class MemoryServer(MessagingSegmentServer):
    """The smallest server: records what it publishes; a test feeds it commands through `receive`."""

    protocol = "memory"

    def __init__(self, components, fail_connect: bool = False, **kwargs):
        super().__init__(components, **kwargs)
        self.fail_connect = fail_connect
        self.connected = False
        self.published: List[Any] = []
        self.polls = 0
        self.errors: List[CommandRejected] = []

    def _connect(self):
        if self.fail_connect:
            raise ConnectionError("no broker")
        self.connected = True

    def _disconnect(self):
        self.connected = False

    def _publish(self, event):
        self.published.append(event)

    def _poll(self):
        self.polls += 1

    def _report(self, error):
        super()._report(error)
        self.errors.append(error)

    def _addresses(self):
        return {"memory": True}

    def pages(self):
        return {"hello.txt": ("text/plain; charset=utf-8", "hello\n")}

    def documentation(self):
        return "<h2>Documentation</h2><p>in memory</p>"


def test_lifecycle_and_events(cell):
    s = MemoryServer(cell, title="Mill", poll_interval=0.005)
    assert isinstance(s, SegmentServer) and not s.running
    s.start()
    assert s.running and s.connected
    s.step(0.01, 0.01)
    s.step(0.01, 0.02)
    assert wait_for(lambda: len(s.published) == 2)
    assert [e.event for e in s.published] == ["frame", "frame"]
    assert [e.sequence for e in s.published] == [1, 2]
    assert wait_for(lambda: s.polls > 0), "the server polls while the outbox is empty"
    s.stop()
    assert not s.running and not s.connected
    s.stop()  # idempotent


def test_start_failure_raises(cell):
    s = MemoryServer(cell, fail_connect=True)
    with pytest.raises(RuntimeError, match="failed to connect.*no broker"):
        s.start()
    assert not s.running


def test_latest_mode_applies_the_newest_commands_on_the_next_step(cell):
    s = MemoryServer(cell, title="Mill")  # commands="latest" by default
    assert s.commands == "latest" and s.subset.queued_frames is False
    assert s.receive(json.dumps({"frame_id": 7, "components": {"Mill_Cell": {"conveyor": {"velocity": 0.5}}}}))
    assert s.receive(b'{"conveyor": {"velocity": 0.9}}', component="Mill_Cell")  # newer: replaces the component's commands
    assert s.receive({"beacon": {"r": 1.0, "g": 0.0, "b": 0.0}}, component="Mill_Cell")  # newer still: replaces again
    assert s.segment.queue_length == 0, "nothing is queued until the step pulls the latest commands"
    assert list(s.pending_commands) == ["Mill_Cell"]
    s.step(0.01)
    assert cell.beacon.r == 1.0 and cell.conveyor == 0.0, "the burst collapsed to its newest command"
    assert s.pending_commands == {}
    assert cell.writes[-1].model_fields_set == {"beacon"}
    s.step(0.01)
    assert len(cell.writes) == 1, "nothing new: nothing applied"


def test_latest_mode_keeps_frame_id_and_merges_components(cell, line):
    engine = SegmentEngine({"cell": cell, "line": line}, name="Floor")
    s = MemoryServer(engine)
    s.receive({"frame_id": 3, "components": {"cell": {"conveyor": {"velocity": 0.25}}}})
    s.receive({"belt": {"velocity": 0.75}}, component="line")
    response = engine.step(0.01)
    assert response.frame_id == 3
    assert cell.conveyor == 0.25 and line.belt == 0.75


def test_queue_mode_applies_one_frame_per_step(cell):
    s = MemoryServer(cell, title="Mill", commands="queue")
    assert s.subset.queued_frames is True
    assert s.receive(json.dumps({"frame_id": 7, "components": {"Mill_Cell": {"conveyor": {"velocity": 0.5}}}}))
    assert s.receive(b'{"beacon": {"r": 1.0, "g": 0.0, "b": 0.0}}', component="Mill_Cell")
    assert s.segment.queue_length == 2
    s.step(0.01)
    assert cell.conveyor == 0.5 and cell.beacon.r is None, "the first frame only"
    s.step(0.01)
    assert cell.beacon.r == 1.0, "the second frame on the second step"


def test_receive_rejects_bad_commands(cell):
    s = MemoryServer(cell, title="Mill")
    assert not s.receive("not json")
    assert not s.receive({"components": {"nobody": {}}})
    assert not s.receive({"velocity": "fast"}, component="Mill_Cell")
    assert not s.receive({}, component="unknown")
    assert [e.code for e in s.errors] == ["INVALID_FRAME"] * 4
    assert s.segment.queue_length == 0 and s.pending_commands == {}


def test_queue_mode_reports_a_full_queue(cell):
    engine = SegmentEngine(cell, name="Mill", max_queue_length=1)
    s = MemoryServer(engine, commands="queue")
    assert s.receive({"components": {}})
    assert not s.receive({"components": {}})
    assert s.errors[-1].code == "QUEUE_FULL"


def test_publish_every_and_outbox_drops(cell):
    s = MemoryServer(cell, title="Mill", publish_every=3, outbox_size=2)  # never started: nothing drains the outbox
    for _ in range(9):
        s.step(0.01)
    assert [e.sequence for e in list(s._outbox.queue)] == [6, 9], "every third frame, the oldest dropped when full"
    assert s.dropped_events == 1


def test_info_server_serves_info_and_pages(cell):
    s = MemoryServer(cell, title="Mill", info_port=0, info_host="127.0.0.1")
    s.start()
    try:
        base = f"http://127.0.0.1:{s.info_server.port}"
        info = requests.get(f"{base}/info").json()
        assert info["protocol"] == "memory" and info["title"] == "Mill" and info["addresses"] == {"memory": True}
        assert requests.get(f"{base}/hello.txt").text == "hello\n"
        page = requests.get(f"{base}/")
        assert page.headers["Content-Type"].startswith("text/html")
        assert "<title>Mill: memory segment server</title>" in page.text
        assert '<a href="/info">' in page.text and '<a href="/hello.txt">' in page.text, "the menu"
        assert "<code>Mill_Cell</code>" in page.text and "<p>A fake mill cell for tests</p>" in page.text
        assert "<h2>Documentation</h2>" in page.text, "the server's own documentation on the page"
        assert requests.get(f"{base}/nothing").status_code == 404
    finally:
        s.stop()
    with pytest.raises(requests.ConnectionError):
        requests.get(f"{base}/info", timeout=0.5)


def test_arguments(cell, line):
    engine = SegmentEngine({"cell": cell, "line": line}, name="Floor")
    s = MemoryServer(engine, description="the floor", version="2.0.0")
    info = s.info()
    assert isinstance(info, SegmentServerInfo)
    assert info.protocol == "memory" and info.title == "Floor" and info.description == "the floor"
    assert info.version == "2.0.0" and info.fingerprint == engine.fingerprint
    assert [c.id for c in info.components] == ["cell", "line"]
    assert info.subset == SegmentServerSubset(queued_frames=False, acknowledged=False, sequenced=True, replay=False,
                                              timing_modes=["lockstep", "as_fast_as_possible"])
    assert info.status.state == "running"
    with pytest.raises(ValueError, match="model_prefix"):
        MemoryServer(engine, model_prefix="Other")
    with pytest.raises(ValueError, match="commands"):
        MemoryServer(cell, commands="newest")
    with pytest.raises(ValueError, match="publish_every"):
        MemoryServer(cell, publish_every=0)
    with pytest.raises(ValueError, match="info_port"):
        MemoryServer(cell, info_port=70000)


def test_segment_api_is_a_server_and_lists_them_all(cell, line):
    engine = SegmentEngine({"cell": cell, "line": line}, name="Floor")
    s = MemoryServer(engine, version="3.0.0")
    api = SegmentApi(engine, port=free_port(), host="127.0.0.1")
    assert isinstance(api, SegmentServer) and api.protocol == "http"
    assert engine.servers == [s, api]
    assert api.subset.acknowledged is True and api.info().addresses["url"].endswith("/api/segment")
    api.start()
    try:
        listed = requests.get(f"http://127.0.0.1:{api.port}/api/segment/servers").json()
        assert [(i["protocol"], i["version"]) for i in listed] == [("memory", "3.0.0"), ("http", "0.1.0")]
        assert listed[0]["addresses"] == {"memory": True} and listed[1]["addresses"]["docs"].endswith("/api/docs")
    finally:
        api.stop()
    engine.detach_server(s)
    assert engine.servers == [api]


# ---- MQTT ------------------------------------------------------------------------------------------------

class FakeMessageInfo:
    def __init__(self, rc: int = 0):
        self.rc = rc


class FakeMessage:
    def __init__(self, topic: str, payload: Any):
        self.topic = topic
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()


class FakePaho:
    """What the MQTT server uses of `paho.mqtt.client.Client`; `deliver` plays a message into on_message."""

    def __init__(self):
        self.on_connect = None
        self.on_message = None
        self.connected = False
        self.calls: List[tuple] = []
        self.published: List[tuple] = []  # (topic, payload, qos, retain)
        self.subscriptions: List[tuple] = []

    def is_connected(self):
        return self.connected

    def loop_start(self):
        self.calls.append(("loop_start",))

    def loop_stop(self):
        self.calls.append(("loop_stop",))

    def connect(self, host, port, keepalive=60):
        self.calls.append(("connect", host, port, keepalive))
        self.connected = True
        reason = paho.mqtt.client.ReasonCode(paho.mqtt.client.PacketTypes.CONNACK, "Success")
        self.on_connect(self, None, {}, reason, None)

    def disconnect(self):
        self.calls.append(("disconnect",))
        self.connected = False

    def subscribe(self, topic, qos=0):
        self.subscriptions.append((topic, qos))

    def publish(self, topic, payload=None, qos=0, retain=False):
        self.published.append((topic, payload, qos, retain))
        return FakeMessageInfo()

    def deliver(self, topic: str, payload: Any):
        self.on_message(self, None, FakeMessage(topic, payload))

    def messages(self, topic: str) -> List[Any]:
        return [p for t, p, _, _ in self.published if t == topic]


@pytest.fixture
def paho_client():
    return FakePaho()


def test_topic_segment():
    assert topic_segment("AMT VM-A1") == "amt-vm-a1"
    assert topic_segment("Mill Cell") == "mill-cell"
    with pytest.raises(ValueError):
        topic_segment("---")


def test_mqtt_connect_subscribes_and_publishes_info(cell, paho_client):
    s = MqttSegmentServer(cell, title="Mill Cell", host="localhost", port=1883, qos=1, client_factory=lambda: paho_client)
    assert s.root_topic == "mill-cell"
    s.start()
    assert ("connect", "127.0.0.1", 1883, 60) in paho_client.calls
    assert paho_client.subscriptions == [("mill-cell/commands", 1), ("mill-cell/commands/+", 1)]
    info = json.loads(paho_client.messages("mill-cell/info")[0])
    assert info["protocol"] == "mqtt" and info["addresses"]["commands"] == "mill-cell/commands"
    assert info["addresses"]["component_commands"] == {"Mill_Cell": "mill-cell/commands/Mill_Cell"}
    assert info["subset"] == {"queued_frames": False, "acknowledged": False, "sequenced": True, "replay": False,
                              "timing_modes": ["lockstep", "as_fast_as_possible"]}
    assert paho_client.published[0][3] is True, "info is retained"
    s.stop()
    cleared = [(topic, retain) for topic, payload, _, retain in paho_client.published if payload is None]
    assert cleared == [("mill-cell/info", True), ("mill-cell/status", True), ("mill-cell/frame", True)]
    assert paho_client.calls[-2:] == [("disconnect",), ("loop_stop",)]


def test_mqtt_frames_status_and_commands(cell, paho_client):
    s = MqttSegmentServer(cell, title="Mill Cell", client_factory=lambda: paho_client, poll_interval=0.005)
    s.start()
    paho_client.deliver("mill-cell/commands/Mill_Cell", {"conveyor": {"velocity": 0.75}})
    paho_client.deliver("mill-cell/commands", {"frame_id": 3, "components": {"Mill_Cell": {"beacon": {"r": 0, "g": 1, "b": 0}}}})
    paho_client.deliver("mill-cell/other", {"ignored": True})
    assert s.segment.queue_length == 0 and list(s.pending_commands) == ["Mill_Cell"]
    s.step(0.01, 0.01)  # latest mode: the newest commands per component, as one frame
    s.step(0.01, 0.02)
    assert wait_for(lambda: len(paho_client.messages("mill-cell/frame")) == 2)
    frames = [json.loads(p) for p in paho_client.messages("mill-cell/frame")]
    assert frames[0]["sequence"] == 1 and frames[0]["frame_id"] == 3
    assert frames[0]["components"]["Mill_Cell"]["status"] == "applied"
    assert frames[1]["components"]["Mill_Cell"]["status"] == "not_addressed"
    assert cell.beacon.g == 1.0 and cell.conveyor == 0.0, "the whole frame replaced the component's earlier commands"
    assert not paho_client.messages("mill-cell/status")
    # a failed write halts: the status event is retained and the info is republished with the halt
    cell.fail_on_write = True
    paho_client.deliver("mill-cell/commands/Mill_Cell", {"conveyor": {"velocity": 0.1}})
    s.step(0.01, 0.03)
    assert wait_for(lambda: len(paho_client.messages("mill-cell/status")) == 1)
    status = json.loads(paho_client.messages("mill-cell/status")[0])
    assert status["state"] == "halted" and status["reason"] == "frame_failed"
    assert wait_for(lambda: len(paho_client.messages("mill-cell/info")) == 2)
    assert json.loads(paho_client.messages("mill-cell/info")[-1])["status"]["state"] == "halted"
    # a rejected command is reported on the errors topic
    paho_client.deliver("mill-cell/commands", "garbage")
    assert json.loads(paho_client.messages("mill-cell/errors")[0])["code"] == "INVALID_FRAME"
    s.stop()


def test_mqtt_arguments(cell, paho_client):
    with pytest.raises(ValueError, match="qos"):
        MqttSegmentServer(cell, qos=3, client_factory=lambda: paho_client)
    with pytest.raises(ValueError, match="root_topic"):
        MqttSegmentServer(cell, root_topic="a/#", client_factory=lambda: paho_client)
    with pytest.raises(ValueError, match="port"):
        MqttSegmentServer(cell, port=0, client_factory=lambda: paho_client)
    s = MqttSegmentServer(cell, root_topic="plant/cell-1", retain_frames=True, commands="queue",
                          client_factory=lambda: paho_client)
    assert s.topic("frame") == "plant/cell-1/frame" and s.subset.queued_frames is True


# ---- Kafka -----------------------------------------------------------------------------------------------

class FakeRecord:
    def __init__(self, value: bytes, key: Optional[bytes]):
        self.value = value
        self.key = key


class FakeProducer:
    def __init__(self):
        self.sent: List[tuple] = []
        self.closed = False
        self.flushed = False

    def send(self, topic, value=None, key=None):
        self.sent.append((topic, value, key))

    def flush(self, timeout=None):
        self.flushed = True

    def close(self):
        self.closed = True

    def messages(self, topic: str) -> List[Any]:
        return [json.loads(v) for t, v, _ in self.sent if t == topic]


class FakeConsumer:
    def __init__(self, topic: str):
        self.topic = topic
        self.pending: List[FakeRecord] = []
        self.lock = threading.Lock()
        self.closed = False

    def poll(self, timeout_ms=0, max_records=None):
        with self.lock:
            records, self.pending = self.pending, []
        return {("commands", 0): records} if records else {}

    def close(self):
        self.closed = True

    def deliver(self, payload: Any, key: Optional[str] = None):
        with self.lock:
            self.pending.append(FakeRecord(json.dumps(payload).encode(), key.encode() if key else None))


def test_kafka_topics_commands_and_lifecycle(cell):
    producer, consumers = FakeProducer(), {}

    def consumer_factory(topic):
        consumers[topic] = FakeConsumer(topic)
        return consumers[topic]

    s = KafkaSegmentServer(cell, title="Mill Cell", bootstrap_servers="kafka:9092", producer_factory=lambda: producer,
                           consumer_factory=consumer_factory, poll_interval=0.005)
    assert s.topic_prefix == "mill-cell"
    s.start()
    consumer = consumers["mill-cell.commands"]
    info = producer.messages("mill-cell.info")[0]
    assert info["protocol"] == "kafka" and info["subset"]["replay"] is True and info["subset"]["queued_frames"] is False
    assert info["addresses"]["component_commands"]["Mill_Cell"] == {"topic": "mill-cell.commands", "key": "Mill_Cell"}
    consumer.deliver({"conveyor": {"velocity": 0.25}}, key="Mill_Cell")
    consumer.deliver({"frame_id": 9, "components": {}})
    assert wait_for(lambda: s.pending_commands != {}), "the server polls the consumer"
    s.step(0.01)
    s.step(0.01)
    assert wait_for(lambda: len(producer.messages("mill-cell.frame")) == 2)
    assert producer.messages("mill-cell.frame")[0]["frame_id"] == 9
    assert cell.conveyor == 0.25
    consumer.deliver("garbage")
    assert wait_for(lambda: producer.messages("mill-cell.errors"))
    s.stop()
    assert producer.flushed and producer.closed and consumer.closed


def test_kafka_arguments(cell):
    with pytest.raises(ValueError, match="topic_prefix"):
        KafkaSegmentServer(cell, topic_prefix="bad topic", producer_factory=FakeProducer, consumer_factory=FakeConsumer)
    s = KafkaSegmentServer(cell, topic_prefix="plant.cell_1", group_id="g1", producer_factory=FakeProducer,
                           consumer_factory=FakeConsumer)
    assert s.topic("status") == "plant.cell_1.status"
    assert s.info().addresses["group_id"] == "g1"
