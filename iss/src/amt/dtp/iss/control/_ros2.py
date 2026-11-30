"""Private (the leading underscore, ADR-0049): the ROS 2 bridge's plan, the pure part of the extension's `Ros2Bridge`
(`amt.dtp.ise.ros2`), kept in the lib so that plain Python tests it.

From a component's declaration the plan derives everything the bridge creates in Isaac Sim, so that the Segment API,
the messaging servers and the ROS 2 side agree on one naming: for every robot (an articulation transducer handed to
ROS 2) the controller manager's namespace, the controller's name and the joint names, or the joint-state and
joint-command topics in topics mode; for every published transducer its topic; the clock topic; and the ros2_control
parameter file, generated unless the script supplies one. An optional **topic map** overrides any derived name, so
an Isaac Sim asset can match a physical robot's topic structure exactly (the user, 2026-11-10).

Derived names, under the namespace (``/<component id, lowercase>`` by default):

| What | Derived name | Topic map key |
|---|---|---|
| the clock | ``/clock`` (global, as ROS 2 expects) | ``clock`` |
| a robot's controller manager namespace | ``<namespace>/<transducer>`` (the manager is ``…/controller_manager``) | ``<transducer>/namespace`` |
| a robot's trajectory controller | ``<transducer>_trajectory_controller`` | ``<transducer>/controller`` |
| a robot's joint names | the articulation's joint ids (USD names) | ``<transducer>/joints`` (``{usd: ros}``) |
| a robot's topics in topics mode | ``<namespace>/<transducer>/joint_states``, ``…/joint_command`` | ``<transducer>/joint_states``, ``<transducer>/joint_command`` |
| a published transducer | ``<namespace>/<transducer>/actuals`` | ``<transducer>/actuals`` |

A mapped name starting with ``/`` is absolute; any other is relative to the namespace.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Union

RobotMode = Literal["ros2_control", "topics"]
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ABSOLUTE = re.compile(r"^/[A-Za-z_][A-Za-z0-9_]*(/[A-Za-z_][A-Za-z0-9_]*)*$")


def ros_name(text: str) -> str:
    """A string as one ROS 2 name token: letters, digits and underscores, lowercase (``Mill_Cell`` -> ``mill_cell``)."""
    token = re.sub(r"[^a-z0-9_]+", "_", text.lower()).strip("_")
    if not token or token[0].isdigit():
        token = "n_" + token
    return token


def resolve(name: str, namespace: str) -> str:
    """``name`` as an absolute ROS 2 name: as is when it starts with ``/``, else under ``namespace``."""
    if not isinstance(name, str) or not name:
        raise ValueError("a ROS 2 name must be a non-empty str")
    full = name if name.startswith("/") else f"{namespace}/{name}"
    if not ABSOLUTE.match(full):
        raise ValueError(f"{full!r} is not a valid ROS 2 name (letters, digits, '_', separated by '/')")
    return full


def load_topic_map(path: Union[str, Path]) -> Dict[str, Any]:
    """A topic map from a JSON file, or a YAML file when PyYAML is importable (Isaac Sim bundles it)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as ex:
            raise ImportError(f"{path}: a YAML topic map needs PyYAML (write the map as JSON instead)") from ex
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the topic map must be a mapping of names")
    return data


