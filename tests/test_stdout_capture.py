"""Consumer tests for explicitly captured CLI helper output."""

import asyncio
import base64
import inspect
import os
import runpy
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from typer.testing import CliRunner

import intpot


@pytest.fixture
def printer(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    (tmp_path / "report_helper.py").write_text("""import os, sys, time
from pathlib import Path

def report(value):
    print("private", file=sys.stderr)
    print(value)
    if value == "fail":
        raise ValueError("private")
    if value == "large":
        print("X" * 1100000)
    if value == "exit":
        os.write(1, b'"not a result"')
        raise SystemExit(0)
    if value == "binary":
        sys.stdout.buffer.write(b"%PDF")
    if value in ("left", "right"):
        root = Path(__file__).parent
        (root / value).write_text(str(os.getpid()))
        other = root / ("right" if value == "left" else "left")
        deadline = time.monotonic() + 5
        while not other.exists():
            if time.monotonic() > deadline:
                raise TimeoutError("no overlap")
            time.sleep(0.01)
        print(value)
""")
    script = tmp_path / "source.py"
    script.write_text("""import typer
import report_helper
app = typer.Typer()
@app.command()
def show(value: str):
    report_helper.report(value)
""")
    try:
        yield intpot.load(script)
    finally:
        sys.modules.pop("report_helper", None)


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("target", ["api", "mcp"])
@pytest.mark.parametrize(
    ("declaration", "raw", "expected"),
    [
        ("str", "two", "two"),
        ("str = typer.Argument(..., parser=typed_report.upper)", "two", "TWO"),
        ("Annotated[str, typer.Argument(parser=typed_report.upper)]", "two", "TWO"),
        ("datetime", "2020-12-01", "2020"),
        (
            "UUID",
            "12345678-1234-5678-1234-567812345678",
            "12345678123456781234567812345678",
        ),
    ],
)
def test_capture_requires_plain_scalar(
    tmp_path, monkeypatch, declaration, raw, expected, target, fallback
):
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    (tmp_path / "typed_report.py").write_text("""from datetime import datetime
from uuid import UUID

def upper(value: str) -> str:
    return value.upper()

def report(value):
    if isinstance(value, datetime):
        print(value.year)
    elif isinstance(value, UUID):
        print(value.hex)
    else:
        print(value)
""")
    source = tmp_path / "typed.py"
    source.write_text(f"""from datetime import datetime
from typing import Annotated
from uuid import UUID
import typer
import typed_report
app = typer.Typer()
@app.command()
def show(value: {declaration}):
    typed_report.report(value)
""")
    try:
        app = intpot.load(source)
        native = CliRunner().invoke(app.app, [raw])
        assert native.exit_code == 0, native.exception
        assert native.stdout == expected + "\n"
        if fallback:

            def fail_tree():
                raise RuntimeError("force registered fallback")

            monkeypatch.setattr(app.app, "_get_command", fail_tree, raising=False)
        dest = tmp_path / "out" / "generated.py"
        if declaration == "str":
            app.capture_stdout().write(dest, target)
            assert dest.is_file()
        else:
            with pytest.raises(ValueError, match="Capture requires"):
                app.capture_stdout().write(dest, target, allow_scaffold=True)
            assert not dest.parent.exists()
    finally:
        sys.modules.pop("typed_report", None)


def test_capture_is_explicit(printer, tmp_path):
    message = "héllo ' $()"
    # Older Click mixes stderr into stdout unless explicitly told not to.
    options: dict[str, Any] = {}
    if "mix_stderr" in inspect.signature(CliRunner).parameters:
        options["mix_stderr"] = False
    native = CliRunner(**options).invoke(printer.app, [message])
    assert native.exit_code == 0
    assert native.stdout == message + "\n"
    original = printer.schema
    captured = printer.capture_stdout()
    assert printer.schema is original
    assert not captured.assess()["diagnostics"]
    for app, expected in ((printer, None), (captured, {"result": native.stdout})):
        api = app.write(tmp_path / "api.py", "api")
        with TestClient(
            runpy.run_path(str(api))["app"], raise_server_exceptions=False
        ) as client:
            response = client.post("/show", json=message)
            assert response.status_code == 200, response.text
            assert response.json() == expected
            if app is captured:
                for value in ("fail", "large", "exit", "binary"):
                    error = client.post("/show", json=value)
                    assert error.status_code == 500
                    assert "private" not in error.text


@pytest.fixture
def binary_app(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    (tmp_path / "binary_helper.py").write_text(r"""import sys

def emit(value, parts, *, dest, tag):
    print('private', file=sys.stderr)
    data = b'\xff\x00\r\n' + tag.encode() + value.encode() + b''.join(x.encode() for x in parts or [])
    if value == 'limit':
        data = b'x' * 1048576
    if dest is not None:
        dest.write_bytes(data)
        return
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    if value == 'fail':
        raise RuntimeError('private')
    if value == 'mixed':
        print('private')
    if value == 'large':
        try:
            sys.stdout.buffer.write(b'x' * 1048576)
        except ValueError:
            pass
    if value == 'seek':
        sys.stdout.buffer.seek(0)
        sys.stdout.buffer.write(b'x')
""")
    source = tmp_path / "binary_source.py"
    source.write_text("""import typer
from pathlib import Path
import binary_helper
app = typer.Typer()
@app.command()
def export(value: str, parts: list[str] | None = typer.Argument(None), tag: str = '!', dest: Path | None = None):
    binary_helper.emit(value, parts, dest=dest, tag=tag)
""")
    try:
        yield intpot.load(source)
    finally:
        sys.modules.pop("binary_helper", None)


@pytest.mark.parametrize("target", ["api", "mcp"])
@pytest.mark.parametrize("mode", ["binary", "text"])
def test_capture_cli_matches_python(target, mode, printer, binary_app, tmp_path):
    from intpot.cli import app

    binary = mode == "binary"
    source, name = (binary_app, "export") if binary else (printer, "show")
    destination = tmp_path / "new" / f"generated_{target}.py"
    args = [
        "to",
        target,
        str(source.source_path),
        "--tool",
        name,
        "--capture-stdout",
        mode,
        "-o",
        str(destination),
    ]
    expected = (
        source.select(name)
        .capture_stdout(binary=binary)
        .write(tmp_path / "control.py", target)
    )
    preview = CliRunner().invoke(app, [*args, "--dry-run"])
    assert preview.exit_code == 0 and expected.read_text() in preview.stdout
    assert not destination.parent.exists()
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert destination.read_bytes() == expected.read_bytes()


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_capture_cli_refusals(target, tmp_path):
    from intpot.cli import app

    sentinel = tmp_path / "imported"
    source = tmp_path / "invalid_capture.py"
    source.write_text(f"""import typer
from pathlib import Path
Path({str(sentinel)!r}).touch()
app = typer.Typer()
@app.command()
def show(value: str):
    print(value)
""")
    destination = tmp_path / "new" / "app.py"
    base = ["to", target, "--output", str(destination), "--allow-scaffold"]
    select = ["--tool", "show"]
    capture = ["--capture-stdout", "binary"]
    for path, flags, message in [
        (source, [*select, "--capture-stdout", "raw"], "text or binary"),
        (source, capture, "exactly one --tool"),
        (source, [*select, *select, *capture], "exactly one --tool"),
        (tmp_path, [*select, *capture], "one file"),
        (source, [*select, *capture, "--recover-helpers"], "cannot be combined"),
        (source, [*select, *capture, "--source-binding", "x"], "cannot be combined"),
        (
            source,
            [*select, *capture, "--callback-policy", "exclusive-informational"],
            "cannot be combined",
        ),
    ]:
        result = CliRunner().invoke(app, [*base, str(path), *flags])
        assert result.exit_code == 1 and message in result.output, result.output
        assert not sentinel.exists() and not destination.parent.exists()
    result = CliRunner().invoke(app, [*base, str(source), *select, *capture])
    assert result.exit_code == 1 and "Capture requires" in result.output
    assert sentinel.exists() and not destination.parent.exists()


@pytest.mark.parametrize("target", ["api", "mcp"])
def test_capture_preserves_callback_refusal(tmp_path, target):
    from intpot.cli import app

    source = tmp_path / "guarded.py"
    source.write_text("""import typer
import os
app = typer.Typer()
def validate(value):
    return value
@app.command()
def show(value: str = typer.Option('', callback=validate)):
    os.getenv(value)
""")
    dest = tmp_path / "new" / "app.py"
    result = CliRunner().invoke(
        app,
        [
            "to",
            target,
            str(source),
            "--tool",
            "show",
            "--capture-stdout",
            "text",
            "--allow-scaffold",
            "-o",
            str(dest),
        ],
    )
    assert result.exit_code == 1 and "callback" in result.output.lower(), result.output
    assert not dest.parent.exists()


def test_binary_http(binary_app, tmp_path):
    args = {"value": "hé", "parts": ["b", "a", "a"]}
    expected = b"\xff\x00\r\n!h\xc3\xa9baa"
    native = CliRunner().invoke(binary_app.app, ["hé", "b", "a", "a"])
    assert native.exit_code == 0 and native.stdout_bytes == expected
    original = binary_app.schema
    api = binary_app.capture_stdout(binary=True).write(tmp_path / "web.py", "api")
    assert binary_app.schema is original
    with TestClient(
        runpy.run_path(str(api))["app"], raise_server_exceptions=False
    ) as http:
        response = http.post("/export", json=args)
        assert response.status_code == 200, response.text
        assert base64.b64decode(response.json()["result"], validate=True) == expected
        dest = tmp_path / "out.bin"
        assert http.post("/export", json={**args, "dest": str(dest)}).json() == {
            "result": ""
        }
        assert dest.read_bytes() == expected
        limit = http.post("/export", json={"value": "limit"})
        assert base64.b64decode(limit.json()["result"], validate=True) == b"x" * 1048576
        for value in ("mixed", "large", "fail", "seek"):
            error = http.post("/export", json={"value": value})
            assert error.status_code == 500 and "private" not in error.text


def test_binary_stdio(binary_app, tmp_path):
    server = binary_app.capture_stdout(binary=True).write(
        tmp_path / "binary_server.py", "mcp"
    )

    async def exercise():
        transport = PythonStdioTransport(
            server, python_cmd=sys.executable, env={"PYTHONPATH": str(tmp_path)}
        )
        async with Client(transport) as client:
            for value in ("mixed", "large", "fail"):
                result = await client.call_tool(
                    "export", {"value": value}, raise_on_error=False
                )
                assert result.is_error and "private" not in str(result.content)
            for value in ("first", "second"):
                result = await client.call_tool("export", {"value": value, "tag": "?"})
                item = result.content[0]
                assert not result.is_error and item.type == "text"
                assert (
                    base64.b64decode(item.text, validate=True)
                    == b"\xff\x00\r\n?" + value.encode()
                )

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "call",
    [
        "value, extra=value",
        "value, extra='x'",
        "value, **extra",
        "value",
        "extra, value",
    ],
)
def test_binary_refuses_indirect_arguments(tmp_path, call):
    source = tmp_path / "invalid.py"
    source.write_text(
        "import typer, os\napp = typer.Typer()\n@app.command()\n"
        f"def show(value: str, extra: str):\n    os.write({call})\n"
    )
    dest = tmp_path / "new" / "app.py"
    with pytest.raises(ValueError, match="Capture requires"):
        captured = intpot.load(source).capture_stdout(binary=True)
        captured.write(dest, "api", allow_scaffold=True)
    assert not dest.parent.exists()


def test_binary_opt_in(binary_app):
    with pytest.raises(TypeError, match="binary"):
        binary_app.capture_stdout(binary="false")
    with pytest.raises(ValueError, match="positional"):
        binary_app.capture_stdout()


def test_concurrent_http_capture(printer, tmp_path):
    api = printer.capture_stdout().write(tmp_path / "captured.py", "api")
    app = runpy.run_path(str(api))["app"]
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(client.post, "/show", json=v) for v in ("left", "right")]
        assert [call.result().json() for call in calls] == [
            {"result": "left\nleft\n"},
            {"result": "right\nright\n"},
        ]
    assert (tmp_path / "left").read_text() != (tmp_path / "right").read_text()


