"""Compare native pdfly text with generated HTTP and stdio MCP responses."""

import asyncio
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pdfly.cli
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from pypdf import PdfWriter
from pypdf.annotations import Link

import intpot


async def compare(root: Path) -> None:
    root.mkdir()
    source = root / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(300, 400)
    writer.add_annotation(0, Link(rect=(1, 2, 30, 40), url="https://example.org/"))
    writer.write(str(source))
    app = intpot.load(pdfly.cli.__file__).select("meta", "pagemeta", "extract_links")
    captured = app.capture_stdout()
    api = captured.write(root / "api.py", "api")
    server = captured.write(root / "server.py", "mcp")
    cli = Path(sys.executable).with_name("pdfly")
    with TestClient(runpy.run_path(str(api))["app"]) as http:
        async with Client(
            PythonStdioTransport(server, python_cmd=sys.executable)
        ) as client:
            for command in ("extract-links", "meta", "pagemeta"):
                for mode in (None, "json", "bad"):
                    key = "format" if command == "extract-links" else "output"
                    args = [str(cli), command, str(source)]
                    payload: dict[str, str | int] = {"pdf": str(source)}
                    if command == "pagemeta":
                        args.append("0")
                        payload["page_index"] = 0
                    if mode:
                        args.extend(["--" + key, mode])
                        payload[key] = mode
                    native = subprocess.run(args, capture_output=True, timeout=15)
                    response = http.post("/" + command, json=payload)
                    if "format" in payload:
                        payload["output_format"] = payload.pop("format")
                    reply = await client.call_tool(
                        command, payload, raise_on_error=False
                    )
                    if mode == "bad":
                        assert native.returncode == 2 and response.status_code == 422
                        assert reply.is_error
                        continue
                    assert native.returncode == 0 and response.status_code == 200
                    assert not reply.is_error and len(reply.content) == 1
                    item = reply.content[0]
                    expected = native.stdout.decode()
                    assert item.type == "text" and expected.strip()
                    assert expected == response.json()["result"] == item.text
                    if mode == "json":
                        assert json.loads(expected)
                print(command, "matched text, JSON and invalid-choice rejection")


if __name__ == "__main__":
    asyncio.run(compare(Path(sys.argv[1]).resolve()))
