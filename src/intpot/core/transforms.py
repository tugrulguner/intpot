"""AST-based function body transformation between frameworks.

Handles the I/O boundary conversion:
- typer.echo(X) → return X
- returned values are printed by the generated CLI command wrapper
- return type annotation adjustment
- Framework-specific exit/error handling
"""

from __future__ import annotations

import ast
import copy
import textwrap
from collections.abc import Sequence
from dataclasses import replace
from types import CodeType

from intpot.core.models import ApplicationSchema, SourceType, ToolInfo, ToolSchema


class _GlobalBindingRewriter(ast.NodeTransformer):
    """Retarget aliases emitted by :func:`bind_global_name`."""

    def __init__(self, original: str, replacement: str) -> None:
        self.original = original
        self.replacement = replacement
        self.changed = False

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        value = node.value
        if not (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Attribute)
            and value.value.attr == "__globals__"
            and isinstance(value.value.value, ast.Lambda)
            and isinstance(value.slice, ast.Constant)
            and value.slice.value == self.original
        ):
            return node
        value.slice = ast.copy_location(ast.Constant(self.replacement), value.slice)
        self.changed = True
        return node


class _GlobalDeclarationRewriter(ast.NodeTransformer):
    """Make explicit self-reference globals close over the generated alias."""

    def __init__(self, name: str) -> None:
        self.name = name

    def visit_Global(self, node: ast.Global) -> ast.AST | None:
        names = [name for name in node.names if name != self.name]
        if not names:
            return None
        node.names = names
        return node


def bind_global_name(
    body: str,
    parameters: Sequence[str],
    original: str,
    replacement: str,
    *,
    is_async: bool = False,
    preserve_unmodified: bool = False,
) -> str:
    """Bind a renamed global without rewriting shadowed names in nested scopes."""
    try:
        body_tree = ast.parse(body)
    except SyntaxError:
        return body

    marker_rewriter = _GlobalBindingRewriter(original, replacement)
    marker_rewriter.visit(body_tree)
    if marker_rewriter.changed:
        ast.fix_missing_locations(body_tree)
        return ast.unparse(body_tree)
    if original == replacement:
        return body

    arguments = ", ".join(parameters)
    indented = textwrap.indent(body or "pass", "    ")
    declaration = "async def" if is_async else "def"
    source = f"{declaration} _intpot_tool({arguments}):\n{indented}\n"
    try:
        normalized_body = ast.unparse(body_tree)
        module_code = compile(source, "<intpot-tool>", "exec")
    except SyntaxError:
        return body
    function_code = next(
        code
        for code in module_code.co_consts
        if isinstance(code, CodeType) and code.co_name == "_intpot_tool"
    )

    if original in {*function_code.co_varnames, *function_code.co_cellvars}:
        return body if preserve_unmodified else normalized_body

    if not any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Load)
        and node.id == original
        for node in ast.walk(body_tree)
    ):
        return body if preserve_unmodified else normalized_body
    body_tree = _GlobalDeclarationRewriter(original).visit(body_tree)
    ast.fix_missing_locations(body_tree)
    normalized_body = ast.unparse(body_tree)
    lookup = f"(lambda: None).__globals__[{replacement!r}]"
    return f"{original} = {lookup}\n{normalized_body}"


def transform_tools(
    tools: list[ToolInfo],
    source: SourceType,
    target: SourceType,
) -> list[ToolInfo]:
    """Transform tool definitions from source framework conventions to target."""
    result = []
    for tool in tools:
        t = copy.deepcopy(tool)

        if t.function_body:
            t.function_body = _transform_body(
                t.function_body,
                source,
                target,
                tuple(p.binding_name or p.name for p in t.parameters),
            )
            if (
                target == SourceType.API
                and source != target
                and not _is_dict_type(tool.return_type)
            ):
                t.function_body = _wrap_returns_in_dict(t.function_body)

        # Pass the transformed tool: a CLI body's typer.echo() has become a
        # return by this point, and the annotation has to describe that.
        t.return_type = _target_return_type(t, source, target)
        result.append(t)
    return result


