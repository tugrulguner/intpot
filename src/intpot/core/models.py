"""Shared data models for the inspect -> normalize -> generate pipeline."""

from __future__ import annotations

import base64
import copy
import json
import keyword
import math
import re
from collections import deque
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import Any, ClassVar
from uuid import UUID

from intpot.core.informational_callbacks import InformationalCallbackSpec
from intpot.core.string_enums import StringEnumDefault, StringEnumSpec


class SourceType(Enum):
    PYTHON = "python"
    MCP = "mcp"
    CLI = "cli"
    API = "api"


class Agent(str, Enum):
    """Supported AI coding agents for skill installation."""

    claude = "claude"
    cursor = "cursor"
    windsurf = "windsurf"
    copilot = "copilot"
    cline = "cline"
    codex = "codex"


class _SentinelType:
    """Sentinel for 'no default value'. Singleton that survives deepcopy."""

    _instance = None

    def __new__(cls) -> _SentinelType:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __deepcopy__(self, memo: dict) -> _SentinelType:
        return self

    def __copy__(self) -> _SentinelType:
        return self

    def __repr__(self) -> str:
        return "_SENTINEL"


_SENTINEL = _SentinelType()


class _FrozenList(tuple[Any, ...]):
    """Immutable list value that still renders as valid list source."""

    def __repr__(self) -> str:
        return repr([_thaw_default(value) for value in self])

    def __eq__(self, other: object) -> bool:
        return type(other) is _FrozenList and tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = tuple.__hash__


class _FrozenTuple(tuple[Any, ...]):
    """Immutable tuple value with recursively thawed source representation."""

    def __repr__(self) -> str:
        return repr(tuple(_thaw_default(value) for value in self))

    def __eq__(self, other: object) -> bool:
        return type(other) is _FrozenTuple and tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = tuple.__hash__


class _FrozenSet(frozenset[Any]):
    """Immutable set value that renders as a normal set literal."""

    def __repr__(self) -> str:
        return repr({_thaw_default(value) for value in self})

    def __eq__(self, other: object) -> bool:
        return type(other) is _FrozenSet and frozenset.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = frozenset.__hash__


class _FrozenFrozenset(frozenset[Any]):
    """Immutable frozenset whose schema identity preserves its source type."""

    def __eq__(self, other: object) -> bool:
        return type(other) is _FrozenFrozenset and frozenset.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = frozenset.__hash__


class _FrozenBytearray(bytes):
    """Immutable bytes that preserve a bytearray default's source representation."""

    def __repr__(self) -> str:
        return f"bytearray({bytes(self)!r})"

    def __eq__(self, other: object) -> bool:
        return type(other) is _FrozenBytearray and bytes.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = bytes.__hash__


@dataclass(frozen=True, slots=True)
class _FrozenDeque:
    """Immutable snapshot of a deque and its maximum length."""

    items: tuple[Any, ...]
    maxlen: int | None

    def __iter__(self) -> Iterator[Any]:
        return iter(self.items)

    def __repr__(self) -> str:
        values = [_thaw_default(value) for value in self.items]
        suffix = f", maxlen={self.maxlen}" if self.maxlen is not None else ""
        return f"deque({values!r}{suffix})"


@dataclass(frozen=True, slots=True)
class _FrozenSlice:
    """Immutable recursive snapshot of a slice's three arbitrary bounds."""

    start: Any
    stop: Any
    step: Any


@dataclass(frozen=True)
class _FrozenDict(Mapping[Any, Any]):
    """Read-only mapping that preserves insertion order and nested values."""

    entries: tuple[tuple[Any, Any], ...]

    def __iter__(self) -> Iterator[Any]:
        return (key for key, _ in self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, key: Any) -> Any:
        for candidate, value in self.entries:
            if candidate is key or candidate == key:
                return value
        raise KeyError(key)

    def __repr__(self) -> str:
        return repr(
            {_thaw_default(key): _thaw_default(value) for key, value in self.entries}
        )


def _freeze_default(value: Any) -> Any:
    """Detach and recursively freeze supported Python parameter defaults."""
    if value is _SENTINEL or isinstance(value, StringEnumDefault):
        return value
    if isinstance(
        value,
        (
            _FrozenBytearray,
            _FrozenDeque,
            _FrozenDict,
            _FrozenFrozenset,
            _FrozenList,
            _FrozenSlice,
            _FrozenTuple,
            _FrozenSet,
        ),
    ):
        return value
    if isinstance(value, bytearray):
        return _FrozenBytearray(value)
    if isinstance(value, deque):
        return _FrozenDeque(
            tuple(_freeze_default(item) for item in value),
            value.maxlen,
        )
    if isinstance(value, dict):
        return _FrozenDict(
            tuple(
                (_freeze_default(key), _freeze_default(item))
                for key, item in value.items()
            )
        )
    if isinstance(value, list):
        return _FrozenList(_freeze_default(item) for item in value)
    if isinstance(value, tuple):
        return _FrozenTuple(_freeze_default(item) for item in value)
    if isinstance(value, set):
        return _FrozenSet(_freeze_default(item) for item in value)
    if isinstance(value, frozenset):
        return _FrozenFrozenset(_freeze_default(item) for item in value)
    if isinstance(value, slice):
        return _FrozenSlice(
            _freeze_default(value.start),
            _freeze_default(value.stop),
            _freeze_default(value.step),
        )
    if value is None or value is Ellipsis or value is NotImplemented:
        return value
    if isinstance(value, Enum):
        raise TypeError(
            "Enum defaults are not supported because standalone generated code "
            "cannot preserve a locally defined enum class"
        )
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    if isinstance(value, complex):
        return complex(value)
    if isinstance(value, str):
        return str(value)
    if isinstance(value, bytes):
        return bytes(value)
    if isinstance(value, datetime):
        if value.fold or value.tzinfo is not None:
            raise TypeError(
                "Datetime defaults with fold or timezone semantics cannot be preserved"
            )
        return datetime.fromisoformat(value.isoformat())
    if isinstance(value, date):
        return date.fromisoformat(value.isoformat())
    if isinstance(value, time):
        if value.fold or value.tzinfo is not None:
            raise TypeError(
                "Time defaults with fold or timezone semantics cannot be preserved"
            )
        return time.fromisoformat(value.isoformat())
    if isinstance(value, timedelta):
        return timedelta(
            days=value.days,
            seconds=value.seconds,
            microseconds=value.microseconds,
        )
    if isinstance(value, Decimal):
        if value.is_nan():
            raise TypeError(
                "Decimal NaN defaults cannot be preserved with stable hashing"
            )
        return Decimal(value)
    if isinstance(value, Fraction):
        return Fraction(value.numerator, value.denominator)
    if isinstance(value, Path):
        return Path(str(value))
    if isinstance(value, range):
        return range(value.start, value.stop, value.step)
    if isinstance(value, UUID):
        return UUID(str(value))
    raise TypeError(
        "Unsupported parameter default "
        f"{type(value).__module__}.{type(value).__qualname__}; "
        "use an immutable scalar or a supported container"
    )


