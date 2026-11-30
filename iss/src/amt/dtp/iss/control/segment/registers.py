"""The Modbus register map of a segment, generated from the component models, and the encoders between values and
16-bit registers. Pure Python; `modbus.py` (`ModbusSegmentServer`) serves the map with pymodbus.

Four tables, as Modbus has them (the function codes a client uses in brackets):

| Table | Holds | Address 0-9 (the header) | From address 10 |
|---|---|---|---|
| input registers [4] | actuals, read-only | sequence (uint32 @0), steps (uint32 @2), physics time (float32 @4), state (uint16 @6: 0 running, 1 paused, 2 halted), config revision (uint16 @7) | every component's numeric actuals |
| holding registers [3, 6, 16] | commands | control word (uint16 @0: bit 0 resume, bit 1 clear; the transport clears it) | every component's numeric commands |
| discrete inputs [2] | boolean actuals | halted @0 | every component's boolean actuals |
| coils [1, 5, 15] | boolean commands | — | every component's boolean commands |

Each transducer's fields are contiguous, in model order, nested models flattened with dotted paths
(``mill.A1.position``). Encodings: ``float32`` (2 registers, IEEE 754, high word first), ``int32`` (2 registers,
two's complement, high word first), ``uint16`` for a ``Literal`` of strings (the index of the choice), ``bool`` (one
coil or discrete input), and fixed-length tuples of floats as that many ``float32``. A field of another type is
listed in `RegisterMap.unmapped` and left out. A client writes a whole transducer's commands by writing any of its
registers: the transport reads the transducer's block, builds its command model, and queues it (latest value wins).
"""
import struct
import typing
from dataclasses import dataclass, field
from html import escape
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple, Type, Union, get_args, get_origin

from pydantic import BaseModel

from ..component import AutomationComponentBase

Table = Literal["input", "holding", "discrete", "coil"]
Encoding = Literal["float32", "int32", "uint16", "bool"]

HEADER_SIZE = 10
HEADER_SEQUENCE = 0
HEADER_STEPS = 2
HEADER_PHYSICS_TIME = 4
HEADER_STATE = 6
HEADER_CONFIG_REVISION = 7
CONTROL_WORD = 0
CONTROL_RESUME = 1
CONTROL_CLEAR = 2
DISCRETE_HALTED = 0


@dataclass(frozen=True)
class RegisterEntry:
    """One field of one transducer in one table."""
    component: str
    transducer: str
    path: Tuple[str, ...]        # the field path inside the transducer's model ("A1", "position")
    table: Table
    address: int
    count: int                   # registers (or coils) used
    encoding: Encoding
    choices: Tuple[str, ...] = ()  # for uint16-encoded Literal strings: the choice at each index

    @property
    def name(self) -> str:
        return ".".join((self.component, self.transducer) + self.path)