def transform_schema(
    schema: ApplicationSchema, target: SourceType
) -> ApplicationSchema:
    """Transform immutable tool behavior while sharing unchanged nested records."""
    transformed_tools = []
    changed = False
    for tool in schema.tools:
        function_body = tool.function_body
        if function_body:
            function_body = _transform_body(
                function_body,
                schema.source_type,
                target,
                tuple(p.binding_name or p.name for p in tool.parameters),
            )
            if (
                target is SourceType.API
                and schema.source_type is not target
                and not _is_dict_type(tool.return_type)
            ):
                function_body = _wrap_returns_in_dict(function_body)
        transformed_tool = replace(tool, function_body=function_body)
        return_type = _target_return_type(transformed_tool, schema.source_type, target)
        if function_body == tool.function_body and return_type == tool.return_type:
            transformed_tools.append(tool)
        else:
            transformed_tools.append(
                replace(
                    tool,
                    function_body=function_body,
                    return_type=return_type,
                )
            )
            changed = True
    if not changed:
        return schema
    return replace(schema, tools=tuple(transformed_tools))


def _is_dict_type(return_type: str) -> bool:
    """Whether an annotation already denotes a mapping FastAPI can serve as-is."""
    return return_type.lstrip("\"'").lower().startswith("dict")


def _target_return_type(
    tool: ToolInfo | ToolSchema, source: SourceType, target: SourceType
) -> str:
    """Determine the correct return type for the target framework."""
    if target == SourceType.CLI:
        # The generated command wrapper returns None, but its implementation
        # function preserves and prints the source function's returned value.
        return tool.return_type
    if target == SourceType.API:
        # FastAPI validates the response against this annotation, so it has to
        # describe every reachable output. Explicit values are wrapped into a
        # dict above; bare returns and normal fallthrough produce None.
        outcomes = _return_outcomes(tool.function_body or "")
        if "value" not in outcomes:
            return "None"
        if outcomes & {"none", "fallthrough"}:
            return "dict | None"
        return "dict"
    # MCP: preserve original if coming from MCP/API, use str from CLI
    if source == SourceType.CLI:
        return "str"
    return tool.return_type


def _transform_body(
    body: str,
    source: SourceType,
    target: SourceType,
    parameter_names: Sequence[str] = (),
) -> str:
    """Transform function body between framework conventions."""
    if source == target:
        return body

    if source == SourceType.CLI:
        return _from_cli(body, target, parameter_names)
    if source == SourceType.MCP:
        return _from_mcp(body, target)
    if source == SourceType.API:
        return _from_api(body, target)
    return body


# ---------------------------------------------------------------------------
# CLI → other
# ---------------------------------------------------------------------------


_ACCUMULATOR = "_intpot_output"


def _echo_statements(tree: ast.AST) -> list[ast.Expr]:
    """Every `typer.echo(...)` used as a statement, at any depth."""
    checker = _TyperEchoToReturn()
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and checker._is_typer_echo(node.value)
    ]


def _returns_the_last_thing_it_prints(tree: ast.Module) -> bool:
    """Whether turning `typer.echo` into `return` preserves what the body does.

    Only when there is exactly one echo and it is the final top-level statement.
    Anywhere else — inside a loop, a branch, or followed by more work — `return`
    exits early and the rest never runs, which silently changes the answer.
    """
    echoes = _echo_statements(tree)
    if len(echoes) != 1:
        return False
    return bool(tree.body) and tree.body[-1] is echoes[0]


