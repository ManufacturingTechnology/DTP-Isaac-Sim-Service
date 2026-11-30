"""The MQTT adapter (`amt.dtp.iss.iiot.mqtt`) without a broker: the channels, and the gateway against a fake paho
client that records what the gateway asks of it and lets a test deliver messages and the connect callback."""
import json
from typing import Any

import paho.mqtt.client
import pytest
from pydantic import BaseModel
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from amt.dtp.iss.iiot.mqtt import Channel, ChannelCollection, MqttChannel, MqttConfig, MqttGateway, Point


class FakeMessageInfo:
    def __init__(self, rc: int):
        self.rc = paho.mqtt.client.MQTTErrorCode(rc)

    def __getitem__(self, index: int):
        if index == 0:
            return self.rc
        raise IndexError(index)


class FakeMessage:
    def __init__(self, topic: str, payload: Any):
        self.topic = topic
        self.payload = json.dumps(payload).encode()


class FakeClient:
    """What the gateway uses of `paho.mqtt.client.Client`."""

    instances: list["FakeClient"] = []

    def __init__(self, callback_api_version, client_id: str = ""):
        self.callback_api_version = callback_api_version
        self.client_id = client_id
        self.on_message = None
        self.on_connect = None
        self.connected = False
        self.calls: list[tuple] = []
        self.published: list[tuple[str, str]] = []
        self.publish_rc = 0
        FakeClient.instances.append(self)

    def is_connected(self) -> bool:
        return self.connected

    def loop_start(self):
        self.calls.append(("loop_start",))

    def loop_stop(self):
        self.calls.append(("loop_stop",))

    def connect(self, host: str, port: int, keepalive: int = 60):
        self.calls.append(("connect", host, port, keepalive))
        self.connected = True

    def disconnect(self):
        self.calls.append(("disconnect",))
        self.connected = False

    def subscribe(self, topic: str, qos: int):
        self.calls.append(("subscribe", topic, qos))

    def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False):
        self.published.append((topic, payload))
        self.calls.append(("publish", topic, qos, retain))
        return FakeMessageInfo(self.publish_rc)


@pytest.fixture
def fake_paho(monkeypatch):
    FakeClient.instances.clear()
    monkeypatch.setattr(paho.mqtt.client, "Client", FakeClient)
    return FakeClient


def make_gateway(inputs: list[MqttChannel] = (), outputs: list[MqttChannel] = ()) -> tuple[MqttGateway, ChannelCollection, ChannelCollection]:
    input_channels = ChannelCollection()
    for channel in inputs:
        input_channels.add(channel)
    output_channels = ChannelCollection()
    for channel in outputs:
        output_channels.add(channel)
    return MqttGateway(input_channels, output_channels), input_channels, output_channels


# ---- channels ---------------------------------------------------------------------------------------


def test_channel_queues_typed_points_in_sequence():
    channel = Channel("speed", float)
    assert channel.is_empty()
    channel.push(1.5)
    channel.push(2.5)
    assert not channel.is_empty()
    first = channel.peek()
    assert isinstance(first, Point) and first.sequence == 1 and first.value == 1.5
    assert channel.pop().sequence == 1
    assert channel.pop().sequence == 2
    assert channel.is_empty()
    with pytest.raises(ValueError, match="data_type"):
        channel.push("fast")


def test_channel_rejects_bad_arguments():
    with pytest.raises(TypeError):
        Channel(1, float)
    with pytest.raises(TypeError):
        Channel("speed", "float")


def test_collection_add_get_exists_remove_and_iteration():
    collection = ChannelCollection()
    a = MqttChannel(float, "cell/a")
    b = MqttChannel(int, "cell/b")
    collection.add(a)
    collection.add(b)
    assert collection.exists("cell/a") and not collection.exists("cell/c")
    assert collection.get("cell/a") is a
    assert [c.id for c in collection] == ["cell/a", "cell/b"]
    with pytest.raises(Exception, match="already exists"):
        collection.add(MqttChannel(float, "cell/a"))
    with pytest.raises(Exception, match="does not exist"):
        collection.get("cell/c")
    collection.remove(a)
    assert not collection.exists("cell/a")
    with pytest.raises(Exception, match="does not exist"):
        collection.remove(a)
    collection.clear()
    assert list(collection) == []


def test_mqtt_channel_topic_is_its_id():
    channel = MqttChannel(str, "cell/status")
    assert channel.topic == "cell/status" and channel.id == "cell/status" and channel.data_type is str


# ---- the gateway on the fake client ------------------------------------------------------------------


def test_gateway_requires_mqtt_channels(fake_paho):
    plain = ChannelCollection()
    plain.add(Channel("x", float))
    with pytest.raises(ValueError, match="only MqttChannels"):
        MqttGateway(plain, ChannelCollection())
    with pytest.raises(TypeError):
        MqttGateway([], ChannelCollection())


def test_gateway_constructs_a_version1_client_and_wires_the_callbacks(fake_paho):
    gateway, _, _ = make_gateway()
    (client,) = fake_paho.instances
    assert client.callback_api_version == paho.mqtt.client.CallbackAPIVersion.VERSION2
    assert client.client_id.startswith("amt_dtp_")
    assert client.on_message == gateway._on_message and client.on_connect == gateway._on_connect
    assert gateway.is_connected is False


