"""Bounded definition coordinates verified against an existing callable's code.

Reading and compiling trusted source does not execute module startup. Locations
identify definitions, not individual uses of a missing name or runtime fidelity.
"""

from __future__ import annotations

import ast
import hashlib
import logging
import sys
import tokenize
import types
from collections import Counter
from enum import EnumType
from pathlib import Path
from typing import Any


def callable_source_metadata(fn: Any) -> dict[str, Any]:
    """Return definition bounds and SHA-256 only for verified file source."""
    location, digest = _verified_callable_source(fn)
    return {"source_location": location, "source_digest": digest}


def _module_logger_targets(
    tree: ast.Module, command: types.FunctionType, names: set[str]
) -> set[str]:
    """Recognize only a registered logger, without calling the source factory."""
    namespace = command.__globals__
    owner = namespace.get("__name__")
    if type(owner) is not str or namespace.get("logging") is not logging:
        return set()
    targets: set[str] = set()
    imported = False
    for statement in tree.body:
        if isinstance(statement, ast.Import):
            imported |= any(
                alias.name == "logging" and alias.asname is None
                for alias in statement.names
            )
        if not imported or not isinstance(statement, ast.Assign):
            continue
        match statement:
            case ast.Assign(
                targets=[ast.Name(id=name)],
                value=ast.Call(
                    func=ast.Attribute(value=ast.Name(id="logging"), attr="getLogger"),
                    args=[ast.Name(id="__name__")],
                    keywords=[],
                ),
            ) if name in names:
                value = namespace.get(name)
                if (
                    type(value) is logging.Logger
                    and value.name == owner
                    and logging.Logger.manager.loggerDict.get(owner) is value
                ):
                    targets.add(name)
    return targets


def _enum_default_matches(
    name: str,
    member: str,
    actual: object,
    namespace: dict[str, Any],
    tree: ast.Module,
    writes: Counter[str],
) -> bool:
    """Accept only a unique local string enum with literal member declarations."""
    from intpot.core.string_enums import capture_string_enum

    cls = namespace.get(name)
    if writes[name] != 1 or type(cls) is not EnumType or type(actual) is not cls:
        return False
    declaration = next(
        (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name),
        None,
    )
    if declaration is None or declaration.decorator_list or declaration.keywords:
        return False
    members = []
    for statement in declaration.body:
        match statement:
            case ast.Assign(
                targets=[ast.Name(id=key)], value=ast.Constant(value=str(s))
            ):
                members.append((key, s))
            case _:
                return False
    try:
        spec = capture_string_enum(cls)
    except (TypeError, ValueError):
        return False
    return (
        spec.module == namespace["__name__"]
        and spec.name == name
        and spec.members == tuple(members)
        and cls.__members__.get(member) is actual
    )


def _defaults_match(
    fn: types.FunctionType, args: ast.arguments, tree: ast.Module, writes: Counter[str]
) -> bool:
    """Compare syntax with live defaults without invoking user expressions."""

    def matches(expr: ast.expr, actual: object) -> bool:
        match expr:
            case ast.Tuple(elts=items):
                return (
                    type(actual) is tuple
                    and len(items) == len(actual)
                    and all(matches(e, v) for e, v in zip(items, actual, strict=True))
                )
            case ast.Attribute(value=ast.Name(id=name), attr=member):
                return _enum_default_matches(
                    name, member, actual, fn.__globals__, tree, writes
                )
            case ast.Constant(value=expected):
                pass
            case ast.UnaryOp(op=ast.USub() | ast.UAdd(), operand=ast.Constant()):
                try:
                    expected = ast.literal_eval(expr)
                except ValueError:
                    return False
            case _:
                return False
        return type(actual) is type(expected) and repr(actual) == repr(expected)

    positional = fn.__defaults__
    keywords = fn.__kwdefaults__
    if positional is not None and (type(positional) is not tuple or not positional):
        return False
    if keywords is not None and (
        type(keywords) is not dict
        or not keywords
        or any(type(key) is not str for key in keywords)
    ):
        return False
    expected_keywords = {
        arg.arg: expr
        for arg, expr in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        if expr is not None
    }
    return (
        len(args.defaults) == len(positional or ())
        and all(
            matches(expr, value)
            for expr, value in zip(args.defaults, positional or (), strict=True)
        )
        and expected_keywords.keys() == (keywords or {}).keys()
        and all(matches(expected_keywords[k], v) for k, v in (keywords or {}).items())
    )


