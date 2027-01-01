"""Compare pinned Docling file exports with opt-in HTTP and MCP conversion.

Use only trusted local inputs and an isolated working directory.
See external-applications/docling.md for setup and evidence boundaries.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import runpy
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

REVISION = "07154cdc82500058ad9377bac92beed3de820458"
REPOSITORY = "https://github.com/docling-project/docling"
HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Conversion fixture</title></head>
<body><h1>Conversion fixture</h1><p>İstanbul, café and a synthetic document.</p>
<ul><li>First observation</li><li>Second observation</li></ul>
<table><thead><tr><th>Item</th><th>Count</th></tr></thead>
<tbody><tr><td>Samples</td><td>3</td></tr></tbody></table>
<p><a href="#details">Local details</a></p><h2 id="details">Details</h2>
<p>This input has no external images, stylesheets or scripts.</p></body></html>
"""


REGISTRY_LISTS = {"chart_extraction_preset_ids", "vlm_preset_ids"}
INVALID_PRESETS = {
    "invalid-chart": (
        {"chart_extraction_preset": "intpot_unknown"},
        2,
        "Unknown chart extraction preset",
    ),
    "invalid-vlm": (
        {"pipeline": "vlm", "vlm_model": "intpot_unknown"},
        1,
        "VLM preset",
    ),
}


# Relative sources in invocation order, followed by expected Markdown markers.
# The pinned converter flattens names, so reversing a collision changes the file.
BATCHES = {
    "files": (
        ("docs/item.html", "docs/sub/other.html"),
        {"item.md": "Alpha", "other.md": "Beta"},
    ),
    "directory": (("docs",), {"item.md": "Alpha", "other.md": "Beta"}),
    "collision": (("docs/item.html", "second/item.html"), {"item.md": "Gamma"}),
    "reversed": (("second/item.html", "docs/item.html"), {"item.md": "Alpha"}),
    "mixed-missing": (("docs/item.html", "missing.html"), {}),
}
MIXED_SOURCES = ("inputs/guide.md", "inputs/bad.json", "inputs/fruit.csv")
MIXED_CASES = {
    "formats": (("inputs",), ("md", "csv")),
    "partial-default": (MIXED_SOURCES, ("md", "json_docling", "csv")),
    "partial-never": (MIXED_SOURCES, ("md", "json_docling", "csv")),
}
HTTP_ERRORS = {
    **dict.fromkeys(INVALID_PRESETS, 500),
    "missing": 500,
    "mixed-missing": 500,
    "invalid-format": 422,
    "partial-default": 500,
}


