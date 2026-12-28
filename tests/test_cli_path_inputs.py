"""Generated consumers deliver Path objects, not strings, to Typer implementations."""

import asyncio
import runpy
import sys

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from typer.testing import CliRunner

import intpot


@pytest.mark.parametrize("fallback", [False, True])
def test_path_inputs(tmp_path, monkeypatch, fallback):
    source = tmp_path / "export.py"
    source.write_text("""from pathlib import Path as File
from typing import Annotated, Optional
import typer
app = typer.Typer()
@app.command()
def export(source: Annotated[File, typer.Argument(exists=True)],
           output: Optional[File] = typer.Option(None, "--output"),
           label: str = "a//b", suffix: File = typer.Option("dir/result.out")):
    destination = output if output is not None else source.with_suffix(suffix.suffix)
    destination.write_text(source.read_text() + label)
    typer.echo(destination.name)
""")
    app = intpot.load(source)
    item = tmp_path / "input.txt"
    item.write_text("content:")
    cases = []
    for explicit in (False, True):
        dest = tmp_path / "named.out" if explicit else item.with_suffix(".out")
        args = [str(item)]
        data = {"source": str(item)}
        if explicit:
            args.extend(["--output", str(dest)])
            data["output"] = str(dest)
        result = CliRunner().invoke(app.app, args)
        assert result.exit_code == 0, result.exception
        assert result.stdout.strip() == dest.name
        assert dest.read_text() == "content:a//b"
        dest.unlink()
        cases.append((data, dest))
    if fallback:

        def fail_tree():
            raise RuntimeError("force registered fallback")

        monkeypatch.setattr(app.app, "_get_command", fail_tree, raising=False)
    api = tmp_path / "api.py"
    server = tmp_path / "server.py"
    app.write(api, "api")
    app.write(server, "mcp")
    with TestClient(runpy.run_path(str(api))["app"]) as http:
        for payload, path in cases:
            response = http.post("/export", json=payload)
            assert response.json() == {"result": path.name}
            assert path.read_text() == "content:a//b"
            path.unlink()
        assert http.post("/export", json={"source": [str(item)]}).status_code == 422

    async def verify():
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with Client(transport) as client:
            for payload, path in cases:
                reply = await client.call_tool("export", payload)
                content = reply.content[0]
                assert content.type == "text" and content.text == path.name
                assert path.read_text() == "content:a//b"
                path.unlink()

    asyncio.run(verify())
