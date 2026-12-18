"""Required path lists retain order and cardinality through both CLI inspectors."""

import asyncio
import runpy
import sys

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from typer.testing import CliRunner

import intpot


def load_paths(tmp_path, declaration):
    source = tmp_path / "paths.py"
    source.write_text(f"""from pathlib import Path as File
from typing import Annotated
import typer
app = typer.Typer()
@app.command()
def join(paths: {declaration}, output: File = typer.Option(...)):
    exit_code = int(paths[0].name == "bad")
    if exit_code:
        raise typer.Exit(code=exit_code)
    output.write_text('|'.join(p.read_text() for p in paths))
""")
    return intpot.load(source)


def fail_tree():
    raise RuntimeError("force registered fallback")


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize(
    "declaration",
    [
        "list[File]",
        "list[Annotated[File, typer.Argument(exists=True, dir_okay=False, resolve_path=True)]]",
    ],
)
def test_required_paths(tmp_path, monkeypatch, fallback, declaration):
    loaded = load_paths(tmp_path, declaration)
    first, second = tmp_path / "first file", tmp_path / "second"
    first.write_text("A")
    second.write_text("B")
    paths = [str(second), str(first), str(second)]
    output = tmp_path / "result"
    option = ["--output", str(output)]
    runner = CliRunner()
    bad = tmp_path / "bad"
    bad.write_text("invalid")
    assert runner.invoke(loaded.app, [str(bad), *option]).exit_code == 1
    assert runner.invoke(loaded.app, option).exit_code != 0
    assert not output.exists()
    native = runner.invoke(loaded.app, [*paths, *option])
    assert native.exit_code == 0, native.exception
    assert output.read_text() == "B|A|B"
    output.unlink()
    if fallback:
        monkeypatch.setattr(loaded.app, "_get_command", fail_tree, raising=False)
    selected = loaded.select("join")
    parameter = selected.schema.tools[0].parameters[0]
    assert parameter.type_annotation == "list[pathlib.Path]"
    assert parameter.required and parameter.minimum_items == 1
    api = selected.write(tmp_path / "api.py", "api")
    server = selected.write(tmp_path / "server.py", "mcp")
    base = {"output": str(output)}
    valid = {**base, "paths": paths}
    invalid = [base, *({**base, "paths": v} for v in ([], None, [None], str(first)))]
    rejected = {**base, "paths": [str(bad)]}
    with TestClient(
        runpy.run_path(str(api))["app"], raise_server_exceptions=False
    ) as http:
        for payload in invalid:
            assert http.post("/join", json=payload).status_code == 422
            assert not output.exists()
        assert http.post("/join", json=rejected).status_code == 500
        assert not output.exists()
        assert http.post("/join", json=valid).status_code == 200
        assert output.read_text() == "B|A|B"
        output.unlink()

    async def exercise():
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with Client(transport) as client:
            (tool,) = await client.list_tools()
            schema = getattr(tool, "input_schema", None) or tool.inputSchema
            assert schema["properties"]["paths"]["minItems"] == 1
            for payload in [*invalid, rejected]:
                result = await client.call_tool("join", payload, raise_on_error=False)
                assert result.is_error and not output.exists()
            await client.call_tool("join", valid)
            assert output.read_text() == "B|A|B"

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "code", ["status()", "code=status()", "**{'code': status()}", "*[status()]"]
)
def test_computed_exit_runs_once_and_terminates(tmp_path, code):
    source = tmp_path / "exit_status.py"
    source.write_text(f"""from pathlib import Path
import typer
app = typer.Typer()
@app.command()
def finish(output: Path, value: int):
    def status():
        with output.open('a') as stream:
            stream.write('called')
        return value
    raise typer.Exit({code})
    output.write_text('unreachable')
""")
    loaded = intpot.load(source)
    api = loaded.write(tmp_path / "exit_api.py", "api")
    server = loaded.write(tmp_path / "exit_mcp.py", "mcp")
    app = runpy.run_path(str(api))["app"]

    async def exercise():
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with Client(transport) as client:
            for value in (0, 2):
                path = tmp_path / f"mcp-{value}"
                result = await client.call_tool(
                    "finish",
                    {"output": str(path), "value": value},
                    raise_on_error=False,
                )
                assert result.is_error == bool(value)
                assert path.read_text() == "called"

    with TestClient(app, raise_server_exceptions=False) as http:
        for value in (0, 2):
            native = tmp_path / f"native-{value}"
            result = CliRunner().invoke(loaded.app, [str(native), str(value)])
            assert result.exit_code == value and native.read_text() == "called"
            path = tmp_path / f"api-{value}"
            response = http.post("/finish", json={"output": str(path), "value": value})
            assert response.status_code == (500 if value else 200)
            assert path.read_text() == "called"

    asyncio.run(exercise())


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_nested_exit_refused_before_write(tmp_path, target):
    source = tmp_path / "nested.py"
    source.write_text("""from pathlib import Path
import typer
app = typer.Typer()
@app.command()
def finish(output: Path, paths: list[Path]):
    def stop():
        raise typer.Exit(code=int(paths[0].name))
    stop()
    output.write_text('unreachable')
""")
    loaded = intpot.load(source)
    output = tmp_path / "unreachable"
    for value in (0, 2):
        result = CliRunner().invoke(loaded.app, [str(output), str(value)])
        assert result.exit_code == value
        assert not output.exists()
    dest = tmp_path / "out" / f"{target}.py"
    with pytest.raises(TypeError, match=r"nested typer\.Exit"):
        loaded.write(dest, target, allow_scaffold=True)
    assert not dest.parent.exists()
    assert not output.exists()


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize(
    "declaration",
    [
        "list[File] = typer.Option(...)",
        "list[File] | None = typer.Argument(None)",
        "list[File | None]",
        "list[list[File]]",
        "list[File] = typer.Argument(..., envvar='INPUT_PATHS')",
        "list[Annotated[File, typer.Argument(parser=str)]]",
        "list[Annotated[File, typer.Argument(callback=str)]]",
        "list[Annotated[File, typer.Option()]]",
        "list[File] = typer.Argument(..., parser=str)",
        "list[File] = typer.Argument(..., exists=True)",
        "Annotated[list[File], typer.Argument(resolve_path=True)]",
        "list[File] = typer.Argument(..., dir_okay=False)",
    ],
)
def test_refuse_path_collections(tmp_path, monkeypatch, fallback, declaration):
    loaded = load_paths(tmp_path, declaration)
    if fallback:
        monkeypatch.setattr(loaded.app, "_get_command", fail_tree, raising=False)
    for target in ("api", "mcp"):
        dest = tmp_path / "out" / f"{target}.py"
        with pytest.raises(TypeError, match=r"list|collection"):
            loaded.write(dest, target, allow_scaffold=True)
        assert not dest.parent.exists()
