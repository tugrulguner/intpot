from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from intpot import load
from intpot.cli import app

SOURCE = """import typer
app = typer.Typer()
def validate(value):
    return value
@app.command()
def mapping() -> None:
    typer.echo("useful")
@app.command()
def blocked(value: str = typer.Option("", callback=validate)) -> None:
    typer.echo(value)
"""


def test_cli_selection_inspects_only_requested_parameters(tmp_source, tmp_path):
    source = tmp_source("""
        import typer
        app = typer.Typer()
        @app.command()
        def mapping(label: str = typer.Option("original", "-l", "--label")):
            typer.echo(label)
        @app.command()
        def blocked(values: list[int] = typer.Argument(...)):
            typer.echo(values)
    """)
    original = load(source)
    with pytest.raises(TypeError, match="plain string-list"):
        _ = original.schema
    destination = tmp_path / "selected.py"
    result = CliRunner().invoke(
        app, ["to", "api", str(source), "--tool", "mapping", "-o", str(destination)]
    )
    assert result.exit_code == 0, result.output
    namespace = {}
    exec(destination.read_text(), namespace)
    with TestClient(namespace["app"]) as client:
        response = client.post("/mapping")
        assert response.json() == {"result": "original"}
        assert client.post("/blocked").status_code == 404
    with pytest.raises(TypeError, match="plain string-list"):
        _ = original.select("blocked")


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_cli_selects_only_requested_tool(tmp_source, tmp_path, target):
    source = tmp_source(SOURCE)
    destination = tmp_path / "generated" / "selected.py"
    result = CliRunner().invoke(
        app, ["to", target, str(source), "--tool", "mapping", "-o", str(destination)]
    )
    assert result.exit_code == 0, result.output
    namespace = {}
    exec(destination.read_text(), namespace)
    assert "mapping" in namespace
    assert "blocked" not in namespace


@pytest.mark.parametrize("case_distinct_route", [False, True])
def test_cli_selection_matches_cached_fallback_name(
    tmp_source, tmp_path, case_distinct_route
):
    second = '"MixedCase"' if case_distinct_route else '"second"'
    source = tmp_source(f"""
        from functools import wraps
        import typer
        app = typer.Typer()
        @app.command()
        def MixedCase(label: str = typer.Option("first")):
            typer.echo(label)
        @app.command({second})
        def second(label: str = typer.Option("second")):
            typer.echo(label)
        def other():
            typer.echo("sibling")
        @app.command("sibling")
        @wraps(other)
        def sibling():
            other()
    """)
    original = load(source)
    native = CliRunner().invoke(original.app, ["mixedcase"])
    assert (native.exit_code, native.stdout.strip()) == (0, "first")
    if case_distinct_route:
        native = CliRunner().invoke(original.app, ["MixedCase"])
        assert (native.exit_code, native.stdout.strip()) == (0, "second")
    assert original.schema.tools[0].name == "MixedCase"
    cached = original.select("MixedCase").to_api()

    destination = tmp_path / "selected.py"
    result = CliRunner().invoke(
        app, ["to", "api", str(source), "--tool", "MixedCase", "-o", str(destination)]
    )
    assert result.exit_code == 0, result.output
    for code in (cached, destination.read_text()):
        namespace = {}
        exec(code, namespace)
        with TestClient(namespace["app"]) as client:
            response = client.post("/MixedCase")
            assert (response.status_code, response.json()) == (200, {"result": "first"})


