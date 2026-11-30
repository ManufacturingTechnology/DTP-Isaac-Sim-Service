"""The MQTT adapter for behavior scripts: channels of timestamped points, and a gateway that publishes the output
channels to a broker and routes the broker's messages into the input channels (`paho-mqtt`, a dependency of the
lib). For a whole segment over MQTT (frames, status, commands by component), use the segment server,
`amt.dtp.iss.control.segment.mqtt`; this adapter is for a script's own values.

A script fills output channels while the simulation steps and calls :meth:`MqttGateway.publish` once per step (was
`publish_synchronous`); the gateway's network loop
runs on paho's own thread, so nothing here waits on the broker. Moved from the extension (`amt.dtp.ise.iiot.core`) on 2026-11-10; cleaned up the same day:
channels are deques, the collection raises `KeyError` / `ValueError`, the gateway subscribes to the input channels'
topics only (not the whole root), takes a QoS, converts dict and pydantic-model payloads, stops in the right order
(disconnect, then the loop), and the config's port is a TCP port.
"""
import collections
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Deque, Dict, Iterator, Optional

import paho.mqtt.client
from pydantic import BaseModel, Field, field_validator

from amt.dtp.iss.logging import _logger


@dataclass(frozen=True)
class Point:
    sequence: int
    timestamp: datetime
    value: Any


class Channel:
    """A queue of points of one data type, identified by an id."""

    def __init__(self, id: str, data_type: type):
        if not isinstance(id, str):
            raise TypeError("id must be a str")
        if not isinstance(data_type, type):
            raise TypeError("data_type must be a type")
        self._id = id
        self._data_type = data_type
        self._points: Deque[Point] = collections.deque()
        self._current_sequence = 0

    @property
    def id(self) -> str:
        return self._id

    @property
    def data_type(self) -> type:
        return self._data_type

    def __len__(self) -> int:
        return len(self._points)

    def is_empty(self) -> bool:
        return not self._points

    def clear(self) -> None:
        self._points.clear()

    def peek(self) -> Point:
        """The oldest point, left in the queue (`IndexError` when empty)."""
        if not self._points:
            raise IndexError(f"channel '{self._id}' is empty")
        return self._points[0]

    def pop(self) -> Point:
        """The oldest point, removed (`IndexError` when empty)."""
        if not self._points:
            raise IndexError(f"channel '{self._id}' is empty")
        return self._points.popleft()

    def push(self, value: Any) -> None:
        """Append ``value`` (an instance of `data_type`) as the next point, stamped now."""
        if not isinstance(value, self._data_type):
            raise ValueError(f"channel '{self._id}': type(value) must match Channel.data_type ({self._data_type.__name__})")
        self._current_sequence += 1
        self._points.append(Point(self._current_sequence, datetime.now(timezone.utc), value))


class ChannelCollection:
    """Channels by id."""

    def __init__(self):
        self._channels: Dict[str, Channel] = {}

    def __iter__(self) -> Iterator[Channel]:
        return iter(list(self._channels.values()))

    def __len__(self) -> int:
        return len(self._channels)

    def clear(self) -> None:
        self._channels.clear()

    def add(self, channel: Channel) -> None:
        if not isinstance(channel, Channel):
            raise TypeError("channel must be a Channel")
        if channel.id in self._channels:
            raise ValueError(f"Channel with id '{channel.id}' already exists")
        self._channels[channel.id] = channel

    def exists(self, id: str) -> bool:
        if not isinstance(id, str):
            raise TypeError("id must be a str")
        return id in self._channels

    def get(self, id: str) -> Channel:
        if not isinstance(id, str):
            raise TypeError("id must be a str")
        if id not in self._channels:
            raise KeyError(f"Channel with id '{id}' does not exist")
        return self._channels[id]

    def remove(self, channel: Channel) -> None:
        if not isinstance(channel, Channel):
            raise TypeError("channel must be a Channel")
        if channel.id not in self._channels:
            raise KeyError(f"Channel with id '{channel.id}' does not exist")
        del self._channels[channel.id]


class MqttChannel(Channel):
    """A channel whose id is its topic, relative to the gateway's root topic."""

    def __init__(self, data_type: type, topic: str):
        if not isinstance(topic, str) or not topic or "+" in topic or "#" in topic:
            raise TypeError("topic must be a non-empty str without wildcards")
        super().__init__(topic, data_type)

    @property
    def topic(self) -> str:
        return self._id