def _thaw_default(value: Any) -> Any:
    """Return a detached value with the source container types restored."""
    if value is _SENTINEL:
        return value
    if isinstance(value, _FrozenBytearray):
        return bytearray(value)
    if isinstance(value, _FrozenDeque):
        return deque(
            (_thaw_default(item) for item in value.items),
            maxlen=value.maxlen,
        )
    if isinstance(value, _FrozenDict):
        return {_thaw_default(key): _thaw_default(item) for key, item in value.entries}
    if isinstance(value, _FrozenList):
        return [_thaw_default(item) for item in value]
    if isinstance(value, _FrozenTuple):
        return tuple(_thaw_default(item) for item in value)
    if isinstance(value, _FrozenSet):
        return {_thaw_default(item) for item in value}
    if isinstance(value, _FrozenFrozenset):
        return frozenset(_thaw_default(item) for item in value)
    if isinstance(value, _FrozenSlice):
        return slice(
            _thaw_default(value.start),
            _thaw_default(value.stop),
            _thaw_default(value.step),
        )
    return copy.deepcopy(value)


def _json_tag(kind: str, **payload: Any) -> dict[str, Any]:
    """Wrap non-JSON-native values in Intpot's unambiguous tagged envelope."""
    return {"$intpot": {"type": kind, **payload}}


def _json_default(value: Any) -> Any:
    """Normalize a frozen default into a deterministic JSON-compatible value."""
    if isinstance(value, StringEnumDefault):
        return _json_tag("string-enum", **value.to_dict())
    if isinstance(value, _FrozenBytearray):
        return _json_tag(
            "bytearray", base64=base64.b64encode(bytes(value)).decode("ascii")
        )
    if isinstance(value, _FrozenDeque):
        return _json_tag(
            "deque",
            items=[_json_default(item) for item in value.items],
            maxlen=value.maxlen,
        )
    if isinstance(value, _FrozenDict):
        return _json_tag(
            "dict",
            items=[
                {"key": _json_default(key), "value": _json_default(item)}
                for key, item in value.entries
            ],
        )
    if isinstance(value, _FrozenList):
        return _json_tag("list", items=[_json_default(item) for item in value])
    if isinstance(value, _FrozenTuple):
        return _json_tag("tuple", items=[_json_default(item) for item in value])
    if isinstance(value, (_FrozenSet, _FrozenFrozenset, set, frozenset)):
        items = [_json_default(item) for item in value]
        items.sort(
            key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"))
        )
        return _json_tag(
            "frozenset"
            if isinstance(value, _FrozenFrozenset) or type(value) is frozenset
            else "set",
            items=items,
        )

    if isinstance(value, Path):
        return _json_tag("path", value=str(value))
    if isinstance(value, bytes):
        return _json_tag("bytes", base64=base64.b64encode(value).decode("ascii"))
    if isinstance(value, datetime):
        return _json_tag("datetime", value=value.isoformat())
    if isinstance(value, date):
        return _json_tag("date", value=value.isoformat())
    if isinstance(value, time):
        return _json_tag("time", value=value.isoformat())
    if isinstance(value, timedelta):
        return _json_tag(
            "timedelta",
            days=value.days,
            seconds=value.seconds,
            microseconds=value.microseconds,
        )
    if isinstance(value, Decimal):
        return _json_tag("decimal", value=str(value))
    if isinstance(value, Fraction):
        return _json_tag(
            "fraction", numerator=value.numerator, denominator=value.denominator
        )
    if isinstance(value, UUID):
        return _json_tag("uuid", value=str(value))
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            normalized = "nan"
        else:
            normalized = "infinity" if value > 0 else "-infinity"
        return _json_tag("float", value=normalized)
    if isinstance(value, complex):
        return _json_tag(
            "complex",
            real=_json_default(value.real),
            imag=_json_default(value.imag),
        )
    if isinstance(value, range):
        return _json_tag("range", start=value.start, stop=value.stop, step=value.step)
    if isinstance(value, _FrozenSlice):
        return _json_tag(
            "slice",
            start=_json_default(value.start),
            stop=_json_default(value.stop),
            step=_json_default(value.step),
        )
    if value is Ellipsis:
        return _json_tag("ellipsis")
    if value is NotImplemented:
        return _json_tag("not-implemented")
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"Unsupported JSON parameter default: {type(value).__qualname__}")


