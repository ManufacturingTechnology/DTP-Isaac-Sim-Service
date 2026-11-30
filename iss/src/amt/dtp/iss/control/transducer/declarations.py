"""The transducer interfaces and the declarative layer of automation components, without a stage.

- `TransducerBase`: a name, the dynamically built model classes, and the optional configuration of a sensor or
  actuator; `SensorBase` and `ActuatorBase` add the actual and command models and their reads and writes. The
  extension's `Transducer` adds the prim; its `Sensor` and `Actuator` are `Transducer` plus the base here.
- `transducer()`, `ref()`, `asset()`: what a behavior script author writes in the body of a component subclass,
  and the records they produce.
- `DeclarativeComponentBase`: collects those declarations (and the `name`, `description`, `version` class
  attributes and the docstring) when a subclass is defined, resolves the transducer classes from the annotations
  and the constructor arguments from `ref()` / `asset()`. The extension's `AutomationComponent` builds on it: it
  resolves the prim paths and constructs the transducers.

Moved from the extension's `transducer/core.py` on 2026-11-10 (the lib/extension refactor).
"""
import inspect
import os
import typing
from abc import ABC, abstractmethod
from typing import Any, Callable, ClassVar, Dict, Generic, List, Mapping, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel

from amt.dtp.iss.control.component import AutomationComponentBase, ComponentDefinitionError, id_problem

T = TypeVar("T", bound=BaseModel)


class TransducerBase(ABC):
    """Base of sensors and actuators: an optional name, the model classes built on first use, and an optional
    configuration.

    The name is the prefix of the transducer's dynamically created model classes (e.g. an ArticulationTransducer
    named ``Mill`` has a command model ``Mill_Commands``). Without a name, the prefix is :attr:`default_model_prefix`
    (the extension derives it from the prim path); an automation component names an unnamed transducer after its id.
    """

    def __init__(self, name: Optional[str] = None):
        if name is not None:
            if not isinstance(name, str) or not name.isidentifier():
                raise ValueError(
                    f"name {name!r} must be a valid Python identifier (letters, digits, and '_'), because it "
                    f"prefixes model class names"
                )
        self._name: Optional[str] = name
        self._dynamic_models: Dict[str, Type[BaseModel]] = {}

    @property
    def name(self) -> Optional[str]:
        return self._name

    @property
    def model_prefix(self) -> str:
        """Prefix of this transducer's dynamically created model class names: its name, or
        :attr:`default_model_prefix`."""
        return self._name if self._name is not None else self.default_model_prefix

    @property
    @abstractmethod
    def default_model_prefix(self) -> str:
        """The model prefix of an unnamed transducer (the extension: the prim path converted to an id,
        ``/World/Mill`` -> ``World_Mill``)."""
        raise NotImplementedError()

    # ---- configuration (acyclic, optional) ---------------------------------------------------

    @property
    def config_model_type(self) -> Optional[Type[BaseModel]]:
        """The model of this transducer's configuration, or None (the default) if it has none.

        Configuration is acyclic: parameters read and changed on request (e.g. drive gains or a
        tool offset) rather than once per simulation step like actual values and commands. Override to return a
        model class. Return the same class every time: the schema is fixed for the transducer's lifetime, only the
        values change (build a dynamic model with ``_dynamic_model("config", build)``). To allow partial writes,
        give its fields a default of None and apply only ``value.model_fields_set`` in :meth:`config_write`.
        """
        return None

    def config_read(self) -> Optional[BaseModel]:
        """The current configuration, an instance of :attr:`config_model_type` (None if it has none)."""
        return None

    def config_write(self, value: BaseModel) -> None:
        """Apply a configuration, an instance of :attr:`config_model_type`. Raise (e.g. ValueError)
        if it can't be applied."""
        raise NotImplementedError(f"{self!r} has no configuration")

    def _assign_default_name(self, name: str) -> None:
        """Name the transducer, unless it already has a name or has already built (and so
        named) its dynamic models."""
        if self._name is None and not self._dynamic_models:
            self._name = name

    def _dynamic_model(self, key: str, build: Callable[[], Type[BaseModel]]) -> Type[BaseModel]:
        """A dynamically created model type, built on first use and cached. Building lazily lets
        an automation component name the transducer before the model class names are fixed."""
        model = self._dynamic_models.get(key)
        if model is None:
            model = build()
            self._dynamic_models[key] = model
        return model

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.model_prefix!r})"