def _mcp_terminal_echo(tree: ast.Module, parameter_names: Sequence[str]) -> ast.Module:
    """Keep the plain terminal echo's text consistent with its MCP str schema."""
    statement = tree.body[-1]
    assert isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
    call = statement.value
    occupied = set(parameter_names)
    occupied.update(node.id for node in ast.walk(tree) if isinstance(node, ast.Name))
    occupied.update(node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            occupied.update(node.names)
    aliases = []
    for base in ("_intpot_echo_builtins", "_intpot_echo_value"):
        while base in occupied:
            base += "_"
        occupied.add(base)
        aliases.append(base)
    module, value = aliases
    replacement = ast.parse(
        f"import builtins as {module}\n{value} = None\n"
        f"return '' if {value} is None else {module}.str({value})"
    ).body
    assignment = replacement[1]
    assert isinstance(assignment, ast.Assign)
    assignment.value = call.args[0] if call.args else ast.Constant(value="")
    tree.body[-1:] = replacement
    return tree


def _from_cli(
    body: str, target: SourceType, parameter_names: Sequence[str] = ()
) -> str:
    """Transform CLI body: typer.echo(X) → return X (MCP/API)."""
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return body

    if _echo_statements(tree) and not _returns_the_last_thing_it_prints(tree):
        new_tree = _accumulate_echoes(tree)
    elif target == SourceType.MCP and _returns_the_last_thing_it_prints(tree):
        new_tree = _mcp_terminal_echo(tree, parameter_names)
    else:
        transformer = _TyperEchoToReturn()
        new_tree = transformer.visit(tree)
    ast.fix_missing_locations(new_tree)

    # Also remove typer.Exit raises → convert to return/raise
    remover = _TyperExitTransformer(target)
    new_tree = remover.visit(new_tree)
    if target == SourceType.MCP:
        # A successful CLI command can be silent. Its MCP text contract still
        # requires a string after the command's effects have completed.
        new_tree = _EmptyMCPReturns().visit(new_tree)
        # A return inside a context manager need not leave the function:
        # __exit__ can raise and an outer manager can suppress that exception.
        # Only a terminal top-level return/raise proves no fallback is needed.
        if not new_tree.body or not isinstance(
            new_tree.body[-1], (ast.Return, ast.Raise)
        ):
            new_tree.body.append(ast.Return(value=ast.Constant(value="")))
    ast.fix_missing_locations(new_tree)

    return ast.unparse(new_tree)


class _EmptyMCPReturns(ast.NodeTransformer):
    """Map literal None returns only in the converted command's own scope."""

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        return node

    def visit_Return(self, node: ast.Return) -> ast.AST:
        if node.value is None or (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            return ast.copy_location(ast.Return(value=ast.Constant(value="")), node)
        return node


class _EchoToAccumulator(ast.NodeTransformer):
    """Replace typer.echo(X) with an append, and bare `return` with the join.

    A bare `return` in a CLI command means "stop here"; the output produced so
    far still has to come back, so it becomes the joined accumulator.
    """

    def __init__(self) -> None:
        self._checker = _TyperEchoToReturn()
        self._depth = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        if not self._checker._is_typer_echo(node.value):
            return node
        call = node.value
        assert isinstance(call, ast.Call)
        value = call.args[0] if call.args else ast.Constant(value="")
        appended = ast.parse(f"{_ACCUMULATOR}.append(None)").body[0]
        assert isinstance(appended, ast.Expr)
        assert isinstance(appended.value, ast.Call)
        appended.value.args = [value]
        return appended

    def visit_Return(self, node: ast.Return) -> ast.AST:
        # Only the converted function's own returns mean "hand back the output".
        # A nested function's return belongs to that function.
        if self._depth > 0 or node.value is not None:
            return node
        return _join_accumulator()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        # Descend anyway: an echo in a helper still has to stop being an echo,
        # or it survives into a module that never imports typer. Appending from
        # a nested scope needs no `nonlocal` — the list is only mutated.
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1
        return node

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]


def _join_accumulator() -> ast.stmt:
    return ast.parse(f"return '\\n'.join(str(_item) for _item in {_ACCUMULATOR})").body[
        0
    ]


def _accumulate_echoes(tree: ast.Module) -> ast.Module:
    """Collect everything the body prints and return it, in order.

    Rewriting each `typer.echo` into `return` independently was wrong the moment
    there was more than one of them: an echo inside a loop returned on the first
    iteration, so `for item in items: typer.echo(item)` yielded one item instead
    of all of them, with no error.
    """
    transformed = _EchoToAccumulator().visit(tree)
    prelude = ast.parse(f"{_ACCUMULATOR} = []").body[0]
    body = [prelude, *transformed.body]
    if not isinstance(body[-1], ast.Return):
        body.append(_join_accumulator())
    return ast.Module(body=body, type_ignores=[])


class _TyperEchoToReturn(ast.NodeTransformer):
    """Replace typer.echo(X) expression statements with return X."""

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        if self._is_typer_echo(node.value):
            call = node.value
            assert isinstance(call, ast.Call)
            if call.args:
                return ast.Return(value=call.args[0])
            return ast.Return(value=ast.Constant(value=""))
        return node

    def _is_typer_echo(self, node: ast.expr) -> bool:
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        # typer.echo(...)
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "echo"
            and isinstance(func.value, ast.Name)
            and func.value.id == "typer"
        ):
            return True
        # echo(...) — bare name in case of `from typer import echo`
        return isinstance(func, ast.Name) and func.id == "echo"