def _source_default(value: Any, aliases: Mapping[str, str] | None = None) -> str:
    """Render a frozen default as deterministic, executable Python source."""
    aliases = aliases or {
        "builtins": "_intpot_defaults_builtins",
        "collections": "_intpot_defaults_collections",
        "datetime": "_intpot_defaults_datetime",
        "decimal": "_intpot_defaults_decimal",
        "fractions": "_intpot_defaults_fractions",
        "pathlib": "_intpot_defaults_pathlib",
        "uuid": "_intpot_defaults_uuid",
    }
    frozen_containers = (
        _FrozenBytearray,
        _FrozenDeque,
        _FrozenDict,
        _FrozenFrozenset,
        _FrozenList,
        _FrozenSet,
        _FrozenSlice,
        _FrozenTuple,
    )
    if not isinstance(value, frozen_containers) and isinstance(
        value, (bytearray, deque, dict, list, tuple, set, frozenset, slice)
    ):
        value = _freeze_default(value)
    if value is _SENTINEL:
        raise TypeError("Required parameters do not have a source default")
    if isinstance(value, StringEnumDefault):
        return f"{value.enum.alias(aliases)}.{value.member}"
    if isinstance(value, _FrozenBytearray):
        return f"{aliases['builtins']}.bytearray({bytes(value)!r})"
    if isinstance(value, _FrozenDeque):
        items = ", ".join(_source_default(item, aliases) for item in value.items)
        maxlen = f", maxlen={value.maxlen}" if value.maxlen is not None else ""
        return f"{aliases['collections']}.deque([{items}]{maxlen})"
    if isinstance(value, _FrozenDict):
        entries = ", ".join(
            f"{_source_default(key, aliases)}: {_source_default(item, aliases)}"
            for key, item in value.entries
        )
        return f"{{{entries}}}"
    if isinstance(value, _FrozenList):
        return f"[{', '.join(_source_default(item, aliases) for item in value)}]"
    if isinstance(value, _FrozenTuple):
        items = [_source_default(item, aliases) for item in value]
        return f"({items[0]},)" if len(items) == 1 else f"({', '.join(items)})"
    if isinstance(value, _FrozenSet):
        items = sorted(_source_default(item, aliases) for item in value)
        return f"{{{', '.join(items)}}}" if items else f"{aliases['builtins']}.set()"
    if isinstance(value, _FrozenFrozenset):
        items = sorted(_source_default(item, aliases) for item in value)
        inner = f"{{{', '.join(items)}}}" if items else f"{aliases['builtins']}.set()"
        return f"{aliases['builtins']}.frozenset({inner})"
    if isinstance(value, _FrozenSlice):
        return (
            f"{aliases['builtins']}.slice({_source_default(value.start, aliases)}, "
            f"{_source_default(value.stop, aliases)}, "
            f"{_source_default(value.step, aliases)})"
        )
    if isinstance(value, float) and not math.isfinite(value):
        return f"{aliases['builtins']}.float({str(value)!r})"
    if isinstance(value, complex):
        return (
            f"{aliases['builtins']}.complex({_source_default(value.real, aliases)}, "
            f"{_source_default(value.imag, aliases)})"
        )
    if isinstance(value, datetime):
        return f"{aliases['datetime']}.datetime.fromisoformat({value.isoformat()!r})"
    if isinstance(value, date):
        return f"{aliases['datetime']}.date.fromisoformat({value.isoformat()!r})"
    if isinstance(value, time):
        return f"{aliases['datetime']}.time.fromisoformat({value.isoformat()!r})"
    if isinstance(value, timedelta):
        return (
            f"{aliases['datetime']}.timedelta(days={value.days}, seconds={value.seconds}, "
            f"microseconds={value.microseconds})"
        )
    if isinstance(value, Decimal):
        return f"{aliases['decimal']}.Decimal({str(value)!r})"
    if isinstance(value, Fraction):
        return (
            f"{aliases['fractions']}.Fraction({value.numerator}, {value.denominator})"
        )
    if isinstance(value, Path):
        return f"{aliases['pathlib']}.Path({str(value)!r})"
    if isinstance(value, UUID):
        return f"{aliases['uuid']}.UUID({str(value)!r})"
    if isinstance(value, range):
        return f"{aliases['builtins']}.range({value.start}, {value.stop}, {value.step})"
    if value is Ellipsis:
        return f"{aliases['builtins']}.Ellipsis"
    if value is NotImplemented:
        return f"{aliases['builtins']}.NotImplemented"
    return repr(value)


def _default_imports(value: Any, aliases: Mapping[str, str] | None = None) -> set[str]:
    """Return imports required by an executable source-default expression."""
    aliases = aliases or {
        "builtins": "_intpot_defaults_builtins",
        "collections": "_intpot_defaults_collections",
        "datetime": "_intpot_defaults_datetime",
        "decimal": "_intpot_defaults_decimal",
        "fractions": "_intpot_defaults_fractions",
        "pathlib": "_intpot_defaults_pathlib",
        "uuid": "_intpot_defaults_uuid",
    }
    frozen_containers = (
        _FrozenBytearray,
        _FrozenDeque,
        _FrozenDict,
        _FrozenFrozenset,
        _FrozenList,
        _FrozenSet,
        _FrozenSlice,
        _FrozenTuple,
    )
    if not isinstance(value, frozen_containers) and isinstance(
        value, (bytearray, deque, dict, list, tuple, set, frozenset, slice)
    ):
        value = _freeze_default(value)
    if isinstance(value, StringEnumDefault):
        return {value.enum.import_source(dict(aliases))}
    imports: set[str] = set()
    if isinstance(value, _FrozenBytearray):
        imports.add(f"import builtins as {aliases['builtins']}")
        children = ()
    elif isinstance(value, _FrozenDeque):
        imports.add(f"import collections as {aliases['collections']}")
        children: Iterable[Any] = value.items
    elif isinstance(value, _FrozenDict):
        children = (child for entry in value.entries for child in entry)
    elif isinstance(value, (_FrozenList, _FrozenTuple, _FrozenSet, _FrozenFrozenset)):
        children = value
    elif isinstance(value, _FrozenSlice):
        children = (value.start, value.stop, value.step)
    else:
        children = ()

    for child in children:
        imports.update(_default_imports(child, aliases))

    if (
        isinstance(value, (_FrozenFrozenset, _FrozenSlice, complex, range))
        or (isinstance(value, _FrozenSet) and not value)
        or (isinstance(value, float) and not math.isfinite(value))
        or value is Ellipsis
        or value is NotImplemented
    ):
        imports.add(f"import builtins as {aliases['builtins']}")

    if isinstance(value, (date, time, timedelta)):
        imports.add(f"import datetime as {aliases['datetime']}")
    elif isinstance(value, Decimal):
        imports.add(f"import decimal as {aliases['decimal']}")
    elif isinstance(value, Fraction):
        imports.add(f"import fractions as {aliases['fractions']}")
    elif isinstance(value, Path):
        imports.add(f"import pathlib as {aliases['pathlib']}")
    elif isinstance(value, UUID):
        imports.add(f"import uuid as {aliases['uuid']}")
    return imports