@dataclass
class RobotPlan:
    """One articulation transducer handed to ROS 2."""
    transducer: str
    mode: RobotMode
    joints: List[str]                 # the articulation's joint ids (USD joint names), in the model's order
    ros_joints: Dict[str, str]        # USD joint name -> the name ROS 2 sees (the same unless mapped)
    namespace: str                    # the controller manager's namespace (ros2_control mode)
    controller: str                   # the trajectory controller's name (ros2_control mode)
    joint_states: str                 # the joint-state topic (topics mode)
    joint_command: str                # the joint-command topic (topics mode)
    controllers_yaml: str = ""        # the ros2_control parameter file (generated, or the script's)
    controllers_file: Optional[str] = None  # the script's own file, when given

    @property
    def controller_manager(self) -> str:
        return f"{self.namespace}/controller_manager"

    def document(self) -> Dict[str, Any]:
        doc: Dict[str, Any] = {"mode": self.mode, "joints": {usd: self.ros_joints[usd] for usd in self.joints}}
        if self.mode == "ros2_control":
            doc.update(namespace=self.namespace, controller_manager=self.controller_manager, controller=self.controller,
                       controllers_file=self.controllers_file or "generated",
                       follow_joint_trajectory=f"{self.namespace}/{self.controller}/follow_joint_trajectory",
                       joint_states=f"{self.namespace}/joint_states")
        else:
            doc.update(joint_states=self.joint_states, joint_command=self.joint_command)
        return doc


@dataclass
class Ros2Plan:
    namespace: str
    component: str
    robots: Dict[str, RobotPlan] = field(default_factory=dict)
    publishers: Dict[str, str] = field(default_factory=dict)  # transducer -> topic
    clock: Optional[str] = None
    update_rate: int = 60

    def document(self) -> Dict[str, Any]:
        """The plan as plain data: the info document's ``ros2`` section."""
        return {
            "namespace": self.namespace, "component": self.component, "clock": self.clock, "update_rate": self.update_rate,
            "robots": {id: robot.document() for id, robot in self.robots.items()},
            "publishers": dict(self.publishers),
        }


def controllers_yaml(robot: RobotPlan, update_rate: int) -> str:
    """The ros2_control parameter file for one robot: a controller manager with a joint-state broadcaster and one
    joint trajectory controller over the robot's joints (position commands; position and velocity states; goal
    tolerances so that a jammed move is aborted instead of reported as a success). The ``/**/`` keys match the
    manager's namespace, which a plain ``controller_manager:`` key does not (probe of 2026-10-31, the research
    repository); the format is ros2_control's
    (https://control.ros.org/jazzy/doc/getting_started/getting_started.html, the joint trajectory controller's
    parameters: https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/parameters.html)."""
    joints = [robot.ros_joints[usd] for usd in robot.joints]
    joint_list = "[" + ", ".join(joints) + "]"
    lines = [
        f"# Generated by the ISS ROS 2 bridge for '{robot.transducer}' (namespace {robot.namespace}); the joint names are",
        "# the articulation's USD joint names, mapped by the topic map if one was given.",
        "/**/controller_manager:",
        "  ros__parameters:",
        f"    update_rate: {int(update_rate)}",
        "    joint_state_broadcaster:",
        "      type: joint_state_broadcaster/JointStateBroadcaster",
        f"    {robot.controller}:",
        "      type: joint_trajectory_controller/JointTrajectoryController",
        "",
        f"/**/{robot.controller}:",
        "  ros__parameters:",
        f"    joints: {joint_list}",
        "    command_interfaces: [position]",
        "    state_interfaces: [position, velocity]",
        "    allow_nonzero_velocity_at_trajectory_end: true",
        "    constraints:",
        "      goal_time: 1.0",
        "      stopped_velocity_tolerance: 0.05",
    ]
    lines += [f"      {joint}: {{trajectory: 0.0, goal: 0.0087}}" for joint in joints]
    return "\n".join(lines) + "\n"