class _TyperExitTransformer(ast.NodeTransformer):
    """Convert raise typer.Exit(code) to appropriate target pattern."""

    def __init__(self, target: SourceType) -> None:
        self.target = target

    def _nested_scope(self, node: ast.AST) -> ast.AST:
        # A return here would exit the helper, not the command.
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Raise)
                and child.exc
                and self._is_typer_exit(child.exc)
            ):
                raise TypeError("Cannot convert nested typer.Exit or typer.Abort")
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _nested_scope

    def visit_Raise(self, node: ast.Raise) -> ast.AST:
        if node.exc and self._is_typer_exit(node.exc):
            call = node.exc
            assert isinstance(call, ast.Call)
            if isinstance(call.func, ast.Attribute) and call.func.attr == "Abort":
                call.func = ast.Name(id="RuntimeError", ctx=ast.Load())
                if not call.args and not call.keywords:
                    call.args = [ast.Constant(value="CLI command aborted")]
                return node
            success = ast.Return(value=None)
            match call.args, call.keywords:
                case [], []:
                    return success
                case [code], [] if not isinstance(code, ast.Starred):
                    pass
                case [], [ast.keyword(arg="code", value=code)]:
                    pass
                case _:
                    # Bind unpacked arguments once, including duplicate-key errors.
                    call.func = ast.parse("lambda code=0: code", mode="eval").body
                    code = call
            message = "CLI command failed"
            if isinstance(code, ast.Constant) and isinstance(code.value, int):
                if not code.value:
                    return success
                message = f"Exit code {code.value}"
            failure = ast.Raise(
                exc=ast.Call(
                    func=ast.Name(id="RuntimeError", ctx=ast.Load()),
                    args=[ast.Constant(value=message)],
                    keywords=[],
                ),
                cause=None,
            )
            if isinstance(code, ast.Constant) and isinstance(code.value, int):
                return failure
            # Evaluate the exit expression once; even a zero exit terminates.
            return ast.If(test=code, body=[failure], orelse=[success])
        return node

    def _is_typer_exit(self, node: ast.expr) -> bool:
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        return (
            isinstance(func, ast.Attribute)
            and func.attr in ("Exit", "Abort")
            and isinstance(func.value, ast.Name)
            and func.value.id == "typer"
        )


# ---------------------------------------------------------------------------
# MCP → other
# ---------------------------------------------------------------------------


def _from_mcp(body: str, target: SourceType) -> str:
    """MCP bodies already use return semantics supported by API and CLI output."""
    if target == SourceType.API:
        # MCP returns values, FastAPI returns values. Mostly compatible.
        return body

    if target == SourceType.CLI:
        # The CLI template's outer command prints the implementation result.
        # Rewriting return to echo here would destroy early-return semantics.
        return body

    return body


# ---------------------------------------------------------------------------
# API → other
# ---------------------------------------------------------------------------


def _from_api(body: str, target: SourceType) -> str:
    """API bodies already use return semantics supported by MCP and CLI output."""
    if target == SourceType.CLI:
        return body

    if target == SourceType.MCP:
        # API returns dicts/values, MCP returns values. Compatible.
        return body

    return body


_FALLTHROUGH = "fallthrough"
_VALUE_RETURN = "value"
_NONE_RETURN = "none"
_TERMINATE = "terminate"
_BREAK = "break"


def _then(
    first: set[str],
    second: set[str],
) -> set[str]:
    """Compose control-flow outcomes for two consecutive suites."""
    outcomes = first - {_FALLTHROUGH}
    if _FALLTHROUGH in first:
        outcomes.update(second)
    return outcomes


def _suite_outcomes(statements: list[ast.stmt]) -> set[str]:
    outcomes = {_FALLTHROUGH}
    for statement in statements:
        outcomes = _then(outcomes, _statement_outcomes(statement))
    return outcomes


