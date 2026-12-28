"""Compare pdfly x2pdf with generated loopback HTTP and stdio MCP servers."""

import asyncio
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pdfly.cli
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from PIL import Image
from pypdf import PdfReader, PdfWriter

import intpot


def pages(path: Path):
    return [
        (page.mediabox.width, page.mediabox.height, len(page.images))
        for page in PdfReader(path).pages
    ]


async def main(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    image = root / "blue square.png"
    Image.new("RGB", (80, 80), "blue").save(image)
    source = root / "two.pdf"
    writer = PdfWriter()
    writer.add_blank_page(201, 300)
    writer.add_blank_page(202, 301)
    writer.write(str(source))
    paths = [str(image), str(source), str(image)]
    cli = [str(Path(sys.executable).with_name("pdfly")), "x2pdf"]
    native = root / "native.pdf"
    assert subprocess.run([*cli, "-o", str(native)], capture_output=True).returncode
    assert not native.exists()
    subprocess.run([*cli, *paths, "-o", str(native)], check=True, timeout=30)
    expected = pages(native)
    assert expected == [(80, 80, 1), (201, 300, 0), (202, 301, 0), (80, 80, 1)]

    selected = intpot.load(pdfly.cli.__file__).select("x2pdf")
    selected.write(root / "converted.py", "api")
    server = selected.write(root / "server.py", "mcp")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cmd = [sys.executable, "-m", "uvicorn", "converted:app", "--host", "127.0.0.1"]
    process = subprocess.Popen([*cmd, "--port", str(port)], cwd=root)
    try:
        transport = PythonStdioTransport(server, python_cmd=sys.executable)
        async with (
            httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", trust_env=False
            ) as http,
            Client(transport) as mcp,
        ):
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("HTTP server exited")
                try:
                    spec = (await http.get("/openapi.json")).json()
                    assert set(spec["paths"]) == {"/x2pdf"}
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(0.1)
            else:
                raise TimeoutError("HTTP server not ready")
            assert [tool.name for tool in await mcp.list_tools()] == ["x2pdf"]
            api_pdf, mcp_pdf = root / "api.pdf", root / "mcp.pdf"
            for inputs in ([], paths):
                response = await http.post(
                    "/x2pdf", json={"x": inputs, "output": str(api_pdf)}
                )
                result = await mcp.call_tool(
                    "x2pdf", {"x": inputs, "output": str(mcp_pdf)}, raise_on_error=False
                )
                if not inputs:
                    assert response.status_code == 422 and result.is_error
                    assert not api_pdf.exists() and not mcp_pdf.exists()
                else:
                    assert response.status_code == 200 and not result.is_error
                    assert pages(api_pdf) == pages(mcp_pdf) == expected
                    print("x2pdf matched (width, height, image count):", expected)
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve()))