def verified_package_helpers(command: types.FunctionType, names: set[str]) -> set[str]:
    """Select plain functions and module loggers for opt-in package imports."""
    location, digest = _verified_callable_source(command)
    if location is None:
        return set()
    tree = ast.parse(Path(location[0]).read_bytes())
    # Count even conditional definitions and nested writes conservatively.
    writes: Counter[str] = Counter()
    definitions: dict[str, ast.FunctionDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            writes[node.name] += 1
            if isinstance(node, ast.FunctionDef):
                definitions[node.name] = node
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            writes[node.id] += 1
        elif isinstance(node, ast.alias):
            if node.name == "*":
                return set()
            writes[node.asname or node.name.split(".")[0]] += 1
        elif (
            isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar))
            and node.name
        ):
            writes[node.name] += 1
        elif isinstance(node, ast.MatchMapping) and node.rest:
            writes[node.rest] += 1

    unique = {name for name in names if writes[name] == 1}
    helpers: set[str] = set()
    if writes["logging"] == 1 and not writes["__name__"]:
        helpers.update(_module_logger_targets(tree, command, unique))
    for name in unique:
        node = definitions.get(name)
        value = command.__globals__.get(name)
        if (
            node is not None
            and node in tree.body
            and not node.decorator_list
            and type(value) is types.FunctionType
            and value.__globals__ is command.__globals__
            and value.__name__ == value.__qualname__ == name
            and _verified_callable_source(value)
            == ((location[0], node.lineno, node.end_lineno), digest)
            and _defaults_match(value, node.args, tree, writes)
        ):
            helpers.add(name)
    return helpers


def callable_source_location(fn: Any) -> tuple[str, int, int] | None:
    """Return original definition bounds only for a matching file-backed function."""
    return _verified_callable_source(fn)[0]


def _verified_callable_source(
    fn: Any,
) -> tuple[tuple[str, int, int] | None, str | None]:
    """Return original definition bounds only for a matching file-backed function."""
    if (
        not isinstance(fn, types.FunctionType)
        or fn.__closure__
        or hasattr(fn, "__wrapped__")
        or fn.__code__.co_filename.startswith("<")
    ):
        return None, None
    try:
        path = Path(fn.__code__.co_filename).resolve(strict=True)
        with tokenize.open(path) as stream:
            source = stream.read()
        tree = ast.parse(source, filename=str(path))
        compiled = compile(
            source,
            fn.__code__.co_filename,
            "exec",
            dont_inherit=True,
            optimize=sys.flags.optimize,
        )
        candidates: list[types.CodeType] = []

        def collect(code: types.CodeType) -> None:
            for item in code.co_consts:
                if isinstance(item, types.CodeType):
                    if item == fn.__code__:
                        candidates.append(item)
                    collect(item)

        collect(compiled)
        if len(candidates) != 1:
            return None, None
        nodes = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == fn.__name__
            and min([node.lineno, *(d.lineno for d in node.decorator_list)])
            == fn.__code__.co_firstlineno
        ]
        if len(nodes) != 1 or nodes[0].end_lineno is None:
            return None, None
        node = nodes[0]
        assert node.end_lineno is not None
        return (str(path), node.lineno, node.end_lineno), hashlib.sha256(
            source.encode("utf-8")
        ).hexdigest()
    except (OSError, ValueError, TypeError, SyntaxError, UnicodeError):
        return None, None


def inspected_callable_metadata(fn: Any) -> dict[str, Any]:
    """Capture existing recovered helpers and only their verified original bounds."""
    import inspect

    from intpot.core.inspectors._utils import extract_support_definitions

    definitions = extract_support_definitions(fn)
    # Existing recovery unwraps framework/user decorators. Attribute only the
    # recovered original definition, never the wrapper's runtime semantics.
    fn = inspect.unwrap(fn)
    callable_metadata = callable_source_metadata(fn)
    location = callable_metadata["source_location"]
    helpers: dict[str, tuple[str, int, int]] = {}
    helper_digests: dict[str, str] = {}
    if location is not None:
        for definition in definitions:
            node = ast.parse(definition).body[0]
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            helper = fn.__globals__.get(node.name)
            helper_location = callable_source_location(helper)
            if helper_location is None or helper_location[0] != location[0]:
                continue
            try:
                with tokenize.open(helper_location[0]) as stream:
                    original_tree = ast.parse(stream.read())
            except (OSError, ValueError, SyntaxError, UnicodeError):
                continue
            originals = [
                item
                for item in original_tree.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name == node.name
                and item.lineno == helper_location[1]
            ]
            if len(originals) == 1 and ast.unparse(originals[0]) == ast.unparse(node):
                helpers[node.name] = helper_location
                helper_digest = callable_source_metadata(helper)["source_digest"]
                if helper_digest is not None:
                    helper_digests[node.name] = helper_digest
    return {
        "support_definitions": definitions,
        "source_location": location,
        "source_digest": callable_metadata["source_digest"],
        "support_source_locations": helpers,
        "support_source_digests": helper_digests,
    }


def location_dict(location: tuple[str, int, int] | None) -> dict[str, Any] | None:
    """Serialize a captured definition location without manufacturing coordinates."""
    if location is None:
        return None
    return {"path": location[0], "line": location[1], "end_line": location[2]}