def build_plan(
    component: str,
    robots: Mapping[str, RobotMode],
    joints: Mapping[str, Sequence[str]],
    *,
    namespace: Optional[str] = None,
    publish: Sequence[str] = (),
    clock: bool = True,
    topics: Optional[Mapping[str, Any]] = None,
    update_rate: int = 60,
    controllers: Optional[Mapping[str, str]] = None,
) -> Ros2Plan:
    """The plan for one component.

    :param component: The component's id.
    :param robots: The articulation transducers handed to ROS 2, by id, with the mode of each.
    :param joints: Each robot's joint ids (the articulation's USD joint names), in the command model's order.
    :param namespace: The ROS 2 namespace; ``/<component id, lowercase>`` by default.
    :param publish: Transducer ids published as JSON on the generic publisher.
    :param clock: Whether to publish ``/clock``.
    :param topics: The topic map (the module docstring's keys).
    :param update_rate: The controller manager's update rate in Hz (the physics rate).
    :param controllers: A robot's own ros2_control parameter file text, by robot id, instead of the generated one.
    """
    if not isinstance(component, str) or not NAME.match(component):
        raise ValueError(f"component id {component!r} must be an identifier")
    namespace = namespace if namespace is not None else f"/{ros_name(component)}"
    if not ABSOLUTE.match(namespace):
        raise ValueError(f"namespace {namespace!r} must be an absolute ROS 2 name ('/mill_cell')")
    if not isinstance(update_rate, int) or update_rate < 1:
        raise ValueError("update_rate must be a positive int (Hz)")
    topics = dict(topics or {})
    valid_suffixes = ("namespace", "controller", "joints", "joint_states", "joint_command", "actuals")
    for key in topics:
        if key == "clock":
            continue
        head, _, suffix = str(key).partition("/")
        if suffix not in valid_suffixes or (head not in robots and head not in publish):
            raise ValueError(f"topic map: unknown key {key!r}; keys are 'clock' and '<transducer>/<"
                             f"{'|'.join(valid_suffixes)}>' for a robot or a published transducer")
    for id in publish:
        if id in robots:
            raise ValueError(f"{id!r} is a robot handed to ROS 2; its state comes from its own topics, not `publish`")

    plan = Ros2Plan(namespace=namespace, component=component, update_rate=update_rate)
    if clock:
        plan.clock = resolve(topics.get("clock", "/clock"), namespace)
    for id, mode in robots.items():
        if mode not in ("ros2_control", "topics"):
            raise ValueError(f"robot {id!r}: mode must be 'ros2_control' or 'topics', not {mode!r}")
        usd_joints = list(joints.get(id, ()))
        if not usd_joints:
            raise ValueError(f"robot {id!r}: no joints (an articulation transducer's command model names its joints)")
        mapped = topics.get(f"{id}/joints") or {}
        if not isinstance(mapped, Mapping):
            raise ValueError(f"topic map: '{id}/joints' must be a mapping of USD joint name to ROS 2 joint name")
        unknown = [j for j in mapped if j not in usd_joints]
        if unknown:
            raise ValueError(f"topic map: '{id}/joints' names joints the articulation has not: {unknown}")
        ros_joints = {usd: str(mapped.get(usd, usd)) for usd in usd_joints}
        for name in ros_joints.values():
            if not NAME.match(name):
                raise ValueError(f"robot {id!r}: joint name {name!r} is not a ROS 2 name token")
        robot_namespace = resolve(topics.get(f"{id}/namespace", id), namespace)
        controller = str(topics.get(f"{id}/controller", f"{id}_trajectory_controller"))
        if not NAME.match(controller):
            raise ValueError(f"robot {id!r}: controller name {controller!r} is not a ROS 2 name token")
        robot = RobotPlan(
            transducer=id, mode=mode, joints=usd_joints, ros_joints=ros_joints, namespace=robot_namespace,
            controller=controller,
            joint_states=resolve(topics.get(f"{id}/joint_states", f"{id}/joint_states"), namespace),
            joint_command=resolve(topics.get(f"{id}/joint_command", f"{id}/joint_command"), namespace),
        )
        if controllers and id in controllers:
            robot.controllers_yaml = controllers[id]
            robot.controllers_file = "given"
        else:
            robot.controllers_yaml = controllers_yaml(robot, update_rate)
        plan.robots[id] = robot
    for id in publish:
        plan.publishers[id] = resolve(topics.get(f"{id}/actuals", f"{id}/actuals"), namespace)
    return plan
