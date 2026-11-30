"""The transducer interfaces and the declarative layer (`amt.dtp.iss.control.transducer.declarations`) with plain
Python transducers: naming and the model prefix, dynamic models, configuration defaults, the declarations a
component subclass collects, the type and argument resolution, and the problems reported."""
import os
from typing import Optional, Type

import pytest
from pydantic import BaseModel, create_model

from amt.dtp.iss.control.component import ComponentDefinitionError
from amt.dtp.iss.control.transducer.declarations import (
    ActuatorBase,
    AssetPath,
    DeclarativeComponentBase,
    SensorBase,
    TransducerBase,
    TransducerDeclaration,
    TransducerRef,
    asset,
    ref,
    transducer,
)
from amt.dtp.iss.control.transducer.models import DistanceModel, VelocityModel


class Located(TransducerBase):
    """A transducer with a location string standing in for the prim."""

    def __init__(self, location: str = "/World/Thing", name: Optional[str] = None):
        super().__init__(name)
        self.location = location

    @property
    def default_model_prefix(self) -> str:
        return self.location.strip("/").replace("/", "_")


class Probe(Located, SensorBase[DistanceModel]):
    def __init__(self, location: str = "/World/Probe", name: Optional[str] = None, maximum_distance: float = 1.0):
        super().__init__(location, name)
        self.maximum_distance = maximum_distance

    @property
    def actual_model_type(self) -> Type[BaseModel]:
        return DistanceModel

    def sensor_read(self) -> Optional[DistanceModel]:
        return DistanceModel(distance=0.5)


class Belt(Located, ActuatorBase[VelocityModel]):
    def __init__(self, location: str = "/World/Belt", name: Optional[str] = None, feeds: Optional[Probe] = None,
                 profile: Optional[str] = None):
        super().__init__(location, name)
        self.feeds = feeds
        self.profile = profile
        self._velocity = 0.0

    @property
    def command_model_type(self) -> Type[BaseModel]:
        return self._dynamic_model("commands", lambda: create_model(f"{self.model_prefix}_Commands", __base__=VelocityModel))

    def actuator_write(self, value: VelocityModel) -> None:
        self._velocity = value.velocity

    def actuator_read(self) -> VelocityModel:
        return self.command_model_type(velocity=self._velocity)


# ---- the transducer base ---------------------------------------------------------------------------------------


def test_transducer_base_is_abstract():
    with pytest.raises(TypeError):
        TransducerBase()
    with pytest.raises(TypeError):
        SensorBase()


def test_name_and_model_prefix():
    unnamed = Probe("/World/Cell/Probe")
    assert unnamed.name is None and unnamed.model_prefix == "World_Cell_Probe"
    named = Probe(name="Probe1")
    assert named.name == "Probe1" and named.model_prefix == "Probe1"
    assert repr(named) == "Probe('Probe1')"
    with pytest.raises(ValueError, match="valid Python identifier"):
        Probe(name="Probe 1")
    with pytest.raises(ValueError):
        Probe(name=1)


def test_default_name_is_assigned_once_and_never_after_the_models_are_built():
    belt = Belt()
    belt._assign_default_name("infeed")
    assert belt.name == "infeed"
    belt._assign_default_name("outfeed")
    assert belt.name == "infeed", "an existing name stays"
    late = Belt()
    assert late.command_model_type.__name__ == "World_Belt_Commands"
    late._assign_default_name("infeed")
    assert late.name is None, "the model class names are fixed once built"
    assert late.command_model_type is late.command_model_type, "built once, cached"


def test_sensor_and_actuator_interfaces_and_schemas():
    probe = Probe()
    assert probe.actual_model_schema["title"] == "DistanceModel"
    assert probe.sensor_read().distance == 0.5
    belt = Belt(name="Belt")
    belt.actuator_write(VelocityModel(velocity=0.3))
    assert belt.actuator_read().velocity == 0.3
    assert belt.command_model_schema["title"] == "Belt_Commands"


def test_configuration_is_optional_by_default():
    belt = Belt()
    assert belt.config_model_type is None and belt.config_read() is None
    with pytest.raises(NotImplementedError, match="no configuration"):
        belt.config_write(VelocityModel(velocity=0))


# ---- the declarations ------------------------------------------------------------------------------------------


def test_transducer_ref_and_asset_produce_their_records():
    declaration = transducer("Belt", name="Infeed", description="The infeed belt", type=Belt, feeds=ref("probe"),
                             profile=asset("profiles/belt.yaml"))
    assert isinstance(declaration, TransducerDeclaration)
    assert (declaration.path, declaration.name, declaration.description, declaration.transducer_type) == \
        ("Belt", "Infeed", "The infeed belt", Belt)
    assert isinstance(declaration.kwargs["feeds"], TransducerRef) and declaration.kwargs["feeds"].attribute == "probe"
    assert isinstance(declaration.kwargs["profile"], AssetPath)
    assert declaration.kwargs["profile"].relative_path == "profiles/belt.yaml"
    assert declaration.attribute == "", "set when a component class collects it"
    assert transducer().path is None
    assert "TransducerDeclaration(" in repr(declaration)