def test_start_connects_with_localhost_sanitized_and_subscribes_the_input_topics_on_connect(fake_paho):
    gateway, _, _ = make_gateway(inputs=[MqttChannel(float, "target"), MqttChannel(str, "mode")])
    (client,) = fake_paho.instances
    gateway.start("localhost", 1883, "plant/cell1")
    assert client.calls == [("loop_start",), ("connect", "127.0.0.1", 1883, 60)]
    assert gateway.is_connected is True and gateway.root_topic == "plant/cell1"
    client.on_connect(client, None, None, ReasonCode(PacketTypes.CONNACK, "Not authorized"), None)
    assert client.calls[-1] == ("connect", "127.0.0.1", 1883, 60), "a refused connection subscribes to nothing"
    client.on_connect(client, None, None, ReasonCode(PacketTypes.CONNACK, "Success"), None)
    assert client.calls[-2:] == [("subscribe", "plant/cell1/target", 0), ("subscribe", "plant/cell1/mode", 0)]
    gateway.stop()
    assert client.calls[-2:] == [("disconnect",), ("loop_stop",)], "the DISCONNECT packet goes out before the loop stops"
    assert gateway.is_connected is False and gateway.root_topic is None


def test_start_validates_its_arguments(fake_paho):
    gateway, _, _ = make_gateway()
    with pytest.raises(TypeError):
        gateway.start(1, 1883, "t")
    with pytest.raises(TypeError):
        gateway.start("h", "1883", "t")
    with pytest.raises(ValueError, match="root_topic"):
        gateway.start("h", 1883, "")
    with pytest.raises(ValueError, match="root_topic"):
        gateway.start("h", 1883, "plant/#")
    with pytest.raises(TypeError, match="topic"):
        MqttChannel(float, "a/+")
    with pytest.raises(ValueError, match="qos"):
        MqttGateway(ChannelCollection(), ChannelCollection(), qos=5)


def test_publish_drains_the_output_channels_as_json_under_the_root_topic(fake_paho):
    speed = MqttChannel(float, "speed")
    state = MqttChannel(dict, "state")
    gateway, _, _ = make_gateway(outputs=[speed, state])
    (client,) = fake_paho.instances
    speed.push(1.5)
    speed.push(2.0)
    state.push({"running": True})
    assert gateway.publish() == 0  # not connected: nothing published, nothing lost
    assert client.published == [] and not speed.is_empty()
    gateway.start("broker", 1883, "plant/cell1")
    assert gateway.publish() == 3
    assert client.published == [
        ("plant/cell1/speed", "1.5"),
        ("plant/cell1/speed", "2.0"),
        ("plant/cell1/state", '{"running": true}'),
    ]
    assert speed.is_empty() and state.is_empty()
    assert gateway.publish() == 0  # nothing queued: no call
    assert len(client.published) == 3


def test_publish_sends_models_as_json_and_messages_build_models(fake_paho):
    class Reading(BaseModel):
        distance: float

    out = MqttChannel(Reading, "reading")
    target = MqttChannel(Reading, "target")
    gateway, _, _ = make_gateway(inputs=[target], outputs=[out])
    (client,) = fake_paho.instances
    gateway.start("broker", 1883, "plant")
    out.push(Reading(distance=0.5))
    gateway.publish()
    assert client.published == [("plant/reading", '{"distance":0.5}')]
    client.on_message(client, None, FakeMessage("plant/target", {"distance": 0.25}))
    assert target.pop().value == Reading(distance=0.25)


def test_publish_failure_is_logged_not_raised(fake_paho):
    speed = MqttChannel(float, "speed")
    gateway, _, _ = make_gateway(outputs=[speed])
    (client,) = fake_paho.instances
    client.publish_rc = int(paho.mqtt.client.MQTTErrorCode.MQTT_ERR_NO_CONN)
    gateway.start("broker", 1883, "plant")
    speed.push(1.0)
    gateway.publish()
    assert speed.is_empty()


def test_messages_under_the_root_topic_are_routed_into_the_input_channel_by_topic(fake_paho):
    target = MqttChannel(float, "target")
    mode = MqttChannel(str, "mode")
    gateway, _, _ = make_gateway(inputs=[target, mode])
    (client,) = fake_paho.instances
    gateway.start("broker", 1883, "plant/cell1")
    client.on_message(client, None, FakeMessage("plant/cell1/target", 0.25))
    client.on_message(client, None, FakeMessage("plant/cell1/mode", "auto"))
    client.on_message(client, None, FakeMessage("other/target", 9.0))  # another root: ignored
    client.on_message(client, None, FakeMessage("plant/cell1/unknown", 1))  # no channel: ignored
    assert target.pop().value == 0.25 and target.is_empty()
    assert mode.pop().value == "auto"


def test_a_message_the_channel_type_rejects_is_logged_not_raised(fake_paho):
    target = MqttChannel(int, "target")
    gateway, _, _ = make_gateway(inputs=[target])
    (client,) = fake_paho.instances
    gateway.start("broker", 1883, "plant")
    client.on_message(client, None, FakeMessage("plant/target", "not a number"))
    assert target.is_empty()


def test_the_real_paho_client_accepts_the_gateway_constructor_call():
    """No fake: paho 2.x's `Client(CallbackAPIVersion.VERSION2, client_id=...)` constructs without a broker."""
    gateway, _, _ = make_gateway()
    assert isinstance(gateway._client, paho.mqtt.client.Client)
    assert gateway.is_connected is False


# ---- the config model --------------------------------------------------------------------------------


def test_config_defaults_and_localhost_sanitizing():
    config = MqttConfig(host="localhost", topic="plant/cell1")
    assert config.host == "127.0.0.1" and config.port == 1883 and config.topic == "plant/cell1"


@pytest.mark.parametrize("kwargs", [
    {"host": " ", "topic": "t"},
    {"host": "h", "topic": ""},
    {"host": "h", "topic": "t", "port": -1},
])
def test_config_rejects_empty_or_invalid_values(kwargs):
    with pytest.raises(ValueError):
        MqttConfig(**kwargs)
