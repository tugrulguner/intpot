"""Shared utilities for inspectors."""

from __future__ import annotations

import ast
import inspect
import io
import sys
import textwrap
import tokenize
import types
from importlib.util import resolve_name
from pathlib import Path
from typing import Any, Union, get_args, get_origin


def _contains_union(annotation: Any) -> bool:
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        return True
    return any(_contains_union(arg) for arg in get_args(annotation))


def _annotation_argument_name(argument: Any) -> str:
    if argument is Ellipsis:
        return "..."
    if isinstance(argument, list):
        return f"[{', '.join(python_type_name(item) for item in argument)}]"
    if argument is type(None):
        return "None"
    if isinstance(argument, type) or get_origin(argument) is not None:
        return python_type_name(argument)
    return repr(argument)


def python_type_name(annotation: Any) -> str:
    """Convert a type annotation to a deterministic string representation."""
    if annotation is inspect.Parameter.empty or annotation is None:
        return "str"
    if annotation is type(None):
        return "None"
    if isinstance(annotation, type):
        return annotation.__name__

    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (Union, types.UnionType):
        non_none = tuple(arg for arg in args if arg is not type(None))
        if len(args) == 2 and len(non_none) == 1:
            return f"Optional[{python_type_name(non_none[0])}]"
        return f"Union[{', '.join(_annotation_argument_name(arg) for arg in args)}]"

    if args and _contains_union(annotation):
        outer = str(annotation).replace("typing.", "").split("[", 1)[0]
        return f"{outer}[{', '.join(_annotation_argument_name(arg) for arg in args)}]"

    # For other typing generics, use str() but clean up the module prefix.
    return str(annotation).replace("typing.", "")


def python_return_type_name(annotation: Any) -> str:
    """Name a tool's return annotation, keeping "nothing" distinct from "unknown".

    `python_type_name` answers both with "str". That is a fair default for an
    unannotated *parameter* and wrong for a return type: FastAPI validates the
    response against this annotation, so `-> str` over a function returning
    `None` is a 500 on every call rather than a type-checker complaint.

    - `-> None` becomes `"None"`, which FastAPI accepts.
    - No annotation at all becomes `"Any"`, which tells FastAPI not to constrain
      the response — the only honest answer when the source never said.
    """
    if annotation is inspect.Parameter.empty:
        return "Any"
    if annotation is None or annotation is type(None):
        return "None"
    return python_type_name(annotation)


def _bound_name(node: ast.Import | ast.ImportFrom, alias: ast.alias) -> str:
    """The name one alias binds in the module namespace.

    `import os.path` binds `os`, not `os.path` — the body that uses it says
    `os.path.join(...)`, whose root name is `os`. Recording the dotted path
    meant the binding never matched anything the body referenced, so the import
    was dropped and the generated module raised `NameError: name 'os' is not
    defined` at runtime.

    `import os.path as p` binds `p`, and `from os import path` binds `path`;
    both are already the full alias name.
    """
    if alias.asname:
        return alias.asname
    if isinstance(node, ast.ImportFrom):
        return alias.name
    return alias.name.split(".", 1)[0]


def _split_aliases(
    node: ast.Import | ast.ImportFrom,
) -> list[tuple[ast.stmt, str]]:
    """One single-alias statement per name the import binds.

    `import os.path, typer` binds two unrelated names, and downstream filtering
    works on the rendered *string*: it sees `typer` in it and drops the whole
    statement, taking `os.path` with it. Splitting first means each name is kept
    or dropped on its own merit.
    """
    split: list[tuple[ast.stmt, str]] = []
    for alias in node.names:
        if isinstance(node, ast.ImportFrom):
            single: ast.stmt = ast.ImportFrom(
                module=node.module, names=[alias], level=node.level
            )
        else:
            single = ast.Import(names=[alias])
        ast.copy_location(single, node)
        split.append((single, _bound_name(node, alias)))
    return split


