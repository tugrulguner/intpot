"""Tests for the Python API (intpot.load / IntpotApp)."""

from __future__ import annotations

import importlib.util
import py_compile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import intpot
from intpot.converter import IntpotApp, UnsupportedFastAPIDependencyError
from intpot.core.detector import DetectionError
from intpot.core.models import SourceType


def _import_written_module(path: Path) -> Any:
    """Import a generated file from disk, the way a user would run it.

    Importing is the point: it is the step that reads the PEP 263
    declaration, so a file written in a narrow encoding is only proven to work
    when the interpreter itself loads it.
    """
    spec = importlib.util.spec_from_file_location("written_cli_app", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unsupported_fastapi_dependency_error_is_public():
    assert intpot.UnsupportedFastAPIDependencyError is UnsupportedFastAPIDependencyError


def test_load_from_file(tmp_source):
    source = tmp_source("""
        from fastmcp import FastMCP
        mcp = FastMCP("test")

        @mcp.tool()
        def greet(name: str) -> str:
            return f"Hello, {name}!"
    """)
    app = intpot.load(str(source))
    assert isinstance(app, IntpotApp)
    assert app.source_type == SourceType.MCP
    assert app.source_path is not None


def test_load_from_mcp_instance():
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    app = intpot.load(mcp)
    assert app.source_type == SourceType.MCP
    assert app.app is mcp
    assert app.source_path is None


def test_load_from_typer_instance():
    import typer

    cli = typer.Typer()

    @cli.command()
    def hello(name: str = typer.Argument(..., help="Name")) -> None:
        typer.echo(f"Hello {name}")

    app = intpot.load(cli)
    assert app.source_type == SourceType.CLI
    assert app.app is cli


def test_load_from_fastapi_instance():
    from fastapi import FastAPI

    api = FastAPI()

    @api.post("/greet")
    def greet(name: str) -> dict:
        return {"message": f"Hello, {name}!"}

    app = intpot.load(api)
    assert app.source_type == SourceType.API
    assert app.app is api


def test_to_cli_from_mcp():
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    code = intpot.load(mcp).to_cli()
    assert "import typer" in code
    assert "def greet(" in code


def test_to_mcp_from_cli():
    import typer

    cli = typer.Typer()

    @cli.command()
    def hello(name: str = typer.Argument(..., help="Name")) -> None:
        typer.echo(f"Hello {name}")

    code = intpot.load(cli).to_mcp()
    assert "from fastmcp import FastMCP" in code
    assert "def hello(" in code


def test_to_api_from_cli():
    import typer

    cli = typer.Typer()

    @cli.command()
    def hello(name: str = typer.Argument(..., help="Name")) -> None:
        typer.echo(f"Hello {name}")

    code = intpot.load(cli).to_api()
    assert "from fastapi import FastAPI" in code
    assert "hello" in code


def test_to_api_accepts_a_source_returning_only_on_one_branch(tmp_source):
    source = tmp_source("""
        from fastmcp import FastMCP

        mcp = FastMCP("test")

        @mcp.tool()
        def maybe_result(enabled: bool) -> int:
            if enabled:
                return 1
    """)

    code = intpot.load(source).to_api()
    namespace: dict[str, object] = {}
    exec(compile(code, "<generated>", "exec"), namespace)
    client = TestClient(namespace["app"])  # type: ignore[arg-type]

    returned = client.post("/maybe_result", json=True)
    fell_through = client.post("/maybe_result", json=False)

    assert returned.status_code == 200
    assert returned.json() == {"result": 1}
    assert fell_through.status_code == 200
    assert fell_through.json() is None


def test_api_dependency_refuses_python_api_conversion_but_remains_inspectable():
    from fastapi import Depends, FastAPI

    api = FastAPI()

    def current_user() -> str:
        return "Ada"

    @api.get("/greet")
    def greet(user: str = Depends(current_user)) -> dict:
        return {"message": f"Hello, {user}!"}

    loaded = intpot.load(api)

    assert loaded.tools[0].name == "greet"
    assert loaded.tools[0].dependencies == ["current_user"]
    with pytest.raises(
        UnsupportedFastAPIDependencyError,
        match=r"/greet.*greet.*current_user.*Depends/Security.*issue #20",
    ):
        loaded.to_cli()


def test_conversion_uses_the_cached_inspection_snapshot():
    from fastapi import Depends, FastAPI

    api = FastAPI()

    @api.get("/first")
    def first() -> dict:
        return {"first": True}

    loaded = intpot.load(api)
    assert [tool.name for tool in loaded.tools] == ["first"]

    def later_dependency() -> str:
        return "later"

    @api.get("/second")
    def second(value: str = Depends(later_dependency)) -> dict:
        return {"value": value}

    code = loaded.to_cli()

    assert "def first(" in code
    assert "def second(" not in code


def test_same_type_raises():
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    app = intpot.load(mcp)
    with pytest.raises(ValueError, match=r"already.*MCP"):
        app.to_mcp()


def test_write_to_file(tmp_path):
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    app = intpot.load(mcp)
    out = tmp_path / "output" / "cli_app.py"
    result = app.write(out, "cli")
    assert out.exists()
    content = out.read_text()
    assert "import typer" in content
    assert "def greet(" in content
    assert result == out.resolve()


def test_write_to_file_honors_encoding(tmp_path):
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        """Greet someone with a café, naïve façade."""
        return f"Hello, {name}!"

    out = tmp_path / "encoded" / "cli_app.py"
    intpot.load(mcp).write(out, "cli", encoding="latin-1")

    # The encoding only matters if Python can still load what was written: a
    # declaration the loader accepts, then the real compile the file would
    # have to survive on disk.
    assert out.read_text(encoding="latin-1").splitlines()[0] == (
        "# -*- coding: iso8859-1 -*-"
    )
    assert "café" in out.read_text(encoding="latin-1")
    py_compile.compile(str(out), cfile=str(tmp_path / "cli_app.pyc"), doraise=True)

    # And the written file has to be a program, not just readable text: the
    # interpreter loads it through its own PEP 263 handling, and the command
    # it declares runs.
    module = _import_written_module(out)
    result = CliRunner().invoke(module.app, ["World"])
    assert result.exit_code == 0, result.output
    assert "Hello, World!" in result.output


def test_write_to_file_writes_a_source_intpot_can_represent(tmp_path):
    """intpot's own text must never be the reason a write is refused.

    The CLI template adds an em dash to the help text. That is intpot's text,
    not the caller's, so a source whose own text is plain ASCII has to be
    writable as ASCII — the generated file used to be refused for a character
    the caller never wrote.
    """
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        """Greet someone."""
        return f"Hello, {name}!"

    out = tmp_path / "encoded" / "cli_app.py"
    intpot.load(mcp).write(out, "cli", encoding="ascii")

    assert out.read_text(encoding="ascii").splitlines()[0] == "# -*- coding: ascii -*-"
    assert out.read_bytes().isascii()

    module = _import_written_module(out)
    result = CliRunner().invoke(module.app, ["World"])
    assert result.exit_code == 0, result.output
    assert "Hello, World!" in result.output


def test_write_rejects_an_encoding_python_cannot_load(tmp_path):
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    out = tmp_path / "encoded" / "cli_app.py"
    with pytest.raises(ValueError, match="Unsupported source encoding"):
        intpot.load(mcp).write(out, "cli", encoding="utf-16")

    # Rejected before anything touches the filesystem: UTF-16 source loads as
    # null bytes, not as the file the caller asked for.
    assert not out.parent.exists()


def test_write_rejects_a_source_its_encoding_cannot_represent(tmp_path):
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        """Greet someone — with a wave."""
        return f"Hello, {name}!"

    out = tmp_path / "encoded" / "cli_app.py"
    with pytest.raises(ValueError, match="not representable"):
        intpot.load(mcp).write(out, "cli", encoding="ascii")

    # Not an empty file either: cp1252 is the supported encoding that holds
    # the em dash, and the same source has to survive the round trip.
    assert not out.exists()
    intpot.load(mcp).write(out, "cli", encoding="cp1252")
    py_compile.compile(str(out), cfile=str(tmp_path / "cli_app.pyc"), doraise=True)


def test_write_to_file_can_refuse_overwrite(tmp_path):
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    out = tmp_path / "cli_app.py"
    out.write_text("keep this file", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        intpot.load(mcp).write(out, "cli", overwrite=False)

    assert out.read_text(encoding="utf-8") == "keep this file"


def test_write_refuses_a_destination_created_while_it_generates(tmp_path, monkeypatch):
    """The exclusive create is the guarantee; an exists() check cannot be.

    A second writer that lands the file after generation but before the write
    is the whole window a check-then-write leaves open, and it is reproduced
    here by generating through a hook instead of racing a thread.
    """
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    out = tmp_path / "cli_app.py"
    app = intpot.load(mcp)
    generate = app.to_cli

    def generate_into_a_race(*args, **kwargs):
        code = generate(*args, **kwargs)
        out.write_text("another writer got here first", encoding="utf-8")
        return code

    monkeypatch.setattr(app, "to_cli", generate_into_a_race)

    with pytest.raises(FileExistsError, match="already exists"):
        app.write(out, "cli", overwrite=False)

    assert out.read_text(encoding="utf-8") == "another writer got here first"


def test_write_invalid_target():
    from fastmcp import FastMCP

    mcp = FastMCP("test")

    @mcp.tool()
    def greet(name: str) -> str:
        return f"Hello, {name}!"

    app = intpot.load(mcp)
    with pytest.raises(ValueError, match="Unknown target"):
        app.write("/tmp/out.py", "invalid")


def test_unknown_instance():
    with pytest.raises(DetectionError, match="Unrecognized"):
        intpot.load(42)


def _format_helper_greeting(name: str) -> str:
    return f"Hi, {name}!"


def test_write_cli_with_recovered_helper_runs_in_non_utf8_encodings(tmp_path):
    """Generated CLI with a recovered helper function runs when written in ASCII or Latin-1."""
    from fastmcp import FastMCP

    mcp = FastMCP("helper-demo")

    @mcp.tool()
    def greet(name: str) -> str:
        """Greet someone using a helper."""
        return _format_helper_greeting(name)

    for enc, expected_header in (
        ("ascii", "# -*- coding: ascii -*-"),
        ("latin-1", "# -*- coding: iso8859-1 -*-"),
    ):
        out = tmp_path / enc / "cli_helper.py"
        intpot.load(mcp).write(out, "cli", encoding=enc, overwrite=False)
        assert out.read_text(encoding=enc).splitlines()[0] == expected_header
        if enc == "ascii":
            assert out.read_bytes().isascii()
        module = _import_written_module(out)
        result = CliRunner().invoke(module.app, ["World"])
        assert result.exit_code == 0, result.output
        assert "Hi, World!" in result.output
