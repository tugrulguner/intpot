"""Compare five pdfly file workflows on synthetic input. See examples/README.md."""

import asyncio
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pdfly.cli
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Text

import intpot

COMMANDS = (
    "compress",
    "uncompress",
    "extract-annotated-pages",
    "extract-images",
    "update-offsets",
)


def fixture(root: Path) -> Path:
    image = root / "image.pdf"
    Image.new("RGB", (64, 64), "red").save(image)
    writer = PdfWriter()
    writer.add_blank_page(200, 300)
    writer.add_page(PdfReader(image).pages[0])
    writer.add_blank_page(202, 300)
    writer.add_annotation(2, Text(rect=(10, 10, 50, 50), text="sample"))
    source = root / "input.pdf"
    writer.write(str(source))
    return source


def inputs(command: str, directory: Path, sample: Path, http: bool):
    directory.mkdir(parents=True)
    path = directory / "input.pdf"
    shutil.copyfile(sample, path)
    src = str(path)
    dest = str(directory / "out.pdf")
    if command == "extract-annotated-pages":
        return [src], {"input_pdf": src}, directory / "input_annotated.pdf"
    if command == "extract-images":
        folder = directory / "images"
        key = "output-dir" if http else "output_dir"
        return (
            [src, "--output-dir", str(folder)],
            {"pdf": src, key: str(folder)},
            folder,
        )
    if command == "update-offsets":
        key = "output" if http else "file_out"
        return [src, "-o", dest], {"file_in": src, key: dest}, Path(dest)
    return [src, dest], {"pdf": src, "output": dest}, Path(dest)


def snapshot(command: str, output: Path):
    if command == "extract-images":
        images = {f.name: f.read_bytes() for f in output.iterdir()}
        assert len(images) == 1 and all(images.values())
        return images
    pages = PdfReader(output).pages
    widths = [202] if command == "extract-annotated-pages" else [200, 64, 202]
    assert [page.mediabox.width for page in pages] == widths
    return [
        (page.mediabox.width, page.mediabox.height, len(page.get("/Annots", [])))
        for page in pages
    ]


async def main(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    sample = fixture(root)
    selected = intpot.load(pdfly.cli.__file__).select(
        *(name.replace("-", "_") for name in COMMANDS)
    )
    api, server = root / "api.py", root / "server.py"
    selected.write(api, "api")
    selected.write(server, "mcp")
    transport = PythonStdioTransport(server, python_cmd=sys.executable)
    with TestClient(runpy.run_path(str(api))["app"]) as http:
        assert set(http.get("/openapi.json").json()["paths"]) == {
            f"/{c}" for c in COMMANDS
        }
        async with Client(transport) as mcp:
            tools = await mcp.list_tools()
            assert {t.name for t in getattr(tools, "tools", tools)} == set(COMMANDS)
            for command in COMMANDS:
                results = []
                for mode in ("native", "http", "mcp"):
                    args, data, out = inputs(
                        command, root / command / mode, sample, mode == "http"
                    )
                    if mode == "native":
                        cli = Path(sys.executable).with_name("pdfly")
                        subprocess.run([cli, command, *args], check=True, timeout=30)
                    elif mode == "http":
                        http.post(f"/{command}", json=data).raise_for_status()
                    else:
                        reply = await mcp.call_tool(command, data)
                        assert not reply.is_error
                    results.append(snapshot(command, out))
                assert results[0] == results[1] == results[2], command
                print(f"{command}: matching native, HTTP and MCP outputs")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve()))
