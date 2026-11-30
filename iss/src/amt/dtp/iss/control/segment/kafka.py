"""The Kafka segment server: a segment's frames on a Kafka cluster (`kafka-python`, the lib's ``kafka`` extra; pure
Python, Apache-2.0).

Topics under a prefix (``<prefix>`` defaults to the title as a topic segment):

| Topic | Direction | Payload |
|---|---|---|
| ``<prefix>.info`` | produced on connect and after every status change | `SegmentServerInfo` |
| ``<prefix>.frame`` | produced (every `publish_every`-th step) | the response frame (the Segment API's ``frame`` event) |
| ``<prefix>.status`` | produced | the status event |
| ``<prefix>.config`` | produced | the configuration event |
| ``<prefix>.errors`` | produced | `CommandRejected`: a command that was not taken |
| ``<prefix>.commands`` | consumed | a whole command frame (no key), or one component's commands (the key is the component id) |

Commands follow the server's mode (latest by default, or queue). Kafka is the platform's event and telemetry
backbone rather than a control link: its producers batch and its consumers poll, so a command reaches the engine a
poll interval late, and a topic replays (a consumer that starts at the earliest offset sees every past frame the
retention keeps). Topics are created by the cluster's policy or by an administrator; the server does not create them.
"""
import re
from typing import Any, Callable, Dict, Optional

from ...logging import _logger
from .engine import SegmentEvent
from .servers import CommandRejected, MessagingSegmentServer

ProducerFactory = Callable[[], Any]
ConsumerFactory = Callable[[str], Any]


def topic_segment(text: str) -> str:
    """A string as a Kafka topic segment: lowercase, runs of other characters as ``-``."""
    segment = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not segment:
        raise ValueError(f"{text!r} leaves nothing to make a topic from")
    return segment


class KafkaSegmentServer(MessagingSegmentServer):
    """A segment over Kafka. ``KafkaSegmentServer(cell, bootstrap_servers="kafka.local:9092")``, then `start`,
    `step`, `stop`.

    :param bootstrap_servers: The cluster, as `kafka-python` takes it (a string or a list).
    :param topic_prefix: The topics' prefix; defaults to the title as a topic segment.
    :param group_id: The consumer group of the commands consumer; defaults to one per segment instance, so every
        server instance reads every command.
    :param producer_factory, consumer_factory: Make the producer and the commands consumer (tests pass fakes);
        the defaults build `kafka.KafkaProducer` and `kafka.KafkaConsumer` on the commands topic, reading from the
        latest offset.
    """

    protocol = "kafka"
    _replay = True

    def __init__(self, components: Any, bootstrap_servers: Any = "127.0.0.1:9092", topic_prefix: Optional[str] = None,
                 group_id: Optional[str] = None, producer_factory: Optional[ProducerFactory] = None,
                 consumer_factory: Optional[ConsumerFactory] = None, **kwargs: Any):
        super().__init__(components, **kwargs)
        if topic_prefix is None:
            topic_prefix = topic_segment(self.title)
        if not isinstance(topic_prefix, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", topic_prefix):
            raise ValueError("topic_prefix must be a Kafka topic segment (letters, digits, '.', '_', '-')")
        self._servers = bootstrap_servers
        self._prefix = topic_prefix
        self._group_id = group_id or f"{topic_prefix}-{self.segment.instance_id}"
        self._producer_factory = producer_factory or self._default_producer
        self._consumer_factory = consumer_factory or self._default_consumer
        self._producer: Any = None
        self._consumer: Any = None

    @property
    def topic_prefix(self) -> str:
        return self._prefix

    def topic(self, name: str) -> str:
        return f"{self._prefix}.{name}"

    def _addresses(self) -> Dict[str, Any]:
        return {
            "bootstrap_servers": self._servers, "group_id": self._group_id,
            "info": self.topic("info"), "frame": self.topic("frame"), "status": self.topic("status"),
            "config": self.topic("config"), "errors": self.topic("errors"), "commands": self.topic("commands"),
            "component_commands": {id: {"topic": self.topic("commands"), "key": id} for id in self.components},
        }

    # ---- kafka-python ------------------------------------------------------------------------------

    def _default_producer(self) -> Any:
        from kafka import KafkaProducer  # the `kafka` extra

        return KafkaProducer(bootstrap_servers=self._servers, acks=1, linger_ms=0)

    def _default_consumer(self, topic: str) -> Any:
        from kafka import KafkaConsumer  # the `kafka` extra

        return KafkaConsumer(topic, bootstrap_servers=self._servers, group_id=self._group_id,
                             auto_offset_reset="latest", enable_auto_commit=True)

    def _connect(self) -> None:
        self._producer = self._producer_factory()
        self._consumer = self._consumer_factory(self.topic("commands"))
        self._publish_info()

    def _send(self, name: str, payload: str) -> None:
        if self._producer is None:
            return
        self._producer.send(self.topic(name), value=payload.encode("utf-8"))

    def _publish_info(self) -> None:
        self._send("info", self.info().model_dump_json())

    def _publish(self, event: SegmentEvent) -> None:
        if event.event == "frame":
            self._send("frame", event.json)
        elif event.event == "status":
            self._send("status", event.json)
            self._publish_info()
        elif event.event == "config":
            self._send("config", event.json)

    def _report(self, error: CommandRejected) -> None:
        super()._report(error)
        self._send("errors", error.model_dump_json())

    def _poll(self) -> None:
        if self._consumer is None:
            return
        batches = self._consumer.poll(timeout_ms=int(self._poll_interval * 1000))
        for records in batches.values():
            for record in records:
                key = record.key.decode("utf-8") if isinstance(record.key, (bytes, bytearray)) else record.key
                self.receive(record.value, component=key or None)

    def _disconnect(self) -> None:
        producer, self._producer = self._producer, None
        consumer, self._consumer = self._consumer, None
        if producer is not None:
            try:
                producer.flush(timeout=5)
            except Exception as ex:
                _logger.warning(f"{self!r}: flushing the producer failed: {ex}")
            producer.close()
        if consumer is not None:
            consumer.close()