# --8<-- [start:Sensor]
class SensorBase(TransducerBase, Generic[T]):

    @property
    def actual_model_schema(self) -> Dict[str, Any]:
        return self.actual_model_type.model_json_schema()

    @property
    @abstractmethod
    def actual_model_type(self) -> Type[BaseModel]:
        """The model of the values this sensor measures."""
        raise NotImplementedError()

    @abstractmethod
    def sensor_read(self) -> Optional[T]:
        """Read the actual values (None when no sample is available this step)."""
        raise NotImplementedError()
# --8<-- [end:Sensor]


# --8<-- [start:Actuator]
class ActuatorBase(TransducerBase, Generic[T]):

    @property
    def command_model_schema(self) -> Dict[str, Any]:
        return self.command_model_type.model_json_schema()

    @property
    @abstractmethod
    def command_model_type(self) -> Type[BaseModel]:
        """The model of the commands this actuator accepts."""
        raise NotImplementedError()

    @abstractmethod
    def actuator_write(self, value: T) -> None:
        """Apply a command (its targets)."""
        raise NotImplementedError()

    @abstractmethod
    def actuator_read(self) -> T:
        """Read back the targets in effect."""
        raise NotImplementedError()
# --8<-- [end:Actuator]


class TransducerDeclaration:
    """A transducer declared in the body of a component subclass (see :func:`transducer`)."""

    def __init__(self, path: Optional[str], name: Optional[str], description: Optional[str],
                 transducer_type: Optional[type], kwargs: Dict[str, Any]):
        self.path = path
        self.name = name
        self.description = description
        self.transducer_type = transducer_type
        self.kwargs = kwargs
        self.attribute: str = ""

    def __repr__(self) -> str:
        return (f"TransducerDeclaration(attribute={self.attribute!r}, path={self.path!r}, name={self.name!r}, "
                f"type={self.transducer_type!r})")


class TransducerRef:
    """A constructor argument that is another transducer of the component (see :func:`ref`)."""

    def __init__(self, attribute: str):
        self.attribute = attribute


class AssetPath:
    """A constructor argument that is a file next to the component's module (see :func:`asset`)."""

    def __init__(self, relative_path: str):
        self.relative_path = relative_path


def transducer(
    path: Optional[str] = None,
    *,
    name: Optional[str] = None,
    description: Optional[str] = None,
    type: Optional[type] = None,
    **kwargs: Any,
) -> Any:
    """Declare a transducer in the body of an ``AutomationComponent`` subclass. The attribute name
    is the transducer's id, and the attribute's annotation is its class::

        class MillCell(AutomationComponent):
            mill: ArticulationTransducer = transducer("Mill", name="Mill")
            probe: DistanceSensor = transducer("/World/Shared/Probe", maximum_distance=0.5)

    :param path: The prim path. A path starting with '/' is absolute; any other path is relative
        to the component's ``prim`` (``..`` is allowed, and ``.`` is the prim itself). None for transducers that
        aren't constructed from a prim (e.g. a ToolChanger, which is constructed from its robot).
    :param name: The transducer's name (the prefix of its model class names); defaults to the id.
    :param description: Shown in the API docs for this transducer's field.
    :param type: The transducer class, if the attribute has no annotation.
    :param kwargs: Other constructor arguments. Use :func:`ref` to pass another transducer of
        the component, and :func:`asset` for a file next to the component's module.
    """
    return TransducerDeclaration(path, name, description, type, kwargs)


def ref(attribute: str) -> Any:
    """Pass another transducer of the same component (declared earlier) as a constructor argument."""
    return TransducerRef(attribute)


def asset(relative_path: str) -> Any:
    """Pass a file path relative to the module that defines the component subclass."""
    return AssetPath(relative_path)


