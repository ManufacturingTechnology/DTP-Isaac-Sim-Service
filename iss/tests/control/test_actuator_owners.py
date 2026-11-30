"""Actuator owners: a component hands an actuator to another system (the ROS 2 bridge's rule), and every server
refuses commands for it, early (at intake) and late (at the step), never silently."""
import requests

from amt.dtp.iss.control.component import ActuatorOwnedError
from amt.dtp.iss.control.segment.engine import SegmentEngine
from amt.dtp.iss.control.segment.server import SegmentApi

from .conftest import free_port
from .test_segment_servers import MemoryServer

import pytest


def test_component_owners(cell):
    assert cell.actuator_owners == {} and cell.actuator_owner("mill") is None
    cell.set_actuator_owner("mill", "ros2")
    assert cell.actuator_owners == {"mill": "ros2"} and cell.actuator_owner("mill") == "ros2"
    cell.set_actuator_owner("mill", None)
    assert cell.actuator_owners == {}
    with pytest.raises(KeyError, match="no actuator"):
        cell.set_actuator_owner("probe", "ros2")  # a sensor
    with pytest.raises(TypeError):
        cell.set_actuator_owner("mill", "")


def test_engine_refuses_owned_actuators_at_intake_and_at_the_step(cell):
    engine = SegmentEngine(cell, name="Mill")
    frame = {"frame_id": 1, "components": {"Mill_Cell": {"mill": {"A1": {"position": 10.0}}, "conveyor": {"velocity": 0.5}}}}
    engine.enqueue([frame])  # nobody owns anything yet: queued
    cell.set_actuator_owner("mill", "ros2")
    with pytest.raises(ActuatorOwnedError) as info:
        engine.enqueue([frame])
    assert info.value.component == "Mill_Cell" and info.value.transducer == "mill" and info.value.owner == "ros2"
    assert info.value.owned == [("Mill_Cell", "mill", "ros2")] and info.value.error_code == "ACTUATOR_OWNED"
    with pytest.raises(ActuatorOwnedError):
        engine.submit(frame)
    assert engine.enqueue([{"components": {"Mill_Cell": {"conveyor": {"velocity": 0.1}}}}]).queue_length == 2, \
        "the other actuators are still the segment's"
    # the frame queued before the ownership changed fails at its step, loudly: a typed error, a halt, a status event
    events = []
    engine.add_listener(events.append)
    response = engine.step(0.01)
    state = response.components.Mill_Cell
    assert state.status == "failed" and response.halted and engine.halted
    assert [(e.code, e.transducer) for e in state.errors] == [("ACTUATOR_OWNED", "mill")]
    assert "commanded by ros2" in state.errors[0].message
    assert cell.writes == [], "the component was not written at all"
    assert [e.event for e in events] == ["frame", "status"] and events[1].model.reason == "frame_failed"
    assert cell.a1 == 0.0 and cell.conveyor == 0.0


def test_segment_api_answers_409_and_lists_owners(cell):
    cell.set_actuator_owner("mill", "ros2")
    api = SegmentApi(cell, title="Mill", port=free_port(), host="127.0.0.1")
    api.segment.extras["ros2"] = {"namespace": "/mill"}
    api.start()
    try:
        base = f"http://127.0.0.1:{api.port}/api/segment"
        response = requests.post(f"{base}/process/write", json=[{"components": {"Mill_Cell": {"mill": {"A1": {"position": 1.0}}}}}])
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert detail["code"] == "ACTUATOR_OWNED" and detail["component"] == "Mill_Cell" and detail["owner"] == "ros2"
        assert detail["owned"] == [{"component": "Mill_Cell", "transducer": "mill", "owner": "ros2"}]
        assert requests.post(f"{base}/process/write", json=[{"components": {"Mill_Cell": {"conveyor": {"velocity": 0.5}}}}]).status_code == 200
        info = requests.get(f"{base}/info").json()
        assert info["components"][0]["owners"] == {"mill": "ros2"} and info["extras"] == {"ros2": {"namespace": "/mill"}}
        servers = requests.get(f"{base}/servers").json()
        assert servers[0]["components"][0]["owners"] == {"mill": "ros2"} and servers[0]["extras"]["ros2"]["namespace"] == "/mill"
    finally:
        api.stop()


def test_messaging_servers_reject_owned_actuators(cell):
    cell.set_actuator_owner("mill", "ros2")
    server = MemoryServer(cell, title="Mill")
    assert not server.receive({"mill": {"A1": {"position": 1.0}}}, component="Mill_Cell")
    assert server.errors[-1].code == "ACTUATOR_OWNED" and server.errors[-1].component == "Mill_Cell"
    assert server.pending_commands == {}
    assert server.receive({"conveyor": {"velocity": 0.5}}, component="Mill_Cell")
    server.step(0.01)
    assert cell.conveyor == 0.5
    assert server.info().components[0].owners == {"mill": "ros2"}