def _multiset_identity(values: Iterable[Any]) -> frozenset[tuple[Any, int]]:
    """Preserve unordered value identity and multiplicity."""
    counts: dict[Any, int] = {}
    for value in values:
        identity = _default_identity(value)
        counts[identity] = counts.get(identity, 0) + 1
    return frozenset(counts.items())


def _default_identity(value: Any) -> Any:
    """Return a hashable, source-type-sensitive identity for a frozen default."""
    if value is _SENTINEL:
        return ("required",)
    if isinstance(value, _FrozenBytearray):
        return ("bytearray", bytes(value))
    if isinstance(value, _FrozenDeque):
        return (
            "deque",
            tuple(_default_identity(item) for item in value.items),
            value.maxlen,
        )
    if isinstance(value, _FrozenDict):
        return (
            "dict",
            tuple(
                (_default_identity(key), _default_identity(item))
                for key, item in value.entries
            ),
        )
    if isinstance(value, _FrozenList):
        return ("list", tuple(_default_identity(item) for item in value))
    if isinstance(value, _FrozenTuple):
        return ("tuple", tuple(_default_identity(item) for item in value))
    if isinstance(value, _FrozenSet):
        return ("set", _multiset_identity(value))
    if isinstance(value, _FrozenFrozenset):
        return ("frozenset", _multiset_identity(value))
    if isinstance(value, _FrozenSlice):
        return (
            "slice",
            _default_identity(value.start),
            _default_identity(value.stop),
            _default_identity(value.step),
        )
    if isinstance(value, float):
        return ("float", value.hex())
    if isinstance(value, complex):
        return (
            "complex",
            _default_identity(value.real),
            _default_identity(value.imag),
        )
    if isinstance(value, Decimal):
        return ("decimal", value.as_tuple())
    return (type(value), value)


def sanitize_identifier(name: str) -> str:
    """Convert an arbitrary string into a valid Python identifier.

    - Replaces invalid characters with ``_``
    - Collapses runs of ``_`` into one
    - Prepends ``_`` if the name starts with a digit
    - Appends ``_`` if the name is a Python keyword
    - Returns ``_`` for empty / whitespace-only input

    Leading and trailing underscores are preserved: stripping them collapsed
    ``_name`` onto ``name``, so two distinct parameters could end up sharing an
    identifier in the generated code.
    """
    if not name or not name.strip():
        return "_"
    # Replace any character Python would not accept inside an identifier.
    # Tested per character rather than against [0-9a-zA-Z_]: Python 3 allows
    # non-ASCII letters, and mangling `café` into `caf_` both lost information
    # and invented collisions with a genuine `caf_`. `("a" + ch)` is what makes
    # this exact — it accepts `é` while still rejecting `²`, which is
    # alphanumeric but not valid in an identifier.
    name = "".join(ch if ("a" + ch).isidentifier() else "_" for ch in name)
    # Collapse consecutive underscores
    name = re.sub(r"_+", "_", name)
    if not name:
        return "_"
    # Prepend underscore if starts with digit
    if name[0].isdigit():
        name = f"_{name}"
    # Append underscore if it's a Python keyword
    if keyword.iskeyword(name):
        name = f"{name}_"
    return name


class ParamSource(str, Enum):
    body = "body"
    query = "query"
    header = "header"
    path = "path"

    @property
    def fastapi_class(self) -> str:
        """Return the exact FastAPI class name for this source."""
        return {
            ParamSource.body: "Body",
            ParamSource.query: "Query",
            ParamSource.header: "Header",
            ParamSource.path: "Path",
        }[self]


class ParameterPlacement(str, Enum):
    """Explicit target-framework placement for one parameter."""

    CLI_ARGUMENT = "cli_argument"
    CLI_OPTION = "cli_option"
    API_BODY = "api_body"
    API_QUERY = "api_query"
    API_HEADER = "api_header"
    API_PATH = "api_path"
    MCP_PARAMETER = "mcp_parameter"

    @property
    def fastapi_class(self) -> str:
        """Return the FastAPI marker represented by an API placement."""
        return {
            ParameterPlacement.API_BODY: "Body",
            ParameterPlacement.API_QUERY: "Query",
            ParameterPlacement.API_HEADER: "Header",
            ParameterPlacement.API_PATH: "Path",
        }[self]


def _validate_binding_name(name: str) -> None:
    """Reject names that cannot be emitted as Python parameters."""
    if not name.isidentifier() or keyword.iskeyword(name):
        raise ValueError(f"Invalid Python parameter binding name: {name!r}")


def _allocate_identifier(name: str, occupied: set[str]) -> str:
    """Allocate a unique identifier without changing its valid base spelling."""
    candidate = name
    counter = 2
    while candidate in occupied:
        candidate = f"{name}_{counter}"
        counter += 1
    occupied.add(candidate)
    return candidate


