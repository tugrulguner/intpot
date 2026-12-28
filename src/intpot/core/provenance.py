"""Bounded definition coordinates verified against an existing callable's code.

Reading and compiling trusted source does not execute module startup. Locations
identify definitions, not individual uses of a missing name or runtime fidelity.
"""

from __future__ import annotations

import ast
import hashlib
import sys
import tokenize
import types
from pathlib import Path
from typing import Any


def callable_source_metadata(fn: Any) -> dict[str, Any]:
    """Return definition bounds and SHA-256 only for verified file source."""
    location, digest = _verified_callable_source(fn)
    return {"source_location": location, "source_digest": digest}


def verified_package_helpers(command: types.FunctionType, names: set[str]) -> set[str]:
    """Select plain package functions for opt-in import, never inline their state."""
    location, digest = _verified_callable_source(command)
    if location is None:
        return set()
    tree = ast.parse(Path(location[0]).read_bytes())
    # Count even conditional definitions and nested writes conservatively.
    ambiguous: set[str] = set()
    definitions: dict[str, ast.FunctionDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name not in definitions:
            definitions[node.name] = node
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            ambiguous.add(node.name)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            ambiguous.add(node.id)
        elif isinstance(node, ast.alias):
            if node.name == "*":
                return set()
            ambiguous.add(node.asname or node.name.split(".")[0])
        elif (
            isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar))
            and node.name
        ):
            ambiguous.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            ambiguous.add(node.rest)

    helpers = set()
    for name in names - ambiguous:
        node = definitions.get(name)
        value = command.__globals__.get(name)
        if (
            node is not None
            and node in tree.body
            and not node.decorator_list
            and not node.args.defaults
            and not any(node.args.kw_defaults)
            and type(value) is types.FunctionType
            and value.__globals__ is command.__globals__
            and value.__name__ == value.__qualname__ == name
            and value.__defaults__ is None
            and value.__kwdefaults__ is None
            and _verified_callable_source(value)
            == ((location[0], node.lineno, node.end_lineno), digest)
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
