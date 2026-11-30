"""The MQTT segment server: a segment's frames on a broker (`paho-mqtt`, a dependency of the lib).

Topics under the root topic (``<root>`` defaults to the title as a topic segment):

| Topic | Direction | Payload |
|---|---|---|
| ``<root>/info`` | published, retained | `SegmentServerInfo` (on connect, and after every status change) |
| ``<root>/frame`` | published (every `publish_every`-th step) | the response frame (the Segment API's ``frame`` event) |
| ``<root>/status`` | published, retained | the status event (halted, paused, cleared, stopped) |
| ``<root>/config`` | published | the configuration event |
| ``<root>/errors`` | published | `CommandRejected`: a command that was not taken |
| ``<root>/commands`` | subscribed | a whole command frame (JSON) |
| ``<root>/commands/<component>`` | subscribed | one component's commands (JSON) |

Commands follow the server's mode: **latest** (the default) applies the newest commands per component on the next
step; **queue** applies every message as one frame, one per step, in order. Delivery and ordering are the broker's
(QoS per `qos`, 0 by default); every published event carries the engine's sequence. paho's network loop runs on its
own thread (`loop_start`), publishing is thread-safe, and the callbacks hand commands to `receive`; the server thread
only encodes and publishes.
"""
import re
import uuid
from typing import Any, Callable, Dict, Optional

import paho.mqtt.client

from ...logging import _logger
from .engine import SegmentEvent
from .servers import CommandRejected, MessagingSegmentServer

ClientFactory = Callable[[], paho.mqtt.client.Client]


def topic_segment(text: str) -> str:
    """A string as one MQTT topic level: lowercase, runs of other characters as ``-`` (``AMT VM-A1`` -> ``amt-vm-a1``)."""
    segment = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not segment:
        raise ValueError(f"{text!r} leaves nothing to make a topic from")
    return segment


class MqttSegmentServer(MessagingSegmentServer):
    """A segment over MQTT. ``MqttSegmentServer(cell, host="broker.local")``, then `start`, `step`, `stop`.

    :param host, port: The broker. ``localhost`` is rewritten to ``127.0.0.1`` (the IPv6 fallback costs seconds on
        Windows).
    :param root_topic: The topic level everything sits under; defaults to the title as a topic segment.
    :param qos: The QoS of every publication and subscription (0, 1 or 2).
    :param retain_frames: Whether the latest frame is retained on ``<root>/frame`` (a late dashboard gets it at once).
    :param keepalive: paho's keepalive in seconds.
    :param client_factory: Makes the paho client (tests pass a fake); defaults to a paho 2 client with the
        version-2 callbacks and a random client id.
    """

    protocol = "mqtt"

    def __init__(self, components: Any, host: str = "127.0.0.1", port: int = 1883, root_topic: Optional[str] = None,
                 qos: int = 0, retain_frames: bool = False, keepalive: int = 60,
                 client_factory: Optional[ClientFactory] = None, **kwargs: Any):
        super().__init__(components, **kwargs)
        if not isinstance(host, str) or not host.strip():
            raise TypeError("host must be a non-empty str")
        if not isinstance(port, int) or not 0 < port < 65536:
            raise ValueError("port must be a TCP port")
        if qos not in (0, 1, 2):
            raise ValueError("qos must be 0, 1 or 2")
        if root_topic is None:
            root_topic = topic_segment(self.title)
        if not isinstance(root_topic, str) or not root_topic or root_topic.startswith("/") or root_topic.endswith("/") \
                or "+" in root_topic or "#" in root_topic:
            raise ValueError("root_topic must be a topic without wildcards, not starting or ending with '/'")
        self._host = host.replace("localhost", "127.0.0.1")
        self._port = port
        self._root = root_topic
        self._qos = qos
        self._retain_frames = bool(retain_frames)
        self._keepalive = int(keepalive)
        self._client_factory = client_factory or self._default_client
        self._client: Optional[paho.mqtt.client.Client] = None

    @property
    def root_topic(self) -> str:
        return self._root

    def topic(self, name: str) -> str:
        return f"{self._root}/{name}"

    def _addresses(self) -> Dict[str, Any]:
        return {
            "broker": f"{self._host}:{self._port}", "qos": self._qos,
            "info": self.topic("info"), "frame": self.topic("frame"), "status": self.topic("status"),
            "config": self.topic("config"), "errors": self.topic("errors"), "commands": self.topic("commands"),
            "component_commands": {id: self.topic(f"commands/{id}") for id in self.components},
        }

    # ---- paho --------------------------------------------------------------------------------------

    @staticmethod
    def _default_client() -> paho.mqtt.client.Client:
        return paho.mqtt.client.Client(paho.mqtt.client.CallbackAPIVersion.VERSION2,
                                       client_id=f"amt_dtp_{uuid.uuid4().hex}")

    def _connect(self) -> None:
        client = self._client_factory()
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        self._client = client
        client.loop_start()
        client.connect(self._host, self._port, self._keepalive)

    def _on_connect(self, client: paho.mqtt.client.Client, userdata: Any, flags: Any, reason_code: Any,
                    properties: Any = None) -> None:
        try:
            if reason_code.is_failure:
                _logger.warning(f"{self!r}: the broker refused the connection: {reason_code.getName()}")
                return
            client.subscribe(self.topic("commands"), self._qos)
            client.subscribe(self.topic("commands/+"), self._qos)
            self._publish_info()
        except Exception as ex:
            _logger.error(f"{self!r}: on_connect failed", exception=ex)

    def _on_message(self, client: paho.mqtt.client.Client, userdata: Any, message: paho.mqtt.client.MQTTMessage) -> None:
        try:
            prefix = self.topic("commands")
            if message.topic == prefix:
                self.receive(message.payload)
            elif message.topic.startswith(prefix + "/"):
                self.receive(message.payload, component=message.topic[len(prefix) + 1:])
        except Exception as ex:
            _logger.error(f"{self!r}: handling a message on {message.topic} failed", exception=ex)

    def _send(self, name: str, payload: Optional[str], retain: bool = False) -> None:
        if self._client is None:
            return
        result = self._client.publish(self.topic(name), payload, self._qos, retain)
        if result.rc != 0:
            _logger.warning(f"{self!r}: publishing to {self.topic(name)} failed ({result.rc})")

    def _publish_info(self) -> None:
        self._send("info", self.info().model_dump_json(), retain=True)

    def _publish(self, event: SegmentEvent) -> None:
        if event.event == "frame":
            self._send("frame", event.json, retain=self._retain_frames)
        elif event.event == "status":
            self._send("status", event.json, retain=True)
            self._publish_info()
        elif event.event == "config":
            self._send("config", event.json)

    def _report(self, error: CommandRejected) -> None:
        super()._report(error)
        self._send("errors", error.model_dump_json())

    def _disconnect(self) -> None:
        client, self._client = self._client, None
        if client is None:
            return
        try:
            if client.is_connected():
                for name in ("info", "status", "frame"):  # clear the retained messages: the segment is gone
                    client.publish(self.topic(name), None, self._qos, True)
                client.disconnect()
        finally:
            client.loop_stop()