class Cell(DeclarativeComponentBase):
    """A probe and the belt it feeds."""
    name = "Cell One"
    version = "0.2.0"

    probe: Probe = transducer("Probe", description="The part probe", maximum_distance=0.5)
    belt: Belt = transducer("Belt", name="Infeed", feeds=ref("probe"), profile=asset("profiles/belt.yaml"))


class WiderCell(Cell):
    description = "A cell with an outfeed too"
    outfeed = transducer("Outfeed", type=Belt)
    belt: Belt = transducer("Belt2")  # overrides the base's


def test_a_subclass_collects_its_declarations_in_order_with_the_metadata():
    declarations = Cell.declarations()
    assert list(declarations) == ["probe", "belt"]
    assert declarations["probe"].attribute == "probe" and declarations["belt"].path == "Belt"
    assert Cell._declared_name == "Cell One" and Cell._declared_version == "0.2.0"
    assert Cell._declared_description == "A probe and the belt it feeds."
    assert "name" not in Cell.__dict__, "the class attribute would shadow the property"
    assert Cell.declaring_file() == os.path.abspath(__file__)


def test_a_subclass_of_a_declarative_class_inherits_adds_and_overrides():
    declarations = WiderCell.declarations()
    assert list(declarations) == ["probe", "belt", "outfeed"]
    assert declarations["belt"].path == "Belt2"
    assert WiderCell._declared_description == "A cell with an outfeed too", "an explicit description beats the docstring"
    assert WiderCell._declared_name == "Cell One", "inherited"
    assert Cell.declarations()["belt"].path == "Belt", "the base is untouched"


def test_declared_transducer_types_come_from_the_annotation_or_type():
    types_, problems = WiderCell.declared_transducer_types()
    assert problems == []
    assert types_ == {"probe": Probe, "belt": Belt, "outfeed": Belt}


class Broken(DeclarativeComponentBase):
    unannotated = transducer("A")
    wrong: str = transducer("B")
    json: Probe = transducer("C")  # not a valid id: it shadows a BaseModel attribute
    fine: Probe = transducer("D")


def test_problems_are_collected_not_raised():
    types_, problems = Broken.declared_transducer_types()
    assert types_ == {"json": Probe, "fine": Probe}, "a bad id is a problem, but its class still resolves"
    assert len(problems) == 3, problems
    assert any("Broken.unannotated: can't tell which transducer class" in p for p in problems)
    assert any("Broken.wrong: can't tell which transducer class" in p and "<class 'str'>" in p for p in problems)
    assert any(p.startswith("Broken.json:") and "Fix: rename the attribute" in p for p in problems)


def test_declared_arguments_resolve_refs_and_assets():
    probe = Probe()
    kwargs = Cell.declared_arguments("Cell", Cell.declarations()["belt"], {"probe": probe})
    assert kwargs["feeds"] is probe
    assert kwargs["profile"] == os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles/belt.yaml")
    assert Cell.declared_arguments("Cell", Cell.declarations()["probe"], {}) == {"maximum_distance": 0.5}


def test_a_ref_to_a_later_or_unknown_transducer_is_a_definition_error():
    with pytest.raises(ComponentDefinitionError, match=r"Cell.belt: ref\('probe'\) must name a transducer declared before 'belt'"):
        Cell.declared_arguments("Cell", Cell.declarations()["belt"], {})


def test_assets_are_relative_to_the_working_directory_without_a_declaring_file(monkeypatch, tmp_path):
    monkeypatch.setattr(Cell, "_declaring_file", None)
    monkeypatch.chdir(tmp_path)
    kwargs = Cell.declared_arguments("Cell", Cell.declarations()["belt"], {"probe": Probe()})
    assert kwargs["profile"] == os.path.join(str(tmp_path), "profiles/belt.yaml")


def test_a_class_defined_without_a_module_file_finds_it_through_the_frames():
    source = "class Dynamic(DeclarativeComponentBase):\n    probe: Probe = transducer('P')\n"
    namespace = {"DeclarativeComponentBase": DeclarativeComponentBase, "Probe": Probe, "transducer": transducer,
                 "__name__": "dynamic_script", "__file__": "/testbed/dynamic_script.py"}
    exec(compile(source, "/testbed/dynamic_script.py", "exec"), namespace)
    assert namespace["Dynamic"].declaring_file() == "/testbed/dynamic_script.py"