class MqttGateway:
    """Publishes the output channels under ``<root topic>/<channel topic>`` as JSON, and pushes every message
    received on an input channel's topic into that channel, converted to the channel's data type (a dict as is, a
    pydantic model validated, anything else constructed from the payload).

    :param input_channels, output_channels: `MqttChannel` collections (the output ones drained by :meth:`publish`).
    :param qos: The QoS of every publication and subscription (0, 1 or 2).
    """

    def __init__(self, input_channels: ChannelCollection, output_channels: ChannelCollection, qos: int = 0):
        for name, channels in (("input_channels", input_channels), ("output_channels", output_channels)):
            if not isinstance(channels, ChannelCollection):
                raise TypeError(f"{name} must be a ChannelCollection")
            if not all(isinstance(channel, MqttChannel) for channel in channels):
                raise ValueError(f"{name} must contain only MqttChannels")
        if qos not in (0, 1, 2):
            raise ValueError("qos must be 0, 1 or 2")
        self._input_channels = input_channels
        self._output_channels = output_channels
        self._qos = qos
        # paho 2.x's current callback API (VERSION2: `on_connect(client, userdata, flags, reason_code, properties)`;
        # VERSION1, the 1.x signatures, is deprecated and warns on every construction).
        self._client = paho.mqtt.client.Client(
            paho.mqtt.client.CallbackAPIVersion.VERSION2, client_id=f"amt_dtp_{uuid.uuid4().hex}")
        self._client.on_message = self._on_message
        self._client.on_connect = self._on_connect
        self._root_topic: Optional[str] = None

    @property
    def is_connected(self) -> bool:
        return self._client.is_connected()

    @property
    def root_topic(self) -> Optional[str]:
        return self._root_topic

    def start(self, host: str, port: int, root_topic: str, keepalive: int = 60) -> None:
        """Connect to the broker (paho's loop on its own thread) and, once connected, subscribe to the input topics."""
        if not isinstance(host, str) or not host.strip():
            raise TypeError("host must be a non-empty str")
        if not isinstance(port, int) or not 0 < port < 65536:
            raise TypeError("port must be a TCP port (int)")
        if not isinstance(root_topic, str):
            raise TypeError("root_topic must be a str")
        if not root_topic or root_topic.endswith("/") or "+" in root_topic or "#" in root_topic:
            raise ValueError("root_topic must be a non-empty topic without wildcards, not ending in '/'")
        self._root_topic = root_topic
        self._client.loop_start()
        # 'localhost' resolves to IPv6 (::1) first on Windows and stalls ~2 s on the fallback to IPv4.
        self._client.connect(host.replace("localhost", "127.0.0.1"), port, keepalive)

    def stop(self) -> None:
        """Disconnect (the DISCONNECT packet goes out on the loop), then stop the loop."""
        try:
            self._client.disconnect()
        finally:
            self._client.loop_stop()
        self._root_topic = None
        _logger.trace("Disconnected from MQTT Broker")

    def publish(self) -> int:
        """Publish and drain every output channel; returns the number of messages published. Nothing is published
        (or lost) while the gateway is not connected."""
        if all(channel.is_empty() for channel in self._output_channels):
            return 0
        if not self._client.is_connected():
            _logger.trace("MQTT Gateway is not connected")
            return 0
        published = 0
        for channel in self._output_channels:
            topic = f"{self._root_topic}/{channel.topic}"
            while not channel.is_empty():
                value = channel.pop().value
                message = value.model_dump_json() if isinstance(value, BaseModel) else json.dumps(value)
                result: paho.mqtt.client.MQTTMessageInfo = self._client.publish(topic, message, self._qos)
                if result.rc != 0:
                    _logger.warning(f"MQTT Gateway failed to send message ({result.rc}) '{message}' to topic '{topic}'")
                published += 1
        return published

    def _on_connect(self, client: paho.mqtt.client.Client, userdata: Any, flags: Any, reason_code: Any,
                    properties: Any = None) -> None:
        try:
            if reason_code.is_failure:
                _logger.warning(f"Failed to connect: {reason_code.getName()}")
                return
            _logger.trace("Connected to MQTT Broker")
            for channel in self._input_channels:
                client.subscribe(f"{self._root_topic}/{channel.topic}", self._qos)
        except Exception as ex:
            _logger.error("Error on connecting to MQTT Broker", exception=ex)

    def _on_message(self, client: paho.mqtt.client.Client, userdata: Any, message: paho.mqtt.client.MQTTMessage) -> None:
        try:
            prefix = f"{self._root_topic}/"
            if not message.topic.startswith(prefix):
                return
            topic = message.topic[len(prefix):]
            for channel in self._input_channels:
                if channel.topic == topic:
                    payload = json.loads(message.payload)
                    channel.push(self._convert(channel.data_type, payload))
        except Exception as ex:
            _logger.error("Error receiving MQTT message", exception=ex)

    @staticmethod
    def _convert(data_type: type, payload: Any) -> Any:
        if isinstance(payload, data_type):
            return payload
        if issubclass(data_type, BaseModel):
            return data_type.model_validate(payload)
        return data_type(payload)


class MqttConfig(BaseModel):
    """A behavior script's MQTT configuration (the broker, and the root topic)."""

    host: str = Field(title="Broker Host", description="The IP address or hostname of the MQTT Broker.")
    port: int = Field(1883, title="Broker Port", description="The port of the MQTT Broker.", ge=1, le=65535)
    topic: str = Field(title="Topic", description="The root topic where values should be published.")

    @field_validator("host")
    @classmethod
    def validate_host(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("host must not be empty")
        # 'localhost' -> '127.0.0.1' (see MqttGateway.start): avoids the ~2 s Windows IPv6 fallback per connection.
        return v.replace("localhost", "127.0.0.1")

    @field_validator("topic")
    @classmethod
    def validate_topic(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("topic must not be empty")
        return v