@dataclass
class RegisterMap:
    entries: List[RegisterEntry] = field(default_factory=list)
    unmapped: List[str] = field(default_factory=list)  # fields no encoding covers (dotted names)
    sizes: Dict[str, int] = field(default_factory=lambda: {"input": HEADER_SIZE, "holding": HEADER_SIZE,
                                                           "discrete": HEADER_SIZE, "coil": HEADER_SIZE})

    def by_transducer(self, component: str, transducer: str, table: Optional[Table] = None) -> List[RegisterEntry]:
        return [e for e in self.entries if e.component == component and e.transducer == transducer
                and (table is None or e.table == table)]

    def commands(self) -> List[RegisterEntry]:
        return [e for e in self.entries if e.table in ("holding", "coil")]

    def actuals(self) -> List[RegisterEntry]:
        return [e for e in self.entries if e.table in ("input", "discrete")]

    def find(self, table: Table, address: int) -> Optional[RegisterEntry]:
        """The entry that covers ``address`` in ``table``."""
        for e in self.entries:
            if e.table == table and e.address <= address < e.address + e.count:
                return e
        return None

    def markdown(self, title: str = "Modbus register map") -> str:
        """The map as a Markdown page: the header, then one table per Modbus table, for an asset's folder or a
        PLC programmer (the same content as `document`, for people)."""
        lines = [f"# {title}", "",
                 "Addresses are zero-based, as in Modbus requests. A `float32` or `int32` occupies two registers, "
                 "high word first; a `uint16` with choices holds the index of the choice; a `bool` is one coil or "
                 "discrete input. Writing any register of a transducer's command block applies the whole block on "
                 "the next simulation step (latest value wins).", "",
                 "## Header", "",
                 "| Table | Address | Encoding | Meaning |", "|---|---|---|---|",
                 f"| input registers | {HEADER_SEQUENCE} | uint32 | sequence of the latest frame |",
                 f"| input registers | {HEADER_STEPS} | uint32 | simulation steps since the segment was created |",
                 f"| input registers | {HEADER_PHYSICS_TIME} | float32 | physics time of the latest frame (s) |",
                 f"| input registers | {HEADER_STATE} | uint16 | 0 running, 1 paused, 2 halted |",
                 f"| input registers | {HEADER_CONFIG_REVISION} | uint16 | configuration revision |",
                 f"| discrete inputs | {DISCRETE_HALTED} | bool | halted |",
                 f"| holding registers | {CONTROL_WORD} | uint16 | control word: bit 0 resume, bit 1 clear (cleared by the transport) |",
                 ""]
        titles = {"input": "Input registers (actuals, read with function code 4)",
                  "holding": "Holding registers (commands, read 3, write 6 or 16)",
                  "discrete": "Discrete inputs (boolean actuals, read with 2)",
                  "coil": "Coils (boolean commands, read 1, write 5 or 15)"}
        for table in ("input", "holding", "discrete", "coil"):
            entries = [e for e in self.entries if e.table == table]
            if not entries:
                continue
            lines += [f"## {titles[table]}", "", "| Address | Count | Encoding | Field | Choices |", "|---|---|---|---|---|"]
            lines += [f"| {e.address} | {e.count} | {e.encoding} | `{e.name}` | {', '.join(e.choices) if e.choices else ''} |"
                      for e in entries]
            lines.append("")
        if self.unmapped:
            lines += ["## Not mapped", "", "Fields no encoding covers (use the Segment API or another transport for them):", ""]
            lines += [f"- `{name}`" for name in self.unmapped]
            lines.append("")
        return "\n".join(lines)

    def html(self) -> str:
        """The map as an HTML fragment (the same content as `markdown`), for the info server's page."""
        def table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
            head = "".join(f"<th>{h}</th>" for h in headers)
            body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
            return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

        parts = [
            "<p>Addresses are zero-based, as in Modbus requests. A <code>float32</code> or <code>int32</code> occupies two "
            "registers, high word first; a <code>uint16</code> with choices holds the index of the choice; a <code>bool</code> "
            "is one coil or discrete input. Writing any register of a transducer's command block applies the whole block "
            "on the next simulation step (latest value wins).</p>",
            "<h2>Header</h2>",
            table(("Table", "Address", "Encoding", "Meaning"), [
                ("input registers", HEADER_SEQUENCE, "uint32", "sequence of the latest frame"),
                ("input registers", HEADER_STEPS, "uint32", "simulation steps since the segment was created"),
                ("input registers", HEADER_PHYSICS_TIME, "float32", "physics time of the latest frame (s)"),
                ("input registers", HEADER_STATE, "uint16", "0 running, 1 paused, 2 halted"),
                ("input registers", HEADER_CONFIG_REVISION, "uint16", "configuration revision"),
                ("discrete inputs", DISCRETE_HALTED, "bool", "halted"),
                ("holding registers", CONTROL_WORD, "uint16", "control word: bit 0 resume, bit 1 clear (cleared by the server)"),
            ]),
        ]
        titles = {"input": "Input registers (actuals, read with function code 4)",
                  "holding": "Holding registers (commands, read 3, write 6 or 16)",
                  "discrete": "Discrete inputs (boolean actuals, read with 2)",
                  "coil": "Coils (boolean commands, read 1, write 5 or 15)"}
        for kind in ("input", "holding", "discrete", "coil"):
            entries = [e for e in self.entries if e.table == kind]
            if not entries:
                continue
            parts.append(f"<h2>{titles[kind]}</h2>")
            parts.append(table(("Address", "Count", "Encoding", "Field", "Choices"),
                               [(e.address, e.count, e.encoding, e.name, ", ".join(e.choices)) for e in entries]))
        if self.unmapped:
            parts.append("<h2>Not mapped</h2><p>Fields no encoding covers (use the Segment API or another server for them):</p><ul>"
                         + "".join(f"<li><code>{escape(n)}</code></li>" for n in self.unmapped) + "</ul>")
        return "\n".join(parts)

    def document(self) -> Dict[str, Any]:
        """The map as plain data (the info document, a PLC configuration's source)."""
        return {
            "header": {
                "input": {"sequence": [HEADER_SEQUENCE, "uint32"], "steps": [HEADER_STEPS, "uint32"],
                          "physics_timestamp": [HEADER_PHYSICS_TIME, "float32"], "state": [HEADER_STATE, "uint16"],
                          "config_revision": [HEADER_CONFIG_REVISION, "uint16"]},
                "holding": {"control": [CONTROL_WORD, "uint16: bit 0 resume, bit 1 clear"]},
                "discrete": {"halted": [DISCRETE_HALTED, "bool"]},
            },
            "sizes": dict(self.sizes),
            "entries": [
                {"name": e.name, "table": e.table, "address": e.address, "count": e.count, "encoding": e.encoding,
                 **({"choices": list(e.choices)} if e.choices else {})}
                for e in self.entries
            ],
            "unmapped": list(self.unmapped),
        }