@pytest.mark.parametrize("sibling", ["wrapped", "unsupported-native-type", "plain"])
def test_cli_selection_preserves_http_input_names(tmp_source, tmp_path, sibling):
    signatures = {
        "wrapped": "@wraps(other)\ndef sibling():\n    other()",
        "unsupported-native-type": "def sibling(value: complex = 1j):\n    pass",
        "plain": "def sibling():\n    pass",
    }
    source = tmp_source(
        "from functools import wraps\n"
        "import typer\n"
        "app = typer.Typer()\n"
        "@app.command()\n"
        "def mapping(user_name: str = 'original', count: int = 1):\n"
        "    typer.echo(user_name + ':' + str(count))\n"
        "def other():\n"
        "    pass\n"
        "@app.command('sibling')\n" + signatures[sibling] + "\n"
    )
    original = load(source)
    assert original.schema.tools[0].name == "mapping"
    cached = original.select("mapping").to_api()
    destination = tmp_path / "selected.py"
    result = CliRunner().invoke(
        app, ["to", "api", str(source), "--tool", "mapping", "-o", str(destination)]
    )
    assert result.exit_code == 0, result.output
    accepted_keys = []
    for code in (cached, destination.read_text()):
        namespace = {}
        exec(code, namespace)
        with TestClient(namespace["app"]) as client:
            accepted = []
            for key in ("user_name", "user-name"):
                response = client.post("/mapping", json={key: "sent", "count": 2})
                assert response.status_code == 200
                if response.json() == {"result": "sent:2"}:
                    accepted.append(key)
                else:
                    assert response.json() == {"result": "original:2"}
            assert len(accepted) == 1
            accepted_keys.append(accepted[0])
            response = client.post("/mapping", json={"count": 2})
            assert response.json() == {"result": "original:2"}
    assert accepted_keys[0] == accepted_keys[1]
    if sibling != "unsupported-native-type":
        assert accepted_keys[0] == (
            "user_name" if sibling == "wrapped" else "user-name"
        )


def test_selected_mcp_tool_accepts_required_input_after_optional(tmp_source):
    from fastmcp import Client

    source = tmp_source("""
        import typer
        app = typer.Typer()
        @app.command()
        def mapping(label: str = typer.Argument("original"), value: str = typer.Option(...)):
            typer.echo(label + ":" + value)
    """)
    namespace = {}
    exec(load(source).select("mapping").to_mcp(), namespace)

    async def check():
        async with Client(namespace["mcp"]) as client:
            tools = await client.list_tools()
            tools = getattr(tools, "tools", tools)
            assert tools[0].inputSchema["required"] == ["value"]
            result = await client.call_tool("mapping", {"value": "checked"})
            assert result.content[0].text == "original:checked"

    asyncio.run(check())


@pytest.mark.parametrize("target", ["api", "mcp"])
@pytest.mark.parametrize("name", ["typo", "blocked"])
def test_cli_bad_selection_refuses_before_writes(tmp_source, tmp_path, target, name):
    source = tmp_source(SOURCE)
    destination = tmp_path / "untouched" / "selected.py"
    result = CliRunner().invoke(
        app, ["to", target, str(source), "--tool", name, "-o", str(destination)]
    )
    assert result.exit_code != 0
    assert not destination.parent.exists()
    assert "Traceback" not in result.output
    assert "Unknown" in result.output or "callback" in result.output


def test_cli_selection_applies_to_api_to_cli(tmp_source, tmp_path):
    source = tmp_source("""
        from fastapi import FastAPI
        app = FastAPI()
        @app.get("/mapping")
        def mapping() -> str:
            return "useful"
        @app.get("/other")
        def other() -> str:
            return "excluded"
    """)
    destination = tmp_path / "selected_cli.py"
    result = CliRunner().invoke(
        app, ["to", "cli", str(source), "--tool", "mapping", "-o", str(destination)]
    )
    assert result.exit_code == 0, result.output
    namespace = {}
    exec(destination.read_text(), namespace)
    native = CliRunner().invoke(namespace["app"], [])
    assert native.exit_code == 0
    assert native.output.strip() == "useful"
    assert "other" not in namespace


def test_repeated_cli_selection_retains_selected_callback_guard(tmp_source, tmp_path):
    source = tmp_source(SOURCE)
    destination = tmp_path / "untouched" / "selected.py"
    result = CliRunner().invoke(
        app,
        [
            "to",
            "api",
            str(source),
            "--tool",
            "mapping",
            "--tool",
            "blocked",
            "-o",
            str(destination),
        ],
    )
    assert result.exit_code == 1
    assert "callback" in result.output
    assert not destination.parent.exists()


def test_directory_selection_requires_all_names_before_any_write(tmp_path):
    source = tmp_path / "sources"
    source.mkdir()
    (source / "a.py").write_text(SOURCE)
    (source / "b.py").write_text(SOURCE.replace("def mapping", "def other"))
    output = tmp_path / "never_created"
    result = CliRunner().invoke(
        app, ["to", "api", str(source), "--tool", "mapping", "-o", str(output)]
    )
    assert result.exit_code == 1
    assert "Unknown" in result.output
    assert not output.exists()