@pytest.mark.parametrize(
    "body",
    [
        "return value",
        "print(value)",
        "print(value); print(value)",
        "os.path.basename(value)",
    ],
)
def test_capture_refuses_non_forwarders_before_write(tmp_path, body):
    source = tmp_path / "unsupported.py"
    source.write_text(
        "import os\nimport typer\napp = typer.Typer()\n@app.command()\n"
        f"def show(value: str):\n    {body}\n"
    )
    dest = tmp_path / "new" / "app.py"
    with pytest.raises(ValueError, match="Capture requires"):
        intpot.load(source).capture_stdout().write(dest, "api", allow_scaffold=True)
    assert not dest.parent.exists()


def test_stdio_capture_overlaps_without_cross_talk(printer, tmp_path):
    server = printer.capture_stdout().write(tmp_path / "server.py", "mcp")

    async def exercise():
        transport = PythonStdioTransport(
            server, python_cmd=sys.executable, env={"PYTHONPATH": str(tmp_path)}
        )
        async with Client(transport) as client:
            results = await asyncio.gather(
                *(client.call_tool("show", {"value": v}) for v in ("left", "right"))
            )
            for result, value in zip(results, ("left", "right"), strict=True):
                item = result.content[0]
                assert item.type == "text" and item.text == f"{value}\n{value}\n"
            failure = await client.call_tool(
                "show", {"value": "fail"}, raise_on_error=False
            )
            assert failure.is_error and "private" not in str(failure.content)

    asyncio.run(exercise())
    pids = {int((tmp_path / v).read_text()) for v in ("left", "right")}
    assert len(pids) == 2 and os.getpid() not in pids
