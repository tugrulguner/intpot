"""Compare pdfly 0.7.0 cat with generated HTTP and stdio MCP, using local files.

Requires the v0.18.0 source checkout with pdfly installed; see examples/README.md.
Only explicit output paths are tested. Never send PDF bytes over stdio MCP.
"""

import asyncio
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


async def main(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    selected = intpot.load(pdfly.cli.__file__).select("cat")
    selected.write(root / "cat_http.py", "api")
    server = root / "cat_stdio.py"
    selected.write(server, "mcp")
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
            for case, tail, widths in [
                ("all", [], [200, 201, 202]),
                ("ranges", ["1:3", str(source), "0", "0"], [201, 202, 200, 200]),
            ]:
                native, api, stdio = [
                    root / f"{case}-{kind}.pdf" for kind in ("native", "api", "mcp")
                ]
                cli = Path(sys.executable).with_name("pdfly")
                subprocess.run(
                    [cli, "cat", "-o", native, source, *tail], check=True, timeout=20
                )
                args = {"filename": str(source), **({"fn_pgrgs": tail} if tail else {})}
                response = await http.post("/cat", json={**args, "output": str(api)})
                response.raise_for_status()
                result = await mcp.call_tool("cat", {**args, "output": str(stdio)})
                assert not result.is_error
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
    asyncio.run(main(Path(sys.argv[1]).resolve()))