def _conditional_import_matches(
    node: ast.stmt, bound_name: str, namespace: dict[str, Any]
) -> bool:
    """Verify a candidate against already-loaded objects, without importing code."""
    if bound_name not in namespace:
        return False
    if isinstance(node, ast.Import):
        alias = node.names[0]
        module_name = alias.name if alias.asname else alias.name.split(".")[0]
        module = sys.modules.get(module_name)
        return module is not None and namespace[bound_name] is module
    if isinstance(node, ast.ImportFrom):
        module_name = node.module or ""
        if node.level:
            package = namespace.get("__package__")
            if not isinstance(package, str) or not package:
                return False
            try:
                module_name = resolve_name("." * node.level + module_name, package)
            except ImportError:
                return False
        module = sys.modules.get(module_name)
        if module is not None:
            exports = vars(module)
            name = node.names[0].name
            return name in exports and namespace[bound_name] is exports[name]
    return False


def _callable_source(fn: Any) -> str:
    try:
        return inspect.getsource(fn)
    except OSError:
        fn = inspect.unwrap(fn)
        if not isinstance(fn, types.FunctionType):
            raise
        code = fn.__code__
        data = Path(code.co_filename).read_bytes()
        try:
            tokenize.detect_encoding(io.BytesIO(data).readline)
        except SyntaxError:
            # CPython may accept a coding cookie with non-UTF-8 comments that
            # linecache (and thus inspect) cannot decode. Parse the bytes instead.
            tree = ast.parse(data, filename=code.co_filename)
            matches = [
                node
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == code.co_name
                and min([node.lineno, *(item.lineno for item in node.decorator_list)])
                == code.co_firstlineno
            ]
            if len(matches) == 1:
                return ast.unparse(matches[0])
        raise