def _validate_numeric_bounds(
    type_annotation: str, minimum: Any, maximum: Any, default: Any
) -> None:
    for bound in (minimum, maximum):
        if bound is not None and (
            isinstance(bound, bool)
            or not isinstance(bound, (int, float))
            or (isinstance(bound, float) and not math.isfinite(bound))
        ):
            raise ValueError("numeric bounds must be finite numbers")
    if minimum is not None or maximum is not None:
        if type_annotation not in ("int", "float"):
            raise ValueError("numeric bounds require int or float parameters")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("minimum must not exceed maximum")
        if (
            default is not _SENTINEL
            and default is not None
            and (
                isinstance(default, bool)
                or not isinstance(default, (int, float))
                or (type_annotation == "int" and not isinstance(default, int))
                or (isinstance(default, float) and not math.isfinite(default))
                or (minimum is not None and default < minimum)
                or (maximum is not None and default > maximum)
            )
        ):
            raise ValueError("numeric default must satisfy its bounds")


def _validate_minimum_items(annotation: str, minimum: int | None, default: Any) -> None:
    if minimum is None:
        return
    if type(minimum) is not int or minimum != 1:
        raise ValueError("minimum_items must be None or the supported minimum 1")
    if annotation == "list[pathlib.Path]":
        if default is not _SENTINEL:
            raise ValueError("A variadic path list cannot have a default")
        return
    if annotation not in {"list[str]", "List[str]"}:
        raise ValueError("minimum_items requires a plain string-list annotation")
    if default is not _SENTINEL:
        value = _thaw_default(default)
        if (
            type(value) is not list
            or not value
            or any(type(item) is not str for item in value)
        ):
            raise ValueError("String-list default must satisfy minimum_items")


@dataclass(frozen=True)
class CLIPathChecks:
    """Checks for a scalar CLI path declared with exists=True."""

    file_okay: bool
    dir_okay: bool
    resolve_path: bool
    readable: bool
    writable: bool

    def __post_init__(self) -> None:
        if not all(type(value) is bool for value in vars(self).values()):
            raise ValueError("CLI path settings must be boolean")


def _validate_path_checks(annotation: str, checks: CLIPathChecks | None) -> None:
    if checks is not None and (
        type(checks) is not CLIPathChecks
        or annotation not in {"pathlib.Path", "pathlib.Path | None"}
    ):
        raise ValueError("CLI path checks require a scalar Path annotation")


@dataclass
class ParameterInfo:
    _source_binding_name: ClassVar[str | None] = None

    name: str
    type_annotation: str = "str"
    default: Any = _SENTINEL  # _SENTINEL means required (no default)
    description: str = ""
    param_source: ParamSource | None = None
    placement: ParameterPlacement | None = None
    binding_name: str | None = None
    interface_name: str | None = None
    aliases: list[str] = field(default_factory=list)
    unsupported_callback: bool = False
    minimum: int | float | None = None
    maximum: int | float | None = None
    unsupported_numeric_range: bool = False
    unsupported_api_numeric_range: bool = False
    unsupported_mcp_numeric_range: bool = False
    string_enum: StringEnumSpec | None = None
    informational_callback: InformationalCallbackSpec | None = None
    minimum_items: int | None = None
    plain_cli_scalar: bool = False
    path_checks: CLIPathChecks | None = None

    def __post_init__(self) -> None:
        _validate_path_checks(self.type_annotation, self.path_checks)
        _validate_minimum_items(self.type_annotation, self.minimum_items, self.default)
        _validate_numeric_bounds(
            self.type_annotation, self.minimum, self.maximum, self.default
        )
        source_name = self.name
        if self.binding_name is not None:
            _validate_binding_name(self.binding_name)
            self._source_binding_name = self.binding_name
        elif source_name.isidentifier() and not keyword.iskeyword(source_name):
            self._source_binding_name = source_name
        self.name = sanitize_identifier(source_name)
        if (
            self.binding_name is None
            and source_name != self.name
            and source_name.isidentifier()
            and not keyword.iskeyword(source_name)
        ):
            self.binding_name = source_name

    @property
    def required(self) -> bool:
        return self.default is _SENTINEL


def deduplicate_identifiers(names: list[str]) -> list[str]:
    """Make a list of identifiers unique, preserving order and first occurrence.

    Sanitising is per-name, so distinct inputs can land on the same identifier:
    `a-b` and `a_b` both become `a_b`. Two parameters sharing a name is
    `SyntaxError: duplicate argument` in the generated function, so later
    collisions get a numeric suffix.
    """
    seen: set[str] = set()
    result: list[str] = []
    for name in names:
        candidate = name
        counter = 2
        while candidate in seen:
            candidate = sanitize_identifier(f"{name}_{counter}")
            counter += 1
        seen.add(candidate)
        result.append(candidate)
    return result


