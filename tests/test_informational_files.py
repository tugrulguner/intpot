import asyncio
import os
import runpy
import sys

import pytest
from typer.testing import CliRunner

import intpot
from intpot.core.callbacks import UnsupportedCLIParameterCallbackError


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_information_or_file(
    tmp_source, monkeypatch, target, eager_callback_annotations
):
    path = tmp_source("""from pathlib import Path
from typing import Optional
import typer
app = typer.Typer()
def info(value: bool):
    if value:
        print("VERSION")
        raise typer.Exit()
@app.command()
def convert(source: list[str], output: Path = typer.Option(...),
            tags: Optional[list[str]] = typer.Option(None),
            extra: Optional[Path] = typer.Option(None),
            base: Path = typer.Option("local"),
            version: bool = typer.Option(False, callback=info, is_eager=True)):
    assert version is None
    assert base.name == "local"
    if source == ["missing"]:
        raise typer.Abort()
    output.write_text("|".join(source + (tags or []) + ([extra.name] if extra else [])))
""")
    (path.parent / "__init__.py").write_text("")
    monkeypatch.setenv("PYTHONPATH", str(path.parent.parent))
    app = intpot.load(path)
    output = path.parent / "result"
    args = ["b", "a", "b", "--output", str(output), "--tags", "c", "--extra", "d"]
    native = CliRunner().invoke(app.app, args)
    assert native.exit_code == 0, native.output
    expected = output.read_text()
    assert expected == "b|a|b|c|d"
    output.unlink()
    aborted = CliRunner().invoke(app.app, ["missing", "--output", str(output)])
    assert aborted.exit_code == 1
    dest = path.parent / f"consumer_{target}.py"
    with pytest.raises(UnsupportedCLIParameterCallbackError):
        app.write(dest, target)
    assert not dest.exists()
    app.write(dest, target, callback_policy="exclusive-informational")
    ordinary = dict(source=["b", "a", "b"], output=str(output), tags=["c"], extra="d")
    info = dict(version=True, source=[], output=str(output))
    invalid = dict(source=[], output=str(output))
    missing = dict(source=["missing"], output=str(output))
    if target == "api":
        from fastapi.testclient import TestClient

        web = runpy.run_path(str(dest))["app"]
        with TestClient(web, raise_server_exceptions=False) as client:
            assert client.post("/convert", json=invalid).status_code == 422
            assert client.post("/convert", json=missing).status_code == 500
            assert client.post("/convert", json=info).json() == {"result": "VERSION\n"}
            assert not output.exists()
            result = client.post("/convert", json=ordinary)
            assert result.status_code == 200 and result.json() is None
    else:
        from fastmcp import Client
        from fastmcp.client.transports import PythonStdioTransport

        async def run():
            from mcp.shared import exceptions as sdk_errors

            sdk_error = getattr(sdk_errors, "MCPError", None) or sdk_errors.McpError
            transport = PythonStdioTransport(
                dest, python_cmd=sys.executable, env=dict(os.environ)
            )
            async with Client(transport) as client:
                try:
                    rejected = await client.call_tool(
                        "convert", invalid, raise_on_error=False
                    )
                except sdk_error as error:
                    assert getattr(error, "error", error).code == -32602
                else:
                    assert rejected.is_error
                failure = await client.call_tool(
                    "convert", missing, raise_on_error=False
                )
                assert failure.is_error
                result = await client.call_tool("convert", info)
                assert result.content[0].text == "VERSION\n"
                assert not output.exists()
                await client.call_tool("convert", ordinary)

        asyncio.run(run())
    assert output.read_text() == expected


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_abort_survives_runtime_error_handler(tmp_source, target):
    from fastapi.testclient import TestClient
    from fastmcp import Client
    from fastmcp.client.transports import PythonStdioTransport

    path = tmp_source("""from pathlib import Path
import typer
app = typer.Typer()
@app.command()
def export(source: str, output: Path):
    try:
        if source == "missing":
            raise typer.Abort()
        raise RuntimeError("recoverable")
    except RuntimeError as error:
        if isinstance(error, typer.Abort):
            raise
        output.write_text(str(error))
""")
    app = intpot.load(path)
    output = path.parent / "fallback"
    missing = dict(source="missing", output=str(output))
    retry = dict(source="retry", output=str(output))
    runner = CliRunner()
    assert runner.invoke(app.app, list(missing.values())).exit_code == 1
    assert not output.exists()
    assert runner.invoke(app.app, list(retry.values())).exit_code == 0
    assert output.read_text() == "recoverable"
    output.unlink()

    server = app.write(path.parent / f"consumer_{target}.py", target)
    if target == "api":
        web = runpy.run_path(str(server))["app"]
        with TestClient(web, raise_server_exceptions=False) as client:
            assert client.post("/export", json=missing).status_code == 500
            assert not output.exists()
            assert client.post("/export", json=retry).status_code == 200
            assert output.read_text() == "recoverable"
        return

    async def run():
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with Client(transport) as client:
            result = await client.call_tool("export", missing, raise_on_error=False)
            assert result.is_error
            assert not output.exists()
            await client.call_tool("export", retry)
            assert output.read_text() == "recoverable"

    asyncio.run(run())


