"""Compare omitted and supplied optional CLI tails through real consumers."""

import asyncio
import json
import runpy
import sys

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from typer.testing import CliRunner

import intpot


@pytest.mark.parametrize("fallback", [False, True])
def test_optional_tail(tmp_path, monkeypatch, fallback):
    source = tmp_path / "joiner.py"
    source.write_text("""import json
import typer
app = typer.Typer()
@app.command()
def join(first: str, rest: list[str] | None = typer.Argument(None)):
    typer.echo(json.dumps([first, rest]))
""")
    loaded = intpot.load(source)
    cases = []
    for tail in ([], ["1:3", "two.pdf", "1:3"]):
        native = CliRunner().invoke(loaded.app, ["one.pdf", *tail])
        assert native.exit_code == 0, native.exception
        payload: dict[str, object] = {"first": "one.pdf"}
        if tail:
            payload["rest"] = tail
        cases.append((payload, json.loads(native.stdout)))
    if fallback:

        def fail_tree():
            raise RuntimeError("force registered fallback")

        monkeypatch.setattr(loaded.app, "_get_command", fail_tree, raising=False)
    api = tmp_path / "api.py"
    server = tmp_path / "server.py"
    loaded.write(api, "api")
    loaded.write(server, "mcp")
    assert loaded.schema.tools[0].parameters[1].minimum_items is None
    with TestClient(runpy.run_path(str(api))["app"]) as http:
        for payload, expected in cases:
            response = http.post("/join", json=payload)
            assert response.status_code == 200, response.text
            assert json.loads(response.json()["result"]) == expected
        assert http.post("/join", json={"first": "a", "rest": "bad"}).status_code == 422

    async def check():
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with Client(transport) as client:
            for payload, expected in cases:
                result = await client.call_tool("join", payload)
                content = result.content[0]
                assert content.type == "text"
                assert json.loads(content.text) == expected

    asyncio.run(check())


@pytest.mark.parametrize("default", ["['a']", "..."])
def test_other_nullable_variadic_defaults_refuse_before_write(tmp_path, default):
    source = tmp_path / "unsupported.py"
    source.write_text(f"""import typer
app = typer.Typer()
@app.command()
def join(rest: list[str] | None = typer.Argument({default})):
    typer.echo(rest)
""")
    output = tmp_path / "out" / "server.py"
    with pytest.raises(TypeError, match="string-list"):
        intpot.load(source).write(output, "api", allow_scaffold=True)
    assert not output.parent.exists()