# ---- building the map --------------------------------------------------------------------------------

def _unwrap_optional(annotation: Any) -> Any:
    if get_origin(annotation) is Union:
        args = [a for a in get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return args[0]
    return annotation


def _leaf_encoding(annotation: Any) -> Optional[Tuple[Encoding, int, Tuple[str, ...]]]:
    """(encoding, count, choices) for a scalar field annotation, or None when no encoding covers it."""
    annotation = _unwrap_optional(annotation)
    if annotation is bool:
        return "bool", 1, ()
    if annotation is float:
        return "float32", 2, ()
    if annotation is int:
        return "int32", 2, ()
    if get_origin(annotation) is Literal:
        choices = get_args(annotation)
        if choices and all(isinstance(c, str) for c in choices):
            return "uint16", 1, tuple(choices)
    return None


def _tuple_length(annotation: Any) -> Optional[int]:
    """The length of a fixed-length tuple of floats or ints (``Tuple[float, float, float]``), else None."""
    annotation = _unwrap_optional(annotation)
    if get_origin(annotation) in (tuple, typing.Tuple):
        args = get_args(annotation)
        if args and Ellipsis not in args and all(a in (float, int) for a in args):
            return len(args)
    return None


def _walk(model: Type[BaseModel], prefix: Tuple[str, ...]) -> List[Tuple[Tuple[str, ...], Any]]:
    """Every scalar or fixed-tuple field of ``model``, nested models flattened, in model order."""
    leaves: List[Tuple[Tuple[str, ...], Any]] = []
    for name, info in model.model_fields.items():
        annotation = _unwrap_optional(info.annotation)
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            leaves += _walk(annotation, prefix + (name,))
        else:
            leaves.append((prefix + (name,), info.annotation))
    return leaves


def build_register_map(components: Mapping[str, AutomationComponentBase]) -> RegisterMap:
    """Allocate every component's actuals (input registers, discrete inputs) and commands (holding registers, coils)
    after the headers, each transducer's fields contiguous."""
    map_ = RegisterMap()

    def allocate(component: str, transducer: str, model: Type[BaseModel], numeric: Table, boolean: Table) -> None:
        for path, annotation in _walk(model, ()):
            leaf = _leaf_encoding(annotation)
            length = _tuple_length(annotation)
            if leaf is None and length is None:
                map_.unmapped.append(".".join((component, transducer) + path))
                continue
            if leaf is not None:
                encoding, count, choices = leaf
                table = boolean if encoding == "bool" else numeric
                map_.entries.append(RegisterEntry(component, transducer, path, table, map_.sizes[table], count,
                                                  encoding, choices))
                map_.sizes[table] += count
            else:
                for i in range(length or 0):
                    map_.entries.append(RegisterEntry(component, transducer, path + (str(i),), numeric,
                                                      map_.sizes[numeric], 2, "float32"))
                    map_.sizes[numeric] += 2

    for id, c in components.items():
        for transducer, info in c.actual_model.model_fields.items():
            allocate(id, transducer, _unwrap_optional(info.annotation), "input", "discrete")
        for transducer, info in c.command_model.model_fields.items():
            allocate(id, transducer, _unwrap_optional(info.annotation), "holding", "coil")
    return map_


# ---- encoding ------------------------------------------------------------------------------------------

def encode(entry: RegisterEntry, value: Any) -> List[int]:
    """The registers (or the one coil, as 0/1) that hold ``value`` for ``entry``."""
    if entry.encoding == "bool":
        return [1 if value else 0]
    if entry.encoding == "float32":
        high, low = struct.unpack(">HH", struct.pack(">f", float(value)))
        return [high, low]
    if entry.encoding == "int32":
        high, low = struct.unpack(">HH", struct.pack(">i", int(value)))
        return [high, low]
    if entry.encoding == "uint16":
        if entry.choices:
            if value not in entry.choices:
                raise ValueError(f"{entry.name}: {value!r} is not one of {entry.choices}")
            return [entry.choices.index(value)]
        return [int(value) & 0xFFFF]
    raise ValueError(f"{entry.name}: unknown encoding {entry.encoding}")


def decode(entry: RegisterEntry, registers: Sequence[int]) -> Any:
    """The value ``entry``'s registers hold (``registers`` is the slice at its address)."""
    if entry.encoding == "bool":
        return bool(registers[0])
    if entry.encoding == "float32":
        return struct.unpack(">f", struct.pack(">HH", registers[0] & 0xFFFF, registers[1] & 0xFFFF))[0]
    if entry.encoding == "int32":
        return struct.unpack(">i", struct.pack(">HH", registers[0] & 0xFFFF, registers[1] & 0xFFFF))[0]
    if entry.encoding == "uint16":
        index = registers[0] & 0xFFFF
        if entry.choices:
            if index >= len(entry.choices):
                raise ValueError(f"{entry.name}: {index} is not an index of {entry.choices}")
            return entry.choices[index]
        return index
    raise ValueError(f"{entry.name}: unknown encoding {entry.encoding}")


def uint32_words(value: int) -> List[int]:
    return [(int(value) >> 16) & 0xFFFF, int(value) & 0xFFFF]


def float32_words(value: float) -> List[int]:
    high, low = struct.unpack(">HH", struct.pack(">f", float(value)))
    return [high, low]


def get_path(data: Any, path: Tuple[str, ...]) -> Any:
    """``data[path[0]][path[1]]...`` over models, dicts and sequences (tuple indices as digit strings); None if any
    step is missing."""
    for key in path:
        if data is None:
            return None
        if isinstance(data, BaseModel):
            data = getattr(data, key, None)
        elif isinstance(data, Mapping):
            data = data.get(key)
        elif isinstance(data, (list, tuple)) and key.isdigit():
            index = int(key)
            data = data[index] if index < len(data) else None
        else:
            return None
    return data


def set_path(data: Dict[str, Any], path: Tuple[str, ...], value: Any) -> None:
    """``data[path[0]][path[1]]... = value``, creating dicts; a trailing digit key builds a list."""
    node = data
    for key in path[:-1]:
        node = node.setdefault(key, {})
    last = path[-1]
    if last.isdigit():
        # a tuple field: collect its elements in a list of the needed length
        if not isinstance(node, list):
            raise TypeError("a tuple element needs a list parent")
    node[last] = value


def transducer_values(entries: Sequence[RegisterEntry], read: Any) -> Dict[str, Any]:
    """Decode one transducer's command entries from a register reader ``read(table, address, count) -> list[int]``
    into the nested dict its command model validates; tuple fields are rebuilt as lists."""
    result: Dict[str, Any] = {}
    tuples: Dict[Tuple[str, ...], Dict[int, Any]] = {}
    for entry in entries:
        value = decode(entry, read(entry.table, entry.address, entry.count))
        if entry.path[-1].isdigit():
            tuples.setdefault(entry.path[:-1], {})[int(entry.path[-1])] = value
        else:
            node = result
            for key in entry.path[:-1]:
                node = node.setdefault(key, {})
            node[entry.path[-1]] = value
    for path, elements in tuples.items():
        node = result
        for key in path[:-1]:
            node = node.setdefault(key, {})
        node[path[-1]] = [elements[i] for i in sorted(elements)]
    return result