def extract_source_imports(fn: Any) -> list[str]:
    """Extract imports from the source file that are referenced in the function body.

    Returns a list of import statement strings, or [] on any failure.
    """
    # Unwrap decorated functions (e.g. Typer wraps callbacks)
    fn = inspect.unwrap(fn)

    try:
        source_file = inspect.getfile(fn)
    except (OSError, TypeError):
        return []

    try:
        module_tree = ast.parse(Path(source_file).read_bytes(), filename=source_file)
    except (OSError, SyntaxError):
        return []

    # One entry per bound name, so a statement importing several names can be
    # kept for one and dropped for another.
    import_nodes: list[tuple[ast.stmt, str]] = []
    namespace = getattr(fn, "__globals__", {})

    def collect(statements: list[ast.stmt], conditional: bool = False) -> None:
        for node in statements:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for split, bound in _split_aliases(node):
                    if conditional and not _conditional_import_matches(
                        split, bound, namespace
                    ):
                        continue
                    if isinstance(split, ast.ImportFrom) and split.level:
                        if not _conditional_import_matches(split, bound, namespace):
                            continue
                        package = namespace.get("__package__")
                        if not isinstance(package, str) or not package:
                            continue
                        try:
                            absolute = resolve_name(
                                "." * split.level + (split.module or ""), package
                            )
                        except ImportError:
                            continue
                        split.module = absolute
                        split.level = 0
                    import_nodes.append((split, bound))
            elif isinstance(node, ast.If):
                collect(node.body, True)
                collect(node.orelse, True)
            elif isinstance(node, (ast.Try, ast.TryStar)):
                collect(node.body, True)
                for handler in node.handlers:
                    collect(handler.body, True)
                collect(node.orelse, True)
                collect(node.finalbody, True)

    collect(module_tree.body)

    if not import_nodes:
        return []

    # Parse the function body to collect all Name references
    try:
        fn_source = textwrap.dedent(_callable_source(fn))
        fn_tree = ast.parse(fn_source)
    except (OSError, TypeError, SyntaxError):
        return []

    body_names: set[str] = set()
    for node in ast.walk(fn_tree):
        if isinstance(node, ast.Name):
            body_names.add(node.id)
        elif isinstance(node, ast.Attribute):
            # Capture top-level module name for `module.func()` patterns
            root = node
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name):
                body_names.add(root.id)

    # Quoted forward references are constants in the source AST, but target
    # frameworks resolve them against the generated module's globals later.
    annotation_nodes: list[ast.expr] = []
    for node in ast.walk(fn_tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            annotation_nodes.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                annotation_nodes.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            annotation_nodes.append(node.annotation)
    for annotation in annotation_nodes:
        body_names.update(_annotation_names(annotation))

    # Keep only imports whose bound name appears in body
    result: list[str] = []
    seen: set[str] = set()
    for node, bound_name in import_nodes:
        if bound_name in body_names:
            line = ast.unparse(node)
            if line not in seen:
                seen.add(line)
                result.append(line)

    return result


def _annotation_names(annotation: ast.AST, *, parse_strings: bool = True) -> set[str]:
    """Collect annotation globals without treating Literal values as types."""
    if isinstance(annotation, ast.Name):
        return {annotation.id}
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        if not parse_strings:
            return set()
        try:
            nested = ast.parse(annotation.value, mode="eval")
        except SyntaxError:
            return set()
        return _annotation_names(nested.body)
    if isinstance(annotation, ast.Subscript):
        names = _annotation_names(annotation.value, parse_strings=parse_strings)
        root = annotation.value
        subscript_name = (
            root.attr
            if isinstance(root, ast.Attribute)
            else (root.id if isinstance(root, ast.Name) else None)
        )
        elements = (
            list(annotation.slice.elts)
            if isinstance(annotation.slice, ast.Tuple)
            else [annotation.slice]
        )
        if subscript_name == "Literal":
            for element in elements:
                names.update(_annotation_names(element, parse_strings=False))
        elif subscript_name == "Annotated" and elements:
            names.update(_annotation_names(elements[0], parse_strings=True))
            for element in elements[1:]:
                names.update(_annotation_names(element, parse_strings=False))
        else:
            for element in elements:
                names.update(_annotation_names(element, parse_strings=parse_strings))
        return names
    names: set[str] = set()
    for child in ast.iter_child_nodes(annotation):
        names.update(_annotation_names(child, parse_strings=parse_strings))
    return names


def extract_support_definitions(fn: Any) -> list[str]:
    """Recover a bounded source closure from the callable's owning module."""
    from intpot.core.inspectors._support import extract_support_definitions as recover

    return recover(fn)


def extract_function_body(fn: Any) -> str | None:
    """Extract the body of a function, skipping the def line and docstring.

    Returns the dedented body lines as a single string, or None if
    the source cannot be retrieved (e.g. dynamically generated functions).
    """
    try:
        source = _callable_source(fn)
    except (OSError, TypeError, SyntaxError):
        return None

    try:
        source = textwrap.dedent(source)
        tree = ast.parse(source)
    except SyntaxError:
        return None

    if not tree.body or not isinstance(
        tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        return None

    func_node = tree.body[0]
    lines = source.splitlines()

    # Find the first real statement, skipping a leading docstring
    first_stmt = func_node.body[0]
    if (
        isinstance(first_stmt, ast.Expr)
        and isinstance(first_stmt.value, ast.Constant)
        and isinstance(first_stmt.value.value, str)
    ):
        if len(func_node.body) <= 1:
            return "pass"  # A docstring-only function is a deliberate no-op
        first_stmt = func_node.body[1]

    line_index = first_stmt.lineno - 1  # lineno is 1-indexed
    if line_index >= len(lines):
        return None

    # `def double(x): return x * 2` puts the body on the signature's own line, so
    # slicing whole lines would swallow the `def` and produce a nested function
    # that nothing ever calls. Anything before the statement on that line that
    # isn't indentation means the line is shared, so start at the statement.
    before_stmt = lines[line_index][: first_stmt.col_offset]
    if before_stmt.strip():
        body_lines = [
            lines[line_index][first_stmt.col_offset :],
            *lines[line_index + 1 :],
        ]
    else:
        body_lines = lines[line_index:]

    if not body_lines:
        return None

    body_text = textwrap.dedent("\n".join(body_lines))
    body_text = body_text.strip()
    return body_text if body_text else None