def _statement_outcomes(statement: ast.stmt) -> set[str]:
    if isinstance(statement, ast.Return):
        return {_NONE_RETURN if statement.value is None else _VALUE_RETURN}
    if isinstance(statement, ast.Raise):
        return {_TERMINATE}
    if isinstance(statement, ast.Break):
        return {_BREAK}
    if isinstance(statement, ast.If):
        otherwise = (
            _suite_outcomes(statement.orelse) if statement.orelse else {_FALLTHROUGH}
        )
        return _suite_outcomes(statement.body) | otherwise
    if isinstance(statement, ast.Match):
        outcomes: set[str] = set()
        exhaustive = False
        for case in statement.cases:
            outcomes.update(_suite_outcomes(case.body))
            if (
                case.guard is None
                and isinstance(case.pattern, ast.MatchAs)
                and case.pattern.pattern is None
            ):
                # Both ``case _:`` and an unguarded capture pattern match every
                # remaining value, so control cannot miss every case.
                exhaustive = True
        if not exhaustive:
            outcomes.add(_FALLTHROUGH)
        return outcomes
    if isinstance(statement, (ast.For, ast.AsyncFor, ast.While)):
        body = _suite_outcomes(statement.body)
        outcomes = body - {_FALLTHROUGH, _BREAK}

        # A break skips the else suite and continues after the loop.
        if _BREAK in body:
            outcomes.add(_FALLTHROUGH)

        # For-loops may be empty, and non-constant while conditions may be false.
        # Normal exhaustion runs the else suite before continuing. A literal
        # ``while True`` has no normal-exhaustion path.
        is_infinite_while = (
            isinstance(statement, ast.While)
            and isinstance(statement.test, ast.Constant)
            and statement.test.value is True
        )
        if not is_infinite_while:
            outcomes.update(
                _suite_outcomes(statement.orelse)
                if statement.orelse
                else {_FALLTHROUGH}
            )
        return outcomes
    if isinstance(statement, (ast.With, ast.AsyncWith)):
        outcomes = _suite_outcomes(statement.body)
        if _TERMINATE in outcomes:
            # A context manager may suppress an exception raised by its body,
            # in which case execution continues after the with statement.
            outcomes.add(_FALLTHROUGH)
        return outcomes
    if isinstance(statement, (ast.Try, ast.TryStar)):
        normal = _suite_outcomes(statement.body)
        if statement.orelse:
            normal = _then(normal, _suite_outcomes(statement.orelse))
        outcomes = normal
        for handler in statement.handlers:
            outcomes |= _suite_outcomes(handler.body)
        if statement.finalbody:
            final = _suite_outcomes(statement.finalbody)
            outcomes = (final - {_FALLTHROUGH}) | (
                outcomes if _FALLTHROUGH in final else set()
            )
        return outcomes
    # Nested definitions and ordinary statements complete normally. In
    # particular, returns inside a nested function do not describe this body.
    return {_FALLTHROUGH}


def _return_outcomes(body: str) -> set[str]:
    """Find reachable value, None, and fallthrough outcomes for a body."""
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return {_FALLTHROUGH}
    return _suite_outcomes(tree.body)


def _wrap_returns_in_dict(body: str) -> str:
    """Wrap `return X` as `return {'result': X}` for FastAPI targets.

    A converted handler is annotated `-> dict`, and FastAPI validates the
    response against that annotation. Returning the source function's raw
    scalar produced a ResponseValidationError on every call.
    """
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return body

    new_tree = _WrapReturnInDict().visit(tree)
    ast.fix_missing_locations(new_tree)
    return ast.unparse(new_tree)


class _WrapReturnInDict(ast.NodeTransformer):
    """Replace `return X` with `return {'result': X}` at the body's own scope."""

    def __init__(self) -> None:
        self._depth = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self._depth += 1
        result = self.generic_visit(node)
        self._depth -= 1
        return result

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Return(self, node: ast.Return) -> ast.AST:
        if self._depth > 0 or node.value is None:
            return node
        if isinstance(node.value, ast.Dict):
            return node  # already a mapping — don't nest it
        return ast.Return(
            value=ast.Dict(keys=[ast.Constant(value="result")], values=[node.value])
        )
