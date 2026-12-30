"""Explicit text or Base64 capture for CLI commands forwarding to one package helper."""

from __future__ import annotations

import ast
from dataclasses import replace

from intpot.core.models import ApplicationSchema, SourceType, ToolSchema

# Only the child redirects streams. Import noise and stderr are not command results.
# The parent supplies a fixed call description and JSON values, never Python source.
_WORKER = """import contextlib, importlib, inspect, io, json, os, pathlib, sys

class Output(io.StringIO):
    def write(self, text):
        if self.tell() + len(text) > 1048576:
            raise ValueError("text limit exceeded")
        return super().write(text)

class BinaryOutput:
    def __init__(self):
        self.buffer = Buffer()
        self.mixed = False

    def flush(self):
        pass

    def write(self, text):
        self.mixed = True
        raise ValueError("unexpected text")

    def getvalue(self):
        import base64
        if self.mixed or self.buffer.overflow:
            raise ValueError("invalid binary output")
        return base64.b64encode(self.buffer.data).decode('ascii')

class Buffer(io.RawIOBase):
    def __init__(self):
        self.data = bytearray()
        self.overflow = False

    def writable(self):
        return True

    def write(self, data):
        view = memoryview(data).cast('B')
        if len(self.data) + len(view) > 1048576:
            self.overflow = True
            raise ValueError("byte limit exceeded")
        self.data.extend(view)
        return len(view)

def main():
    # Keep raw writes and inherited stdout out of the result channel.
    channel = os.fdopen(os.dup(1), 'wb')
    os.dup2(2, 1)
    module, name, kinds, values, binary, keywords = json.load(sys.stdin)
    with contextlib.redirect_stdout(None):
        helper = getattr(importlib.import_module(module), name)
        args = []
        for kind, value in zip(kinds, values, strict=True):
            if value is not None:
                if kind == "path":
                    value = pathlib.Path(value)
                elif kind:
                    value = getattr(importlib.import_module(kind[0]), kind[1])(value)
            args.append(value)
    if not inspect.isfunction(helper) or inspect.iscoroutinefunction(helper):
        raise TypeError("expected synchronous Python function")
    if binary and (inspect.isgeneratorfunction(helper) or inspect.isasyncgenfunction(helper)):
        raise TypeError("expected non-generator helper")
    out = BinaryOutput() if binary else Output()
    kwargs = {key: args[index] for key, index in keywords.items()}
    with contextlib.redirect_stdout(out):
        helper(*args[:len(args) - len(kwargs)], **kwargs)
    with channel:
        channel.write(json.dumps(out.getvalue()).encode('ascii'))

main()"""

_RUNNER = """async def _intpot_stdout(module, name, kinds, values, binary, keywords):
    import asyncio, builtins, json, subprocess, sys, tempfile
    def run():
        packet = json.dumps([module, name, kinds, values, binary, keywords], allow_nan=False).encode()
        with tempfile.TemporaryFile() as output:
            try:
                result = subprocess.run(
                    [sys.executable, '-P', '-X', 'utf8', '-c', WORKER],
                    input=packet, stdout=output, stderr=subprocess.DEVNULL, timeout=15,
                )
                if result.returncode or output.tell() > 12582915:
                    raise builtins.ValueError()
                output.seek(0)
                text = json.load(output)
                limit = 4 * ((1048576 + 2) // 3) if binary else 1048576
                if builtins.type(text) is not builtins.str or builtins.len(text) > limit:
                    raise builtins.ValueError()
                return text
            except (subprocess.SubprocessError, builtins.OSError, builtins.ValueError):
                mode = "binary" if binary else "text"
                raise builtins.RuntimeError(f"CLI {mode} capture failed") from None
    return await asyncio.to_thread(run)""".replace("WORKER", repr(_WORKER))


def _helper(tool: ToolSchema, binary: bool) -> tuple[str, str, dict[str, int]]:
    statements = ast.parse(tool.function_body or "").body
    if (
        tool.is_async
        or tool.support_definitions
        or len(statements) != 1
        or not isinstance(statements[0], ast.Expr)
        or not isinstance(statements[0].value, ast.Call)
    ):
        raise ValueError("Capture requires one synchronous imported helper call")
    call = statements[0].value
    names = [p.binding_name or p.name for p in tool.parameters]
    if (
        (call.keywords and not binary)
        or any(not isinstance(a, ast.Name) for a in call.args)
        or [a.id for a in call.args if isinstance(a, ast.Name)]
        != names[: len(call.args)]
        or not isinstance(call.func, ast.Attribute)
    ):
        raise ValueError("Capture requires positional forwarding in signature order")
    keywords = {}
    for keyword in call.keywords:
        if (
            keyword.arg is None
            or not isinstance(keyword.value, ast.Name)
            or keyword.value.id not in names
        ):
            raise ValueError("Capture requires direct keyword forwarding")
        keywords[keyword.arg] = names.index(keyword.value.id)
    if sorted(keywords.values()) != list(range(len(call.args), len(names))):
        raise ValueError("Capture requires forwarding every input exactly once")
    module = ast.unparse(call.func.value)
    if module.split(".")[0] in names or not any(
        isinstance(node, ast.Import)
        and any(alias.name == module and not alias.asname for alias in node.names)
        for source in tool.source_imports
        for node in ast.parse(source).body
    ):
        raise ValueError("Capture requires an explicit absolute module import")
    return module, call.func.attr, keywords


def _adapt(tool: ToolSchema, binary: bool) -> ToolSchema:
    module, name, keywords = _helper(tool, binary)
    kinds: list[tuple[str, str] | str | None] = []
    values = []
    for parameter in tool.parameters:
        arg = parameter.binding_name or parameter.name
        if arg == "_intpot_stdout":
            raise ValueError("Reserved capture binding")
        enum = parameter.string_enum
        if enum is not None and not enum.many:
            kinds.append((enum.module, enum.name))
            values.append(f"None if {arg} is None else {arg}.value")
        elif parameter.type_annotation in ("pathlib.Path", "pathlib.Path | None"):
            kinds.append("path")
            values.append(f"None if {arg} is None else {arg}.__fspath__()")
        elif enum is None and (
            parameter.plain_cli_scalar
            or (
                binary
                and parameter.type_annotation in ("list[str]", "Optional[list[str]]")
            )
        ):
            kinds.append(None)
            values.append(arg)
        else:
            raise ValueError(
                "Capture requires supported scalar inputs without custom parsers"
            )
    return replace(
        tool,
        is_async=True,
        return_type="str",
        source_imports=(),
        support_definitions=(_RUNNER,),
        function_body=(
            f"return await _intpot_stdout({module!r}, {name!r}, {kinds!r}, "
            f"[{', '.join(values)}], {binary!r}, {keywords!r})"
        ),
    )


def capture_schema(
    schema: ApplicationSchema, *, binary: bool = False
) -> ApplicationSchema:
    if schema.source_type != SourceType.CLI or schema.target_type is not None:
        raise ValueError("Capture requires an unprojected CLI source")
    if any(tool.name == "_intpot_stdout" for tool in schema.tools):
        raise ValueError("Reserved capture binding")
    return replace(schema, tools=tuple(_adapt(tool, binary) for tool in schema.tools))