@dataclass
class ToolInfo:
    name: str
    description: str = ""
    parameters: list[ParameterInfo] = field(default_factory=list)
    return_type: str = "str"
    http_method: str = "POST"
    function_body: str | None = None
    is_async: bool = False
    route_path: str | None = None
    dependencies: list[str] = field(default_factory=list)
    source_imports: list[str] = field(default_factory=list)
    interface_name: str | None = None
    operation_id: str | None = None
    route_summary: str | None = None
    route_description: str | None = None
    route_tags: list[str] = field(default_factory=list)
    route_deprecated: bool | None = None
    support_definitions: list[str] = field(default_factory=list)
    source_location: tuple[str, int, int] | None = None
    support_source_locations: dict[str, tuple[str, int, int]] = field(
        default_factory=dict
    )
    source_digest: str | None = None
    support_source_digests: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source_digest is not None and (
            not isinstance(self.source_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", self.source_digest) is None
        ):
            raise ValueError("invalid source digest metadata")
        for name, digest in self.support_source_digests.items():
            if (
                not isinstance(name, str)
                or not name.isidentifier()
                or keyword.iskeyword(name)
                or not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            ):
                raise ValueError("invalid support source digest metadata")
        canonical_name = sanitize_identifier(self.name)
        if self.interface_name is None and canonical_name != self.name:
            self.interface_name = self.name
        self.name = canonical_name
        # Parameter names are sanitised individually, so two distinct source
        # names can arrive here already collapsed onto one identifier.
        unique = deduplicate_identifiers([p.name for p in self.parameters])
        source_bindings: list[str | None] = []
        occupied: set[str] = set()
        for param in self.parameters:
            source_binding = param._source_binding_name
            if source_binding in occupied:
                source_binding = None
            if source_binding is not None:
                occupied.add(source_binding)
            source_bindings.append(source_binding)

        for param, name, source_binding in zip(
            self.parameters, unique, source_bindings, strict=True
        ):
            binding_name = source_binding or _allocate_identifier(name, occupied)
            param.binding_name = binding_name if binding_name != name else None
            param.name = name


@dataclass(frozen=True, slots=True, eq=False)
class ParameterSchema:
    """Immutable parameter semantics shared by every Intpot interface."""

    name: str
    type_annotation: str = "str"
    default: Any = _SENTINEL
    description: str = ""
    param_source: ParamSource | None = None
    placement: ParameterPlacement | None = None
    binding_name: str | None = None
    interface_name: str | None = None
    aliases: tuple[str, ...] = ()
    unsupported_callback: bool = False
    minimum: int | float | None = None
    maximum: int | float | None = None
    unsupported_numeric_range: bool = False
    unsupported_api_numeric_range: bool = False
    unsupported_mcp_numeric_range: bool = False
    string_enum: StringEnumSpec | None = None
    informational_callback: InformationalCallbackSpec | None = None
    minimum_items: int | None = None
    plain_cli_scalar: bool = False
    path_checks: CLIPathChecks | None = None

    def __post_init__(self) -> None:
        _validate_path_checks(self.type_annotation, self.path_checks)
        _validate_minimum_items(self.type_annotation, self.minimum_items, self.default)
        _validate_numeric_bounds(
            self.type_annotation, self.minimum, self.maximum, self.default
        )
        source_name = self.name
        canonical_name = sanitize_identifier(source_name)
        if self.binding_name is not None:
            _validate_binding_name(self.binding_name)
        if (
            self.binding_name is None
            and source_name != canonical_name
            and source_name.isidentifier()
            and not keyword.iskeyword(source_name)
        ):
            object.__setattr__(self, "binding_name", source_name)
        object.__setattr__(self, "name", canonical_name)
        if (
            self.informational_callback is not None
            and type(self.informational_callback) is not InformationalCallbackSpec
        ):
            raise TypeError(
                "informational_callback must be immutable callback metadata"
            )
        frozen_default = _freeze_default(self.default)
        if self.string_enum is not None:
            if not isinstance(self.string_enum, StringEnumSpec):
                raise TypeError("string_enum must be immutable StringEnumSpec metadata")
            if self.default is not _SENTINEL and not (
                (
                    not self.string_enum.many
                    and isinstance(self.default, StringEnumDefault)
                    and self.default.enum == self.string_enum
                )
                or (
                    self.default is None
                    and (self.string_enum.nullable or self.string_enum.many)
                )
                or (
                    self.string_enum.many
                    and isinstance(frozen_default, _FrozenList)
                    and all(
                        isinstance(value, StringEnumDefault)
                        and value.enum == self.string_enum
                        for value in frozen_default
                    )
                )
            ):
                raise TypeError("Enum default must match its string_enum metadata")
        elif isinstance(self.default, StringEnumDefault):
            raise TypeError("Enum default requires string_enum metadata")
        object.__setattr__(self, "default", frozen_default)
        object.__setattr__(self, "aliases", tuple(self.aliases))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ParameterSchema):
            return NotImplemented
        return (
            self.name,
            self.type_annotation,
            _default_identity(self.default),
            self.description,
            self.param_source,
            self.placement,
            self.binding_name,
            self.interface_name,
            self.aliases,
            self.unsupported_callback,
            self.minimum,
            self.maximum,
            self.unsupported_numeric_range,
            self.unsupported_api_numeric_range,
            self.unsupported_mcp_numeric_range,
            self.string_enum,
            self.informational_callback,
            self.minimum_items,
            self.path_checks,
        ) == (
            other.name,
            other.type_annotation,
            _default_identity(other.default),
            other.description,
            other.param_source,
            other.placement,
            other.binding_name,
            other.interface_name,
            other.aliases,
            other.unsupported_callback,
            other.minimum,
            other.maximum,
            other.unsupported_numeric_range,
            other.unsupported_api_numeric_range,
            other.unsupported_mcp_numeric_range,
            other.string_enum,
            other.informational_callback,
            other.minimum_items,
            other.path_checks,
        )

    def __hash__(self) -> int:
        return hash(
            (
                self.name,
                self.type_annotation,
                _default_identity(self.default),
                self.description,
                self.param_source,
                self.placement,
                self.binding_name,
                self.interface_name,
                self.aliases,
                self.unsupported_callback,
                self.minimum,
                self.maximum,
                self.unsupported_numeric_range,
                self.unsupported_api_numeric_range,
                self.unsupported_mcp_numeric_range,
                self.string_enum,
                self.informational_callback,
                self.minimum_items,
                self.path_checks,
            )
        )

    @classmethod
    def from_info(cls, parameter: ParameterInfo) -> ParameterSchema:
        return cls(
            name=parameter.name,
            type_annotation=parameter.type_annotation,
            default=_freeze_default(parameter.default),
            description=parameter.description,
            param_source=parameter.param_source,
            placement=parameter.placement,
            binding_name=parameter.binding_name,
            interface_name=parameter.interface_name,
            aliases=tuple(parameter.aliases),
            unsupported_callback=parameter.unsupported_callback,
            minimum=parameter.minimum,
            maximum=parameter.maximum,
            unsupported_numeric_range=parameter.unsupported_numeric_range,
            unsupported_api_numeric_range=parameter.unsupported_api_numeric_range,
            unsupported_mcp_numeric_range=parameter.unsupported_mcp_numeric_range,
            string_enum=parameter.string_enum,
            informational_callback=parameter.informational_callback,
            minimum_items=parameter.minimum_items,
            path_checks=parameter.path_checks,
            plain_cli_scalar=parameter.plain_cli_scalar,
        )

    @property
    def required(self) -> bool:
        return self.default is _SENTINEL

    def to_info(self) -> ParameterInfo:
        """Return a mutable compatibility model for legacy integrations."""
        return ParameterInfo(
            name=self.name,
            type_annotation=self.type_annotation,
            default=_thaw_default(self.default),
            description=self.description,
            param_source=self.param_source,
            placement=self.placement,
            binding_name=self.binding_name,
            interface_name=self.interface_name,
            aliases=list(self.aliases),
            unsupported_callback=self.unsupported_callback,
            minimum=self.minimum,
            maximum=self.maximum,
            unsupported_numeric_range=self.unsupported_numeric_range,
            unsupported_api_numeric_range=self.unsupported_api_numeric_range,
            unsupported_mcp_numeric_range=self.unsupported_mcp_numeric_range,
            string_enum=self.string_enum,
            informational_callback=self.informational_callback,
            minimum_items=self.minimum_items,
            path_checks=self.path_checks,
            plain_cli_scalar=self.plain_cli_scalar,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a sentinel-free representation suitable for JSON encoding."""
        data: dict[str, Any] = {
            "name": self.name,
            "type_annotation": self.type_annotation,
            "description": self.description,
            "param_source": self.param_source.value if self.param_source else None,
            "placement": self.placement.value if self.placement else None,
            "binding_name": self.binding_name,
            "required": self.required,
        }
        if self.interface_name is not None:
            data["interface_name"] = self.interface_name
        if self.aliases:
            data["aliases"] = list(self.aliases)
        if self.unsupported_callback:
            data["unsupported_callback"] = True
        if self.path_checks is not None:
            data["path_checks"] = asdict(self.path_checks)
        if self.minimum_items is not None:
            data["minimum_items"] = self.minimum_items
        if self.minimum is not None:
            data["minimum"] = self.minimum
        if self.maximum is not None:
            data["maximum"] = self.maximum
        if self.unsupported_numeric_range:
            data["unsupported_numeric_range"] = True
        if self.unsupported_api_numeric_range:
            data["unsupported_api_numeric_range"] = True
        if self.unsupported_mcp_numeric_range:
            data["unsupported_mcp_numeric_range"] = True
        if self.string_enum is not None:
            data["string_enum"] = self.string_enum.to_dict()
        if self.informational_callback is not None:
            data["informational_callback"] = self.informational_callback.to_dict()
        if not self.required:
            data["default"] = _json_default(self.default)
        return data


@dataclass(frozen=True, slots=True)
class ToolSchema:
    """Immutable semantics for one callable interface operation."""

    name: str
    description: str = ""
    parameters: tuple[ParameterSchema, ...] = ()
    return_type: str = "str"
    http_method: str = "POST"
    function_body: str | None = None
    is_async: bool = False
    route_path: str | None = None
    dependencies: tuple[str, ...] = ()
    source_imports: tuple[str, ...] = ()
    interface_name: str | None = None
    operation_id: str | None = None
    route_summary: str | None = None
    route_description: str | None = None
    route_tags: tuple[str, ...] = ()
    route_deprecated: bool | None = None
    support_definitions: tuple[str, ...] = ()
    source_location: tuple[str, int, int] | None = None
    support_source_locations: tuple[tuple[str, tuple[str, int, int]], ...] = ()
    source_digest: str | None = None
    support_source_digests: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        def validate_digest(digest: Any) -> str:
            if (
                not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            ):
                raise ValueError("invalid source digest metadata")
            return digest

        if self.source_digest is not None:
            object.__setattr__(
                self, "source_digest", validate_digest(self.source_digest)
            )

        def validate(location: Any) -> tuple[str, int, int]:
            if not isinstance(location, (tuple, list)) or len(location) != 3:
                raise ValueError(
                    "source location must contain path, line, and end_line"
                )
            path, line, end_line = location
            if (
                not isinstance(path, str)
                or not path
                or type(line) is not int
                or type(end_line) is not int
                or line < 1
                or end_line < line
            ):
                raise ValueError("invalid source location metadata")
            return path, line, end_line

        if self.source_location is not None:
            object.__setattr__(self, "source_location", validate(self.source_location))
        raw = (
            self.support_source_locations.items()
            if isinstance(self.support_source_locations, Mapping)
            else self.support_source_locations
        )
        normalized_locations = tuple(
            (name, validate(location)) for name, location in raw
        )
        if any(
            not isinstance(name, str)
            or not name.isidentifier()
            or keyword.iskeyword(name)
            for name, _ in normalized_locations
        ) or len({name for name, _ in normalized_locations}) != len(
            normalized_locations
        ):
            raise ValueError("invalid support source location names")
        object.__setattr__(
            self, "support_source_locations", tuple(sorted(normalized_locations))
        )
        raw_digests = (
            self.support_source_digests.items()
            if isinstance(self.support_source_digests, Mapping)
            else self.support_source_digests
        )
        normalized_digests = tuple(
            (name, validate_digest(digest)) for name, digest in raw_digests
        )
        if any(
            not isinstance(name, str)
            or not name.isidentifier()
            or keyword.iskeyword(name)
            for name, _ in normalized_digests
        ) or len({name for name, _ in normalized_digests}) != len(normalized_digests):
            raise ValueError("invalid support source digest names")
        object.__setattr__(
            self, "support_source_digests", tuple(sorted(normalized_digests))
        )
        canonical_name = sanitize_identifier(self.name)
        if self.interface_name is None and canonical_name != self.name:
            object.__setattr__(self, "interface_name", self.name)
        object.__setattr__(self, "name", canonical_name)
        parameters = tuple(self.parameters)
        public_names = [parameter.name for parameter in parameters]
        private_names = [
            parameter.binding_name or parameter.name for parameter in parameters
        ]
        if deduplicate_identifiers(public_names) != public_names or len(
            set(private_names)
        ) != len(private_names):
            normalized = ToolInfo(
                name=canonical_name,
                parameters=[parameter.to_info() for parameter in parameters],
            ).parameters
            parameters = tuple(
                ParameterSchema.from_info(parameter) for parameter in normalized
            )
        object.__setattr__(self, "parameters", parameters)
        object.__setattr__(self, "route_tags", tuple(self.route_tags))
        object.__setattr__(self, "dependencies", tuple(self.dependencies))
        object.__setattr__(self, "source_imports", tuple(self.source_imports))
        object.__setattr__(self, "support_definitions", tuple(self.support_definitions))

    @classmethod
    def from_info(cls, tool: ToolInfo) -> ToolSchema:
        return cls(
            name=tool.name,
            description=tool.description,
            parameters=tuple(ParameterSchema.from_info(p) for p in tool.parameters),
            return_type=tool.return_type,
            http_method=tool.http_method,
            function_body=tool.function_body,
            is_async=tool.is_async,
            route_path=tool.route_path,
            operation_id=tool.operation_id,
            route_summary=tool.route_summary,
            route_description=tool.route_description,
            route_tags=tuple(tool.route_tags),
            route_deprecated=tool.route_deprecated,
            dependencies=tuple(tool.dependencies),
            source_imports=tuple(tool.source_imports),
            support_definitions=tuple(tool.support_definitions),
            source_location=tool.source_location,
            support_source_locations=tuple(
                sorted(tool.support_source_locations.items())
            ),
            source_digest=tool.source_digest,
            support_source_digests=tuple(sorted(tool.support_source_digests.items())),
            interface_name=tool.interface_name,
        )

    def to_info(self) -> ToolInfo:
        """Return a mutable compatibility model for existing generators and callers."""
        return ToolInfo(
            name=self.name,
            description=self.description,
            parameters=[p.to_info() for p in self.parameters],
            return_type=self.return_type,
            http_method=self.http_method,
            function_body=self.function_body,
            is_async=self.is_async,
            route_path=self.route_path,
            operation_id=self.operation_id,
            route_summary=self.route_summary,
            route_description=self.route_description,
            route_tags=list(self.route_tags),
            route_deprecated=self.route_deprecated,
            dependencies=list(self.dependencies),
            source_imports=list(self.source_imports),
            support_definitions=list(self.support_definitions),
            source_location=self.source_location,
            support_source_locations=dict(self.support_source_locations),
            source_digest=self.source_digest,
            support_source_digests=dict(self.support_source_digests),
            interface_name=self.interface_name,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return the complete framework-neutral operation semantics."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": [parameter.to_dict() for parameter in self.parameters],
            "return_type": self.return_type,
            "http_method": self.http_method,
            "function_body": self.function_body,
            "is_async": self.is_async,
            "route_path": self.route_path,
            "operation_id": self.operation_id,
            "route_summary": self.route_summary,
            "route_description": self.route_description,
            "route_tags": list(self.route_tags),
            "route_deprecated": self.route_deprecated,
            "dependencies": list(self.dependencies),
            "source_imports": list(self.source_imports),
            **(
                {"support_definitions": list(self.support_definitions)}
                if self.support_definitions
                else {}
            ),
            "interface_name": self.interface_name,
            **(
                {
                    "support_source_locations": {
                        name: {"path": loc[0], "line": loc[1], "end_line": loc[2]}
                        for name, loc in self.support_source_locations
                    }
                }
                if self.support_source_locations
                else {}
            ),
            **(
                {
                    "source_location": {
                        "path": self.source_location[0],
                        "line": self.source_location[1],
                        "end_line": self.source_location[2],
                    }
                }
                if self.source_location is not None
                else {}
            ),
            **(
                {"source_digest": self.source_digest}
                if self.source_digest is not None
                else {}
            ),
            **(
                {"support_source_digests": dict(self.support_source_digests)}
                if self.support_source_digests
                else {}
            ),
        }


@dataclass(frozen=True, slots=True)
class ApplicationSchema:
    """Canonical immutable snapshot between inspection and every projection."""

    name: str
    source_type: SourceType
    tools: tuple[ToolSchema, ...]
    source_path: Path | None = None
    target_type: SourceType | None = None
    callback_policy: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tools", tuple(self.tools))
        if self.callback_policy is not None:
            if (
                type(self.callback_policy) is not str
                or self.callback_policy != "exclusive-informational"
            ):
                raise ValueError("Unknown callback policy")
            if self.source_type != SourceType.CLI or self.target_type == SourceType.CLI:
                raise ValueError(
                    "Informational callback policy requires CLI-to-API/MCP conversion"
                )

    @classmethod
    def from_tools(
        cls,
        *,
        name: str,
        source_type: SourceType,
        tools: Iterable[ToolInfo],
        source_path: Path | None = None,
        target_type: SourceType | None = None,
    ) -> ApplicationSchema:
        resolved_path = source_path.resolve() if source_path is not None else None
        return cls(
            name=name,
            source_type=source_type,
            tools=tuple(ToolSchema.from_info(tool) for tool in tools),
            source_path=resolved_path,
            target_type=target_type,
        )

    def to_tools(self) -> list[ToolInfo]:
        """Return detached mutable models for backwards-compatible consumers."""
        tools = [tool.to_info() for tool in self.tools]
        if self.callback_policy is not None:
            # Legacy lists cannot carry application-level execution policy. Fail
            # closed rather than silently emit an ordinary callback-free route.
            for tool in tools:
                for parameter in tool.parameters:
                    if parameter.informational_callback is not None:
                        parameter.unsupported_callback = True
        return tools

    def to_dict(self) -> dict[str, Any]:
        """Return a transparent, JSON-compatible view of the compiled app."""
        return {
            "name": self.name,
            "source_type": self.source_type.value,
            "source_path": str(self.source_path) if self.source_path else None,
            "target_type": self.target_type.value if self.target_type else None,
            "tools": [tool.to_dict() for tool in self.tools],
            **(
                {"callback_policy": self.callback_policy}
                if self.callback_policy is not None
                else {}
            ),
        }
