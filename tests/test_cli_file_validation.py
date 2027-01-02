"""Check scalar path policies at the generated request boundary, before effects."""

import asyncio
import runpy
import sys
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from typer.testing import CliRunner

import intpot


@pytest.mark.parametrize("fallback", [False, True])
def test_checked_paths(tmp_path, monkeypatch, fallback):
    source = tmp_path / "check_paths.py"
    source.write_text("""from pathlib import Path
from typing import Annotated, Optional
import typer
app = typer.Typer()
@app.command()
def inspect_paths(
    item: Annotated[Path, typer.Argument(exists=True, dir_okay=False, resolve_path=True)],
    receipt: Path,
    folder: Optional[Path] = typer.Option(None, exists=True, file_okay=False, path_type=Path),
):
    receipt.write_text(str(item) + '|' + str(folder))
    typer.echo(item.name)
""")
    app = intpot.load(source)
    item = tmp_path / "real file"
    item.write_text("ok")
    link = tmp_path / "link"
    link.symlink_to(item)
    folder = tmp_path / "folder"
    folder.symlink_to(tmp_path, target_is_directory=True)
    receipt = tmp_path / "receipt"
    good = {"item": str(link), "receipt": str(receipt)}
    cases = [
        good,
        {**good, "folder": str(folder)},
        {**good, "item": str(tmp_path)},
        {**good, "item": str(tmp_path / "missing")},
        {**good, "folder": str(item)},
    ]
    for i, payload in enumerate(cases):
        args = [payload["item"], str(receipt)]
        if "folder" in payload:
            args.extend(["--folder", payload["folder"]])
        native = CliRunner().invoke(app.app, args)
        assert native.exit_code == (0 if i < 2 else 2), (
            native.exception,
            native.output,
        )
        if i < 2:
            assert receipt.read_text() == f"{item.resolve()}|{payload.get('folder')}"
            receipt.unlink()
        assert not receipt.exists()
    attempted = []
    if fallback:

        def fail_tree():
            attempted.append(True)
            raise RuntimeError("force registered fallback")

        monkeypatch.setattr(app.app, "_get_command", fail_tree, raising=False)
    param, output, directory = app.schema.tools[0].parameters
    assert param.to_dict()["path_checks"] == dict(
        file_okay=True, dir_okay=False, resolve_path=True, readable=True, writable=False
    )
    assert "path_checks" not in output.to_dict()
    assert directory.path_checks and not directory.path_checks.file_okay
    assert type(param).from_info(param.to_info()) == param
    assert len({param, replace(param, path_checks=None)}) == 2
    for target in ("api", "mcp"):
        assert (
            app.project(target).tools[0].parameters[0].path_checks == param.path_checks
        )
    with pytest.raises(ValueError, match="scalar Path"):
        replace(param, type_annotation="str")
    api = app.write(tmp_path / "web.py", "api")
    server = app.write(tmp_path / "stdio.py", "mcp")
    assert not fallback or attempted
    # Do not normalize an empty wire input into the current working directory.
    cases.append({**good, "folder": ""})
    with TestClient(runpy.run_path(str(api))["app"]) as http:
        for i, payload in enumerate(cases):
            res = http.post("/inspect-paths", json=payload)
            assert res.status_code == (200 if i < 2 else 422), res.text
            if i < 2:
                assert res.json() == {"result": item.name}
                assert (
                    receipt.read_text() == f"{item.resolve()}|{payload.get('folder')}"
                )
                receipt.unlink()
            assert not receipt.exists()

    async def verify():
        async with Client(
            PythonStdioTransport(server, python_cmd=sys.executable)
        ) as client:
            for i, payload in enumerate(cases):
                result = await client.call_tool(
                    "inspect-paths", payload, raise_on_error=False
                )
                assert result.is_error == (i >= 2)
                if i < 2:
                    assert result.content[0].text == item.name
                    assert (
                        receipt.read_text()
                        == f"{item.resolve()}|{payload.get('folder')}"
                    )
                    receipt.unlink()
                assert not receipt.exists()

    asyncio.run(verify())


@pytest.mark.parametrize("target", ["api", "mcp"])
@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("option", [False, True])
def test_checked_path_type_refused_before_write(
    tmp_path, monkeypatch, target, fallback, option
):
    source = tmp_path / "custom_path.py"
    receipt = tmp_path / "receipt"
    declaration = (
        "Annotated[Optional[Path], typer.Option(exists=True, dir_okay=False, path_type=str)] = None"
        if option
        else "Path = typer.Argument(..., exists=True, dir_okay=False, path_type=str)"
    )
    source.write_text(f"""from pathlib import Path
from typing import Annotated, Optional
import typer
app = typer.Typer()
@app.command()
def record(item: {declaration}):
    Path({str(receipt)!r}).write_text(str(item))
""")
    app = intpot.load(source)
    for item in (source, tmp_path, tmp_path / "missing"):
        args = ["--item", str(item)] if option else [str(item)]
        native = CliRunner().invoke(app.app, args)
        if item == source:
            assert native.exit_code == 0, native.output
            assert receipt.read_text() == str(source)
            receipt.unlink()
        else:
            assert native.exit_code == 2, native.output
            assert not receipt.exists()

    attempted = []
    if fallback:

        def fail_tree():
            attempted.append(True)
            raise RuntimeError("force registered fallback")

        monkeypatch.setattr(app.app, "_get_command", fail_tree, raising=False)
    dest = tmp_path / "generated" / "server.py"
    with pytest.raises(TypeError, match="path_type"):
        app.write(dest, target, allow_scaffold=True)
    assert not fallback or attempted
    assert not dest.parent.exists()
    assert not receipt.exists()


@pytest.mark.parametrize("as_path", [False, True])
def test_checked_default_is_validated_per_request(tmp_path, as_path):
    item = tmp_path / "source.txt"
    source = tmp_path / "checked_default.py"
    default = repr(str(item))
    if as_path:
        default = f"Path({default})"
    source.write_text(f"""from pathlib import Path
import typer
app = typer.Typer()
@app.command()
def read(_intpot_checked_path: Path = typer.Option({default}, exists=True, dir_okay=False)):
    typer.echo(_intpot_checked_path.read_text())
""")
    app = intpot.load(source)
    web = app.write(tmp_path / "checked_http.py", "api")
    server = app.write(tmp_path / "checked_mcp.py", "mcp")
    with TestClient(runpy.run_path(str(web))["app"]) as http:
        assert http.post("/read").status_code == 422
        item.write_text("ok")
        assert http.post("/read").json() == {"result": "ok"}
        item.unlink()
        assert http.post("/read").status_code == 422

    async def verify():
        async with Client(
            PythonStdioTransport(server, python_cmd=sys.executable)
        ) as client:
            assert (await client.call_tool("read", {}, raise_on_error=False)).is_error
            item.write_text("ok")
            result = await client.call_tool("read", {})
            assert result.content[0].text == "ok"
            item.unlink()
            assert (await client.call_tool("read", {}, raise_on_error=False)).is_error

    asyncio.run(verify())
