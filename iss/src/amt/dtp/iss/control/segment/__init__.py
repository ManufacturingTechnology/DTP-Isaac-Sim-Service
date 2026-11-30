"""The segment: one synchronization domain that applies one frame of commands to every automation
component per physics step: the engine, the servers (the HTTP Segment API, and the MQTT, Kafka and Modbus
servers that carry the same frames over a messaging protocol), the client, the models, client-module generation."""