class DeclarativeComponentBase(AutomationComponentBase):
    """An automation component whose subclasses may declare their transducers in the class body with
    :func:`transducer`, and their ``name``, ``description`` (or the docstring) and ``version`` as class attributes.

    Defining a subclass collects the declarations (inherited ones included; a subclass may add to or override its
    base's) and remembers the defining file, which :func:`asset` paths are relative to. The subclass that constructs
    the transducers (the extension's ``AutomationComponent``) resolves the paths; the type and argument resolution
    is here.
    """

    _declared_name: ClassVar[Optional[str]] = None
    _declared_description: ClassVar[Optional[str]] = None
    _declared_version: ClassVar[Optional[str]] = None
    _declarations: ClassVar[Dict[str, TransducerDeclaration]] = {}
    _declaring_file: ClassVar[Optional[str]] = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # name/description/version class attributes would shadow the properties of the same
        # names; move them aside.
        for key in ("name", "description", "version"):
            value = cls.__dict__.get(key)
            if isinstance(value, str):
                setattr(cls, f"_declared_{key}", value)
                delattr(cls, key)
        doc = cls.__dict__.get("__doc__")
        if doc and cls.__dict__.get("_declared_description") is None:
            cls._declared_description = inspect.cleandoc(doc)

        declarations = dict(cls._declarations)
        for attribute, value in list(cls.__dict__.items()):
            if isinstance(value, TransducerDeclaration):
                value.attribute = attribute
                declarations[attribute] = value
        cls._declarations = declarations
        cls._declaring_file = cls._find_declaring_file()

    @classmethod
    def declarations(cls) -> Mapping[str, TransducerDeclaration]:
        """The declared transducers by attribute (id), in declaration order, inherited ones first."""
        return dict(cls._declarations)

    @classmethod
    def declaring_file(cls) -> Optional[str]:
        """The file of the module that defines this class (what :func:`asset` paths are relative to), or None."""
        return cls._declaring_file

    @classmethod
    def declared_transducer_types(cls) -> Tuple[Dict[str, type], List[str]]:
        """The transducer class of every declaration, from ``type=`` or the attribute's annotation, and the
        problems found: an attribute that is not a valid id, or whose class can't be told (no annotation, or not a
        sensor or actuator class)."""
        try:
            hints = typing.get_type_hints(cls)
        except Exception:
            hints = {}
        types_: Dict[str, type] = {}
        problems: List[str] = []
        for attribute, declaration in cls._declarations.items():
            label = f"{cls.__name__}.{attribute}"
            problem = id_problem(attribute)
            if problem is not None:
                problems.append(f"{label}: {problem}.\nFix: rename the attribute.")
            transducer_type = declaration.transducer_type or hints.get(attribute)
            if not (isinstance(transducer_type, type) and issubclass(transducer_type, (SensorBase, ActuatorBase))):
                problems.append(
                    f"{label}: can't tell which transducer class to construct (the annotation is "
                    f"{transducer_type!r}).\nFix: annotate the attribute with the transducer class, e.g. "
                    f"'{attribute}: DistanceSensor = transducer(...)', or pass type=..."
                )
            else:
                types_[attribute] = transducer_type
        return types_, problems

    @classmethod
    def declared_arguments(cls, subject: str, declaration: TransducerDeclaration,
                           built: Mapping[str, TransducerBase]) -> Dict[str, Any]:
        """The constructor keyword arguments of a declaration with :func:`ref` and :func:`asset` resolved:
        ``built`` holds the transducers constructed so far, by attribute (a ref must name one of them), and asset
        paths are joined to the declaring file's folder (the working directory when it is unknown)."""
        base_dir = os.path.dirname(cls._declaring_file) if cls._declaring_file else os.getcwd()
        label = f"{cls.__name__}.{declaration.attribute}"
        kwargs: Dict[str, Any] = {}
        for key, value in declaration.kwargs.items():
            if isinstance(value, TransducerRef):
                if value.attribute not in built:
                    raise ComponentDefinitionError(subject, [
                        f"{label}: ref({value.attribute!r}) must name a transducer declared before "
                        f"'{declaration.attribute}'."
                    ])
                value = built[value.attribute]
            elif isinstance(value, AssetPath):
                value = os.path.join(base_dir, value.relative_path)
            kwargs[key] = value
        return kwargs

    @classmethod
    def _find_declaring_file(cls) -> Optional[str]:
        """The file of the module that defines this class (for :func:`asset` paths)."""
        try:
            return inspect.getfile(cls)
        except (TypeError, OSError):
            pass
        # Behavior scripts may be loaded without registering their module in sys.modules; find the
        # module's globals among the frames that are creating this class.
        frame = inspect.currentframe()
        while frame is not None:
            if frame.f_globals.get("__name__") == cls.__module__ and frame.f_globals.get("__file__"):
                return frame.f_globals["__file__"]
            frame = frame.f_back
        return None