def snapshot(directory: Path) -> dict[str, Any]:
    if not directory.exists():
        return {"exists": False, "entries": {}}
    if directory.is_file():
        return {
            "exists": True,
            "sha256": hashlib.sha256(directory.read_bytes()).hexdigest(),
        }
    return {
        "exists": True,
        "entries": {
            str(path.relative_to(directory)): (
                {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                if path.is_file()
                else {"directory": True}
            )
            for path in sorted(directory.rglob("*"))
        },
    }


def run(checkout: Path, output: Path) -> dict[str, Any]:
    revision = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != REVISION:
        raise ValueError(f"Expected Docling revision {REVISION}, got {revision}")
    if subprocess.check_output(
        ["git", "-C", str(checkout), "status", "--porcelain"], text=True
    ).strip():
        raise ValueError("Use an unchanged Docling checkout")
    spec = importlib.util.find_spec("docling")
    if spec is None or spec.origin is None:
        raise RuntimeError("Install the pinned Docling package first")
    installed = Path(spec.origin).parent
    source = checkout / "docling"
    python_files = sorted(source.rglob("*.py"))
    if not python_files:
        raise RuntimeError("No Docling source files found")
    for path in python_files:
        candidate = installed / path.relative_to(source)
        if not candidate.is_file() or candidate.read_bytes() != path.read_bytes():
            raise RuntimeError(f"Installed source differs: {path.relative_to(source)}")
    license_text = (checkout / "LICENSE").read_text(encoding="utf-8")
    if "MIT" not in license_text:
        raise RuntimeError("Unexpected upstream license")
    output.mkdir(parents=True, exist_ok=False)
    fixture = output / "case.html"
    fixture.write_text(HTML, encoding="utf-8")
    report: dict[str, Any] = {
        "repository": REPOSITORY,
        "revision": revision,
        "license_sha256": hashlib.sha256(license_text.encode()).hexdigest(),
        "verified_python_files": len(python_files),
        "python": sys.version,
        "python_executable": sys.executable,
        "versions": {
            name: importlib.metadata.version(name)
            for name in ("docling-slim", "intpot", "typer", "pydantic")
        },
        "native_workflow_verified": False,
        "generated_consumers_verified": False,
        "full_application_conversion_verified": False,
        "offline_evidence": "Offline environment flags only; no network audit in this driver",
        "commands": [],
    }
    environment = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    executable = Path(sys.executable).with_name(
        "docling.exe" if sys.platform == "win32" else "docling"
    )

    def command(name: str, argv: list[str], destination: Path) -> int:
        before = snapshot(destination)
        result = subprocess.run(
            argv,
            cwd=output,
            env=environment,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        (output / f"{name}.stdout").write_text(result.stdout, encoding="utf-8")
        (output / f"{name}.stderr").write_text(result.stderr, encoding="utf-8")
        report["commands"].append(
            {
                "name": name,
                "argv": argv,
                "exit_code": result.returncode,
                "destination_before": before,
                "destination_after": snapshot(destination),
            }
        )
        return result.returncode

    def native(
        name: str,
        input_path: Path | list[Path],
        destination: Path,
        *options: str,
        from_formats: tuple[str, ...] = ("html",),
    ) -> int:
        sources = input_path if isinstance(input_path, list) else [input_path]
        return command(
            name,
            [
                str(executable),
                "convert",
                *map(str, sources),
                *(arg for fmt in from_formats for arg in ("--from", fmt)),
                "--output",
                str(destination),
                *options,
            ],
            destination,
        )

    try:
        destination = output / "native"
        if native("native-default", fixture, destination) != 0:
            raise RuntimeError(
                "Native setup/conversion failed; inspect native-default.stderr"
            )
        markdown_path = destination / "case.md"
        baseline = markdown_path.read_bytes()
        markdown = baseline.decode("utf-8")
        for expected in (
            "Conversion fixture",
            "İstanbul",
            "café",
            "First observation",
            "Samples",
        ):
            if expected not in markdown:
                raise RuntimeError(f"Missing native document content: {expected}")
        markdown_path.write_text("SENTINEL: pre-existing destination", encoding="utf-8")
        if (
            native("native-overwrite-explicit-md", fixture, destination, "--to", "md")
            != 0
        ):
            raise RuntimeError("Native overwrite failed")
        if markdown_path.read_bytes() != baseline:
            raise RuntimeError("Default/explicit Markdown or overwrite output differs")
        for name, options, expected_files in (
            (
                "native-md-json",
                ["--to", "md", "--to", "json"],
                {"case.md", "case.json"},
            ),
            (
                "native-json-md",
                ["--to", "json", "--to", "md"],
                {"case.md", "case.json"},
            ),
            ("native-duplicate-md", ["--to", "md", "--to", "md"], {"case.md"}),
        ):
            target = output / name
            if native(name, fixture, target, *options) != 0:
                raise RuntimeError(f"Native enum collection failed: {name}")
            if {
                path.name for path in target.iterdir() if path.is_file()
            } != expected_files:
                raise RuntimeError(f"Unexpected native collection outputs: {name}")
            if (target / "case.md").read_bytes() != baseline:
                raise RuntimeError("Repeated selections changed Markdown")
            if "case.json" in expected_files:
                document = json.loads((target / "case.json").read_text())
                if "İstanbul" not in json.dumps(document, ensure_ascii=False):
                    raise RuntimeError("JSON document lost source text")
        report["native_enum_collection_workflow_verified"] = True
        report["native_workflow_verified"] = True
        for name, input_path, options in (
            ("native-missing", output / "missing.html", []),
            ("native-invalid-format", fixture, ["--to", "md", "--to", "not-a-format"]),
        ):
            target = output / name
            if native(name, input_path, target, *options) == 0:
                raise RuntimeError(f"Native rejection unexpectedly succeeded: {name}")
            if any(path.is_file() for path in target.rglob("*")):
                raise RuntimeError(f"Rejected native input left output files: {name}")
        for relative, marker in (
            ("docs/item.html", "Alpha"),
            ("docs/sub/other.html", "Beta"),
            ("docs/ignored.txt", "Excluded"),
            ("second/item.html", "Gamma"),
        ):
            path = output / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f"<html><body><p>{marker}</p></body></html>", encoding="utf-8"
            )
        for case, (sources, markers) in BATCHES.items():
            name = f"native-{case}"
            target = output / name
            status = native(name, [output / source for source in sources], target)
            if status != (1 if case == "mixed-missing" else 0):
                raise RuntimeError(f"Unexpected native exit for {case}: {status}")
            if not markers:
                if target.exists():
                    raise RuntimeError(f"Unexpected partial output for {case}")
                continue
            if set(snapshot(target)["entries"]) != set(markers):
                raise RuntimeError(f"Unexpected native files for {case}")
            for filename, marker in markers.items():
                if (target / filename).read_text(encoding="utf-8").strip() != marker:
                    raise RuntimeError(f"Wrong source exported for {case}: {filename}")
        inputs = output / "inputs"
        inputs.mkdir()
        guide = "# Orchard\n\nHarvest notes."
        (inputs / "guide.md").write_text(guide, encoding="utf-8")
        (inputs / "fruit.csv").write_text(
            "Fruit,Count\nPear,17\nPlum,23\n", encoding="utf-8"
        )
        # Valid JSON, but not a valid Docling document. Unlike a missing path,
        # this reaches conversion and must not erase successful sibling exports.
        (inputs / "bad.json").write_text(
            '{"schema_name":"DoclingDocument","version":"invalid"}', encoding="utf-8"
        )
        for case, (paths, kinds) in MIXED_CASES.items():
            target = output / f"native-{case}"
            flags = ["--fail-on", "never"] if case == "partial-never" else []
            status = native(
                f"native-{case}",
                [output / path for path in paths],
                target,
                *flags,
                from_formats=kinds,
            )
            if status != (1 if case == "partial-default" else 0):
                raise RuntimeError(f"Unexpected native exit for {case}: {status}")
            effects = snapshot(target)
            if set(effects["entries"]) != {"guide.md", "fruit.md"}:
                raise RuntimeError(f"Unexpected mixed exports for {case}")
            if (target / "guide.md").read_text(encoding="utf-8").strip() != guide:
                raise RuntimeError(f"Markdown content changed for {case}")
            table = (target / "fruit.md").read_text(encoding="utf-8")
            rows = [line.replace(" ", "") for line in table.splitlines()]
            if not {"|Fruit|Count|", "|Pear|17|", "|Plum|23|"}.issubset(rows):
                raise RuntimeError(f"CSV content changed for {case}")
            if effects != snapshot(output / "native-formats"):
                raise RuntimeError(f"Partial failure changed valid exports: {case}")
        for case, (params, expected, marker) in INVALID_PRESETS.items():
            name = f"native-{case}"
            destination = output / name
            options = [
                arg
                for k, v in params.items()
                for arg in ("--" + k.replace("_", "-"), v)
            ]
            status = native(name, fixture, destination, *options)
            message = (output / f"{name}.stderr").read_text(encoding="utf-8")
            if (
                status != expected
                or destination.exists()
                or marker not in message
                or "intpot_unknown" not in message
                or "Available presets:" not in message
            ):
                raise RuntimeError(f"Unexpected native preset rejection: {case}")
        policy_blockers = dict.fromkeys(("api", "mcp"), "missing bindings")
        for target, blocker in policy_blockers.items():
            generated = output / f"converted-{target}.py"
            intpot = executable.with_name(
                "intpot.exe" if sys.platform == "win32" else "intpot"
            )
            args = [
                str(intpot),
                "to",
                target,
                str(installed / "cli" / "main.py"),
                "--tool",
                "convert",
            ]
            exit_code = command(
                f"convert-{target}", [*args, "--output", str(generated)], generated
            )
            error = (output / f"convert-{target}.stderr").read_text(encoding="utf-8")
            if exit_code == 0 or generated.exists():
                raise RuntimeError(
                    "Conversion boundary changed; qualify consumers before updating this example"
                )
            if "callback" not in error.lower() or not all(
                name in error
                for name in ("show_external_plugins", "version", "docling_logo")
            ):
                raise RuntimeError(f"Unexpected first conversion blocker: {error}")
            name = f"informational-{target}"
            generated = output / f"{name}.py"
            code = command(
                name,
                [
                    *args,
                    "--callback-policy",
                    "exclusive-informational",
                    "--output",
                    str(generated),
                ],
                generated,
            )
            error = (output / f"{name}.stderr").read_text(encoding="utf-8")
            if code != 1 or generated.exists() or blocker not in error:
                raise RuntimeError(
                    f"Unexpected {name} conversion result: {code}: {error}"
                )
            destination = output / f"doc_{target}.py"
            code = command(
                f"bound-{target}",
                [
                    *args,
                    "--callback-policy",
                    "exclusive-informational",
                    "--recover-helpers",
                    "--output",
                    str(destination),
                ],
                destination,
            )
            if code or not destination.is_file():
                raise RuntimeError(f"CLI conversion failed: see bound-{target}.stderr")
        report["informational_conversion_blockers"] = policy_blockers
        report["first_conversion_blocker"] = (
            "Three CLI parameter callbacks refused before writes; enum collection inspection now succeeds"
        )
        report["expected_refusal_verified"] = True
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        verify_consumers(output, report)
        report["generated_consumers_verified"] = True
        return report
    finally:
        (output / "report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )


def verify_consumers(output: Path, report: dict[str, Any]) -> None:
    import httpx
    import uvicorn
    from fastmcp import Client
    from fastmcp.client.transports import PythonStdioTransport

    import intpot

    module = importlib.import_module("docling.cli.main")
    policy = "exclusive-informational"
    selected = intpot.load(module.__file__).select("convert")
    bound = selected.with_source_bindings(
        module, recover_helpers=True, callback_policy=policy
    )
    api = output / "doc_api.py"
    mcp = output / "doc_mcp.py"
    if api.read_text() != bound.to_api(callback_policy=policy):
        raise RuntimeError("CLI API output differs from Python conversion")
    if mcp.read_text() != bound.to_mcp(callback_policy=policy):
        raise RuntimeError("CLI MCP output differs from Python conversion")
    report["cli_matches_python"] = True
    original = selected.schema.tools[0].source_imports
    added = bound.schema.tools[0].source_imports[len(original) :]
    report["source_bindings"] = [line.split()[-1] for line in added]
    report["explicit_bindings"] = []
    recovered = set(report["source_bindings"])
    if "err_console" not in recovered:
        raise RuntimeError("Missing recovered stderr console")
    report["recovered_stderr_consoles"] = ["err_console"]
    if "HtmlImageFetchMode" not in recovered:
        raise RuntimeError("Missing recovered image-fetch parameter enum")
    report["recovered_enums"] = ["HtmlImageFetchMode"]
    if "_log" not in recovered:
        raise RuntimeError("Missing recovered module logger")
    report["recovered_loggers"] = ["_log"]
    if not REGISTRY_LISTS.issubset(recovered):
        raise RuntimeError("Missing recovered preset lists")
    report["recovered_registry_lists"] = sorted(REGISTRY_LISTS)
    report["recovered_helpers"] = sorted(
        recovered - {"HtmlImageFetchMode", "_log", "err_console"} - REGISTRY_LISTS
    )
    if "export_documents" not in report["recovered_helpers"]:
        raise RuntimeError("Missing recovered export helper")
    report["consumers"] = []

    def cases(target: str):
        for name, formats in (
            ("default", []),
            ("overwrite-explicit-md", ["md"]),
            ("md-json", ["md", "json"]),
            ("json-md", ["json", "md"]),
            ("duplicate-md", ["md", "md"]),
            ("missing", []),
            ("invalid-format", ["md", "not-a-format"]),
            *((name, []) for name in INVALID_PRESETS),
            *((name, []) for name in BATCHES),
            *((name, []) for name in MIXED_CASES),
        ):
            dest = output / f"{target}-{name}"
            control = output / f"native-{name}"
            if name in ("default", "overwrite-explicit-md"):
                control = output / "native"
            if name == "overwrite-explicit-md":
                dest.mkdir()
                (dest / "case.md").write_text("SENTINEL")
            kinds: tuple[str, ...] = ("html",)
            sources: tuple[str, ...]
            if name in MIXED_CASES:
                sources, kinds = MIXED_CASES[name]
            elif name in BATCHES:
                sources = BATCHES[name][0]
            else:
                sources = ("missing.html" if name == "missing" else "case.html",)
            request: dict[str, Any] = {
                "source": [str(output / path) for path in sources],
                "output": str(dest),
            }
            request["from" if target == "api" else "from_formats"] = list(kinds)
            if name == "partial-never":
                request["fail-on" if target == "api" else "fail_on"] = "never"
            if name in INVALID_PRESETS:
                for key, value in INVALID_PRESETS[name][0].items():
                    request[key.replace("_", "-") if target == "api" else key] = value
            if formats:
                request["to" if target == "api" else "to_formats"] = formats
            record: dict[str, Any] = dict(target=target, case=name, request=request)
            report["consumers"].append(record)
            yield name, request, record
            effects = snapshot(dest)
            record["effects"] = effects
            if effects != snapshot(control):
                raise RuntimeError(f"{target} effects differ from native: {name}")

    config = uvicorn.Config(runpy.run_path(str(api))["app"], log_level="critical")
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not worker.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("HTTP server did not start")
                time.sleep(0.05)
            for name, request, record in cases("api"):
                response = httpx.post(
                    f"http://127.0.0.1:{port}/convert", json=request, timeout=180
                )
                record["status"] = response.status_code
                expected = HTTP_ERRORS.get(name, 200)
                if response.status_code != expected or (
                    expected == 200 and response.json() is not None
                ):
                    raise RuntimeError(f"HTTP {name}: {response.status_code}")
        finally:
            server.should_exit = True
            worker.join(timeout=30)
            if worker.is_alive():
                raise RuntimeError("HTTP server did not stop")

    async def verify_mcp() -> None:
        from mcp.shared import exceptions as sdk_errors

        sdk_error = getattr(sdk_errors, "MCPError", None) or sdk_errors.McpError
        transport = PythonStdioTransport(
            mcp, python_cmd=sys.executable, env=dict(os.environ)
        )
        async with Client(transport, timeout=180) as client:
            for name, request, record in cases("mcp"):
                try:
                    result = await client.call_tool(
                        "convert", request, raise_on_error=False
                    )
                except sdk_error as error:
                    # New SDKs reject schema errors before invoking the tool.
                    if (
                        name != "invalid-format"
                        or getattr(error, "error", error).code != -32602
                    ):
                        raise
                    record["protocol_error"] = -32602
                    continue
                record["is_error"] = result.is_error
                if result.is_error != (name in HTTP_ERRORS):
                    raise RuntimeError(
                        f"Unexpected MCP result: {name}: {result.content}"
                    )

    asyncio.run(verify_mcp())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-checkout", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    arguments = parser.parse_args()
    print(
        json.dumps(
            run(arguments.source_checkout.resolve(), arguments.output_dir.resolve()),
            indent=2,
        )
    )