def test_registry_keys(tmp_source, monkeypatch):
    from fastapi.testclient import TestClient
    from fastmcp import Client

    from intpot.converter import MissingBindingError

    path = tmp_source("""import typer
from .catalog import Options
app = typer.Typer()
choices = Options.names()
@app.command()
def render(text: str):
    typer.echo(text + ': ' + ', '.join(choices))
""")
    (path.parent / "__init__.py").write_text("")
    (path.parent / "catalog.py").write_text("""class Base:
    @classmethod
    def names(cls):
        return list(cls.registry.keys())
class Options(Base):
    registry = {'b': 1, 'a': 2}
""")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    assert CliRunner().invoke(app.app, ["native"]).stdout.strip() == "native: b, a"
    with pytest.raises(MissingBindingError, match="choices"):
        app.to_api()
    bound = app.with_source_bindings(module, recover_helpers=True)
    web = runpy.run_path(str(bound.write(path.parent / "web.py", "api")))
    server = runpy.run_path(str(bound.write(path.parent / "server.py", "mcp")))
    assert web["choices"] is server["choices"] is module.choices
    with TestClient(web["app"]) as client:
        assert client.post("/render", json="http").json() == {"result": "http: b, a"}

    async def run():
        async with Client(server["mcp"]) as client:
            result = await client.call_tool("render", {"text": "mcp"})
            assert result.content[0].text == "mcp: b, a"

    asyncio.run(run())
    for changed in (["a", "b"], ["b"], ["b", "a", "c"], ("b", "a")):
        with monkeypatch.context() as m:
            m.setattr(module, "choices", changed)
            with pytest.raises(ValueError):
                app.with_source_bindings(module, recover_helpers=True)
    monkeypatch.setattr(module.Options, "names", classmethod(lambda cls: pytest.fail()))
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)


@pytest.mark.parametrize(
    "variant",
    [
        "custom lookup",
        "shadow",
        "mutating",
        "ambiguous",
        "mapping",
        "descriptor",
        "foreign",
        "computed",
    ],
)
def test_refuse_uncertain_registry(tmp_source, variant):
    catalog = """class Options:
    registry = {'a': 1}
    @classmethod
    def names(cls):
        return list(cls.registry.keys())
"""
    extra = ""
    if variant == "custom lookup":
        catalog = """class Meta(type):
    def __getattribute__(self, key):
        return super().__getattribute__(key)
""" + catalog.replace("class Options:", "class Options(metaclass=Meta):")
    elif variant == "shadow":
        catalog = "list = lambda x: ['a']\n" + catalog
    elif variant == "mutating":
        catalog += "Options.registry['b'] = 2\n"
        extra = "Options.registry.pop('b')"
    elif variant == "ambiguous":
        extra = "if False: choices = []"
    elif variant == "mapping":
        catalog = "class Mapping(dict): pass\n" + catalog.replace(
            "{'a': 1}", "Mapping(a=1)"
        )
    elif variant == "descriptor":
        catalog = (
            catalog.replace("@classmethod", "@staticmethod")
            .replace("names(cls)", "names()")
            .replace("cls.registry", "Options.registry")
        )
    elif variant == "foreign":
        extra = "class Options: pass"
    else:
        catalog = catalog.replace("return list", "return sorted")
    path = tmp_source(f"""import typer
from .catalog import Options
app = typer.Typer()
choices = Options.names()
{extra}
@app.command()
def render():
    typer.echo(', '.join(choices))
""")
    (path.parent / "__init__.py").write_text("")
    (path.parent / "catalog.py").write_text(catalog)
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)
    app.with_source_bindings(module, "choices")


