"""Compare pdfly 0.7.0 cat with generated HTTP and stdio MCP, using local files.

Use the current checkout for input validation and v0.18.0 for file output only.
The unreleased --binary mode uses CLI-generated servers and checks Base64 replies.
"""

import argparse
import asyncio
import base64
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pdfly.cli
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from pypdf import PdfReader, PdfWriter

import intpot


async def main(root: Path, binary: bool = False) -> None:
    root.mkdir(parents=True, exist_ok=False)
    selected = intpot.load(pdfly.cli.__file__).select("cat")
    server = root / "cat_stdio.py"
    if binary:
        selected = selected.capture_stdout(binary=True)
    for target, path in (("api", root / "cat_http.py"), ("mcp", server)):
        if not binary:
            selected.write(path, target)
            continue
        subprocess.run(
            [
                Path(sys.executable).with_name("intpot"),
                "to",
                target,
                pdfly.cli.__file__,
                "--tool",
                "cat",
                "--capture-stdout",
                "binary",
                "--output",
                path,
            ],
            check=True,
            timeout=30,
        )
        expected = selected.to_api() if target == "api" else selected.to_mcp()
        assert path.read_bytes() == expected.encode()
    source = root / "input.pdf"
    writer = PdfWriter()
    for width in (200, 201, 202):
        writer.add_blank_page(width, 300)
    writer.write(str(source))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cmd = [sys.executable, "-m", "uvicorn", "cat_http:app", "--host", "127.0.0.1"]
    process = subprocess.Popen([*cmd, "--port", str(port)], cwd=root)
    try:
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        base = f"http://127.0.0.1:{port}"
        async with (
            httpx.AsyncClient(base_url=base, trust_env=False) as http,
            Client(transport) as mcp,
        ):
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("HTTP server exited")
                try:
                    spec = (await http.get("/openapi.json")).raise_for_status().json()
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(0.1)
            else:
                raise RuntimeError("HTTP server not ready")
            assert set(spec["paths"]) == {"/cat"}
            tools = await mcp.list_tools()
            assert [t.name for t in getattr(tools, "tools", tools)] == ["cat"]
            cli = Path(sys.executable).with_name("pdfly")
            for invalid in (root / "missing.pdf", root):
                dest = root / "rejected.pdf"
                rejected = subprocess.run(
                    [cli, "cat", "-o", dest, invalid], capture_output=True, timeout=20
                )
                assert rejected.returncode == 2 and not dest.exists()
                bad = {"filename": str(invalid), "output": str(dest)}
                response = await http.post("/cat", json=bad)
                assert response.status_code == 422 and not dest.exists()
                error = await mcp.call_tool("cat", bad, raise_on_error=False)
                assert error.is_error and "Invalid input path" in str(error.content)
                assert not dest.exists()
            print("Missing input and directory rejected without output")
            for case, tail, widths in [
                ("all", [], [200, 201, 202]),
                ("ranges", ["1:3", str(source), "0", "0"], [201, 202, 200, 200]),
            ]:
                native, api, stdio = [
                    root / f"{case}-{kind}.pdf" for kind in ("native", "api", "mcp")
                ]
                subprocess.run(
                    [cli, "cat", "-o", native, source, *tail], check=True, timeout=20
                )
                args = {"filename": str(source), **({"fn_pgrgs": tail} if tail else {})}
                response = await http.post("/cat", json={**args, "output": str(api)})
                response.raise_for_status()
                result = await mcp.call_tool("cat", {**args, "output": str(stdio)})
                assert not result.is_error
                if binary:
                    assert response.json() == {"result": ""}
                    assert not result.content or result.content[0].text == ""
                    expected = subprocess.run(
                        [cli, "cat", source, *tail],
                        check=True,
                        capture_output=True,
                        timeout=20,
                    ).stdout
                    reply = (await http.post("/cat", json=args)).raise_for_status()
                    tool = await mcp.call_tool("cat", args)
                    assert not tool.is_error and len(tool.content) == 1
                    item = tool.content[0]
                    assert item.type == "text"
                    for encoded in (reply.json()["result"], item.text):
                        assert base64.b64decode(encoded, validate=True) == expected
                    assert (
                        expected
                        == native.read_bytes()
                        == api.read_bytes()
                        == stdio.read_bytes()
                    )
                    print(case, len(expected), "native bytes matched over HTTP and MCP")
                for output in (native, api, stdio):
                    pages = PdfReader(output).pages
                    assert [(p.mediabox.width, p.mediabox.height) for p in pages] == [
                        (w, 300) for w in widths
                    ]
                print(case, widths)
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--binary", action="store_true", help="test Base64 stdout capture (unreleased)"
    )
    options = parser.parse_args()
    asyncio.run(main(options.root.resolve(), options.binary))