def _console_app(tmp_source, declaration, use="audit.print(text)"):
    path = tmp_source(f"""import typer
from rich.console import Console
app = typer.Typer()
{declaration}
@app.command()
def render(text: str):
    {use}
    typer.echo('ok')
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    return (
        app,
        sys.modules[app.app.registered_commands[0].callback.__module__],
        path.parent,
    )


@pytest.mark.parametrize(
    "route",
    [
        "jupyter",
        "missing",
        "_buffer",
        "_buffer_index",
        "__enter__",
        "__exit__",
        "_enter_buffer",
        "_exit_buffer",
        "_check_buffer",
        "_write_buffer",
        "_render_buffer",
    ],
)
def test_stderr_console_requires_verified_dispatch(tmp_source, monkeypatch, route):
    from intpot.converter import MissingBindingError

    app, module, root = _console_app(
        tmp_source,
        "audit = Console(stderr=True)\nlabels = dict(prefix='note')",
        "audit.print(labels['prefix'], text)",
    )
    if route == "jupyter":
        monkeypatch.setattr(module.audit, "is_jupyter", True)
    elif route == "missing":
        monkeypatch.delitem(vars(module.audit), "is_jupyter")
    else:

        def sink(*args, **kwargs):
            pytest.fail("inspection dispatched console output")

        if route in ("_buffer", "_buffer_index"):
            monkeypatch.setattr(module.Console, route, property(sink))
        else:
            monkeypatch.setattr(module.Console, route, sink)

    # Bind an unrelated global so both generators can separately exercise
    # refusal after opt-in recovery, just as in a partially bound application.
    recovered = app.with_source_bindings(module, "labels", recover_helpers=True)
    explicit = app.with_source_bindings(module, "labels", "audit", recover_helpers=True)
    for target in ("api", "mcp"):
        destination = root / f"{target}.py"
        with pytest.raises(MissingBindingError, match="audit"):
            recovered.write(destination, target)
        assert not destination.exists()
        assert explicit.write(destination, target).is_file()


def test_stderr_console(tmp_source, capsys, monkeypatch):
    from fastapi.testclient import TestClient
    from fastmcp import Client

    from intpot.converter import MissingBindingError

    app, module, root = _console_app(tmp_source, "audit = Console(stderr=True)")
    native = CliRunner().invoke(app.app, ["native"])
    assert native.exit_code == 0 and "native" in native.stderr
    with pytest.raises(MissingBindingError, match="audit"):
        app.to_api()
    with monkeypatch.context() as m:
        m.setattr(
            module.Console,
            "__init__",
            lambda *a, **kw: pytest.fail("constructor rerun"),
        )
        bound = app.with_source_bindings(module, recover_helpers=True)
    explicit = app.with_source_bindings(module, "audit")
    assert bound.to_api() == explicit.to_api()
    assert bound.to_mcp() == explicit.to_mcp()
    web = runpy.run_path(str(bound.write(root / "web.py", "api")))
    server = runpy.run_path(str(bound.write(root / "server.py", "mcp")))
    assert web["audit"] is server["audit"] is module.audit
    with TestClient(web["app"]) as client:
        assert client.post("/render", json="web-note").json() == {"result": "ok"}

    async def run():
        async with Client(server["mcp"]) as client:
            result = await client.call_tool("render", {"text": "mcp-note"})
            assert result.content[0].text == "ok"

    asyncio.run(run())
    captured = capsys.readouterr()
    for message in ("web-note", "mcp-note"):
        assert message in captured.err and message not in captured.out
    for key, value in (
        ("_file", sys.stdout),
        ("stderr", False),
        ("record", True),
        ("quiet", True),
        ("print", pytest.fail),
        ("_render_hooks", [object()]),
        ("_live_stack", [object()]),
    ):
        with monkeypatch.context() as m:
            m.setitem(vars(module.audit), key, value)
            with pytest.raises(ValueError):
                app.with_source_bindings(module, recover_helpers=True)
    assert (
        app.with_source_bindings(module, recover_helpers=True).to_api()
        == explicit.to_api()
    )
    for key, replacement in (("print", pytest.fail), ("file", property(pytest.fail))):
        with monkeypatch.context() as m:
            m.setattr(module.Console, key, replacement)
            with pytest.raises(ValueError):
                app.with_source_bindings(module, recover_helpers=True)
    monkeypatch.setattr(
        module, "audit", type("Custom", (module.Console,), {})(stderr=True)
    )
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)


@pytest.mark.parametrize(
    "declaration,use",
    [
        ("audit = Console()", "audit.print(text)"),
        ("audit = Console(stderr=True, width=40)", "audit.print(text)"),
        ("audit = Console(stderr=bool(1))", "audit.print(text)"),
        ("audit = Console(stderr=True)\nif False: audit = None", "audit.print(text)"),
        ("audit = Console(stderr=True)\nif False: Console = None", "audit.print(text)"),
        ("audit = Console(stderr=True)", "audit.log(text)"),
        ("audit = Console(stderr=True)", "typer.echo(audit)"),
        ("audit = Console(stderr=True)", "audit.print(text); audit.clear()"),
    ],
)
def test_uncertain_stderr_console(tmp_source, declaration, use):
    app, module, _ = _console_app(tmp_source, declaration, use)
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)
    assert app.with_source_bindings(module, "audit").to_api()


def test_recover_module_logger(tmp_source, monkeypatch, caplog):
    import logging

    from fastapi.testclient import TestClient
    from fastmcp import Client

    from intpot.converter import MissingBindingError

    path = tmp_source("""import logging
import typer
app = typer.Typer()
audit = logging.getLogger(__name__)
@app.command()
def render(text: str):
    audit.warning('received %s', text)
    typer.echo(text)
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    with pytest.raises(MissingBindingError, match="audit"):
        app.to_api()
    assert CliRunner().invoke(app.app, ["native"]).exit_code == 0
    bound = app.with_source_bindings(module, recover_helpers=True)
    web = runpy.run_path(str(bound.write(path.parent / "web.py", "api")))
    server = runpy.run_path(str(bound.write(path.parent / "server.py", "mcp")))
    assert web["audit"] is server["audit"] is module.audit
    with TestClient(web["app"]) as client:
        assert client.post("/render", json="http").json() == {"result": "http"}

    async def run():
        async with Client(server["mcp"]) as client:
            result = await client.call_tool("render", {"text": "mcp"})
            assert result.content[0].text == "mcp"

    asyncio.run(run())
    assert [r.getMessage() for r in caplog.records if r.name == module.__name__] == [
        "received native",
        "received http",
        "received mcp",
    ]
    monkeypatch.setattr(module, "audit", logging.Logger(module.__name__))
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)


@pytest.mark.parametrize(
    "declaration",
    [
        "audit = logging.getLogger('other')",
        "audit = logging.Logger(__name__)",
        "if True: audit = logging.getLogger(__name__)",
        "audit = logging.getLogger(__name__)\nif False: audit = None",
        "factory = logging.getLogger\naudit = factory(__name__)",
        "audit = logging.getLogger(__name__)\nif False: logging = None",
    ],
)
def test_ambiguous_logger_stays_explicit(tmp_source, declaration):
    path = tmp_source(f"""import logging
import typer
app = typer.Typer()
{declaration}
@app.command()
def show():
    typer.echo(audit.name)
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    with pytest.raises(ValueError, match="distinct CLI globals"):
        app.with_source_bindings(module, recover_helpers=True)
    assert app.with_source_bindings(module, "audit").to_api()


def test_recover_parameter_enum(tmp_source, monkeypatch):
    from dataclasses import replace
    from enum import Enum

    from fastapi.testclient import TestClient
    from fastmcp import Client

    from intpot.converter import MissingBindingError

    path = tmp_source("""from enum import Enum
import typer
app = typer.Typer()
class Mode(str, Enum):
    ON = 'on'
    OFF = 'off'
@app.command()
def render(mode: Mode):
    typer.echo('yes' if mode is Mode.ON else 'no')
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    assert CliRunner().invoke(app.app, ["on"]).output.strip() == "yes"
    with pytest.raises(MissingBindingError, match="Mode"):
        app.to_api()
    bound = app.with_source_bindings(module, recover_helpers=True)
    explicit = app.with_source_bindings(module, "Mode", recover_helpers=True)
    assert bound.to_api() == explicit.to_api()
    api = bound.write(path.parent / "generated.py", "api")
    with TestClient(runpy.run_path(str(api))["app"]) as client:
        assert client.post("/render", json="on").json() == {"result": "yes"}
        assert client.post("/render", json="bad").status_code == 422
    server = bound.write(path.parent / "consumer.py", "mcp")

    async def run():
        async with Client(runpy.run_path(str(server))["mcp"]) as client:
            result = await client.call_tool("render", {"mode": "on"})
            assert result.content[0].text == "yes"

    asyncio.run(run())
    tool = app.schema.tools[0]
    param = tool.parameters[0]
    assert param.string_enum is not None
    copied = replace(param, string_enum=replace(param.string_enum))
    detached = app.select("render")
    detached.__dict__["schema"] = replace(
        app.schema, tools=(replace(tool, parameters=(copied,)),)
    )
    with pytest.raises(ValueError):
        detached.with_source_bindings(module, recover_helpers=True)
    replacement = Enum(
        "Mode", {"ON": "on", "OFF": "off"}, type=str, module=module.__name__
    )
    monkeypatch.setattr(module, "Mode", replacement)
    with pytest.raises((TypeError, ValueError)):
        app.with_source_bindings(module, recover_helpers=True)
    with pytest.raises(TypeError, match="identity"):
        bound.to_api()


def test_recover_package_helpers(tmp_source, monkeypatch):
    from fastapi.testclient import TestClient
    from fastmcp import Client
    from fastmcp.client.transports import PythonStdioTransport

    from intpot.converter import MissingBindingError

    path = tmp_source("""import typer
app = typer.Typer()
prefixes = list(['original'])
def decorate(text):
    return prefixes[0] + text
@app.command()
def render(text: str):
    typer.echo(decorate(text))
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    native = CliRunner().invoke(app.app, ["!"])
    assert native.exit_code == 0 and native.output.strip() == "original!"
    with pytest.raises(MissingBindingError):
        app.to_api()
    adapted = app.with_source_bindings(module, recover_helpers=True)
    assert adapted.schema.tools[0].source_imports[-1] == (
        f"from {module.__name__} import decorate"
    )
    api = adapted.write(path.parent / "generated.py", "api")
    with TestClient(runpy.run_path(str(api))["app"]) as client:
        assert client.post("/render", json="!").json() == {"result": "original!"}
    mcp = adapted.write(path.parent / "consumer.py", "mcp")
    monkeypatch.setenv("PYTHONPATH", str(path.parent.parent))

    async def run():
        transport = PythonStdioTransport(
            mcp, python_cmd=sys.executable, env=dict(os.environ)
        )
        async with Client(transport) as client:
            result = await client.call_tool("render", {"text": "!"})
            assert result.content[0].text == "original!"

    asyncio.run(run())
    with pytest.raises(MissingBindingError):
        app.to_mcp()
    monkeypatch.setattr(module, "decorate", lambda text: text)
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)


def test_default_factory_not_replayed(tmp_source):
    path = tmp_source("""import typer
app = typer.Typer()
calls = []
def factory():
    calls.append('called')
    return '!'
def decorate(text, suffix=factory()):
    return text + suffix
@app.command()
def render(text: str):
    typer.echo(decorate(text))
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    assert module.calls == ["called"]
    with pytest.raises(ValueError):
        app.with_source_bindings(module, recover_helpers=True)
    assert module.calls == ["called"]


def test_package_helper_defaults(tmp_source, monkeypatch):
    from fastapi.testclient import TestClient
    from fastmcp import Client

    from intpot.converter import MissingBindingError

    path = tmp_source("""from enum import Enum
import typer
app = typer.Typer()
prefixes = list(['original'])
class Style(str, Enum):
    SHORT = 'short'
    LONG = 'long'
def decorate(text, flag=False, style=Style.SHORT, *, marks=('!', -1), tag=None):
    assert style is Style.SHORT and flag is False and tag is None
    return prefixes[0] + text + marks[0]
@app.command()
def render(text: str):
    typer.echo(decorate(text))
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    native = CliRunner().invoke(app.app, ["x"])
    assert native.exit_code == 0 and native.output.strip() == "originalx!"
    with pytest.raises(MissingBindingError, match="decorate"):
        app.to_api()
    bound = app.with_source_bindings(module, recover_helpers=True)
    web = runpy.run_path(str(bound.write(path.parent / "web.py", "api")))
    server = runpy.run_path(str(bound.write(path.parent / "server.py", "mcp")))
    assert web["decorate"] is server["decorate"] is module.decorate
    with TestClient(web["app"]) as client:
        assert client.post("/render", json="x").json() == {"result": "originalx!"}

    async def run():
        async with Client(server["mcp"]) as client:
            result = await client.call_tool("render", {"text": "x"})
            assert result.content[0].text == "originalx!"

    asyncio.run(run())
    for attr, value in [
        ("__defaults__", (0, module.Style.SHORT)),
        ("__defaults__", (False, "short")),
        ("__defaults__", (False, module.Style.LONG)),
        ("__defaults__", (False,)),
        ("__kwdefaults__", {"marks": ("!", -1.0), "tag": None}),
        ("__kwdefaults__", {"marks": ("!", -1)}),
    ]:
        with monkeypatch.context() as ctx:
            ctx.setattr(module.decorate, attr, value)
            with pytest.raises(ValueError):
                app.with_source_bindings(module, recover_helpers=True)


@pytest.mark.parametrize(
    "definition",
    [
        "def helper(text, suffix=['!']): return state[0] + text + suffix[0]",
        "def helper(text, *, suffix=str('!')): return state[0] + text + suffix",
        "def helper(text, suffix=1+2): return state[0] + text",
        "from enum import Enum\nclass Mode(str, Enum): A='x'; B='x'\n"
        "def helper(text, mode=Mode.A): return state[0] + text",
        "from enum import Enum\nclass Mode(str, Enum): A='x'\n"
        "if False: Mode = None\ndef helper(text, mode=Mode.A): return state[0] + text",
        "def helper(text, suffix=({},)): return state[0] + text",
        "def helper(text, suffix='!'): return state[0] + text\nhelper.__defaults__ = ('?',)",
        "@identity\ndef helper(text): return state[0] + text",
        "def helper(text): return state[0] + text\nif False: helper = None",
        "if True:\n    def helper(text): return state[0] + text",
    ],
)
def test_uncertain_helper_remains_missing(tmp_source, definition):
    from intpot.converter import MissingBindingError

    path = tmp_source(f"""import typer
app = typer.Typer()
state = list(['prefix'])
def identity(fn): return fn
{definition}
@app.command()
def render(text: str):
    typer.echo(state[0] + helper(text))
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    partial = app.with_source_bindings(module, "state", recover_helpers=True)
    for target in ("api", "mcp"):
        dest = path.parent / "out" / f"{target}_app.py"
        with pytest.raises(MissingBindingError, match="helper"):
            partial.write(dest, target, allow_scaffold=True)
        assert not dest.parent.exists()


def test_explicit_source_bindings(tmp_source):
    from fastapi.testclient import TestClient

    from intpot.converter import MissingBindingError

    path = tmp_source("""import typer
app = typer.Typer()
prefixes = list(['original'])
@app.command()
def render(text: str):
    typer.echo(prefixes[0] + text)
""")
    (path.parent / "__init__.py").write_text("")
    app = intpot.load(path)
    module = sys.modules[app.app.registered_commands[0].callback.__module__]
    with pytest.raises(MissingBindingError):
        app.to_api()
    adapted = app.with_source_bindings(module, "prefixes")
    for name in ("typer", "missing", "prefixes; pass", "app"):
        with pytest.raises(ValueError):
            app.with_source_bindings(module, name)
    with pytest.raises(ValueError):
        app.with_source_bindings(intpot, "prefixes")
    with pytest.raises(MissingBindingError):
        app.to_mcp()
    api = adapted.write(path.parent / "generated.py", "api")
    with TestClient(runpy.run_path(str(api))["app"]) as client:
        assert client.post("/render", json="!").json() == {"result": "original!"}
    path.write_text(path.read_text() + "\n# changed\n")
    with pytest.raises(ValueError):
        app.with_source_bindings(module, "prefixes")
