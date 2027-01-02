# Examples

## Runnable capability examples

Start with `universal_app.py` for `App`, serving, and ejection; `cli_app.py`,
`api_app.py`, and `mcp_server.py` are framework inputs for the converters. The
advanced variants add multiple commands, async tools, imports, and HTTP metadata.
`batch_quote.py`, `storage_quote.py`, and `inventory_reservation.py` demonstrate
numeric validation and real receipt effects. The diagnostic teaching scripts include
`semantic_schema.py`, `helper_recovery.py`, `conversion_refusals.py`,
`source_provenance.py`, `binding_chains.py`, and `reference_locations.py`.

### Capability map

- Define once, serve/eject CLI, HTTP and MCP: `universal_app.py`.
- Existing-framework conversion, typed defaults and async tools: `cli_app.py`,
  `api_app.py`, `mcp_server.py`, their `advanced_*` variants and `conversions/`.
- Numeric bounds, helpers, business errors and receipts: `batch_quote.py`,
  `storage_quote.py`, `inventory_reservation.py`.
- Recoverable helpers/constants and shared immutable schema: `helper_recovery.py`,
  `semantic_schema.py`.
- Refusal/assessment, diagnostic context, provenance, binding chains and exact
  references: `conversion_refusals.py`, `diagnostic_context.py`,
  `definition_bindings.py`, `source_provenance.py`, `binding_chains.py`,
  `reference_locations.py`.
- Scalar enum choice and explicit informational adaptation: `informational_text/app.py`.
- Repeatable enum collections, explicit tool selection and informational conversion:
  the three short `convert_*.py` recipes below.
- Plain `list[str]` CLI input, repeated options and file-manifest conversion: `file_manifest.py`
  and the v0.17.0 workflow below.
- Project scaffolding, directory discovery and agent guidance: `project_workflow.py`.

### Bootstrap a real project

The project-tooling commands and this teaching script are available in public v0.17.0.
With Python 3.11 and all extras installed:

```sh
uv sync --all-extras --locked --python 3.11
uv run --no-sync python examples/project_workflow.py --output-dir ./my-new-project
```

It runs the installed `intpot init`, `intpot add skills --agent claude` and
`intpot inspect DIRECTORY --json` commands. The persistent project contains
`server.py`, separate project-local CLI/Python skills under `.claude/skills/`, and
`discovery.json` listing its MCP tools. It prints a shell-quoted command to start the
native stdio MCP server. Existing destinations are refused, not overwritten; no home
agent configuration is edited. Discovery imports Python, so the example scans only
its newly created, trusted scaffold—not arbitrary untrusted directories.

Use Intpot v0.18.0 or later for the pdfly scripts below. The file-manifest,
Cruft, enum, selection and informational examples are available in v0.17.0.
Run commands from the checkout root with Python 3.11 and all extras:

```sh
uv sync --all-extras --locked --python 3.11
printf 'Curiosity & <science>\n' > input.txt
```

Paths in requests refer to the **server filesystem**. These local examples do not
provide uploads, downloads, authentication, or a safe public filesystem boundary.
Start one HTTP server at a time; stop it with Ctrl-C before starting the next.

### Repeatable enum export

`enum_export/app.py` reads UTF-8 text and writes plain text or escaped HTML. Repeat
`--to` for several formats. Omission defaults to text; order and duplicates are retained,
so duplicate formats overwrite the same destination and remain in the output message.
The ordinary optional string-enum list subset is supported, not arbitrary repeatables.

```sh
uv run --no-sync python examples/enum_export/app.py input.txt native-result --to html --to text
uv run --no-sync python examples/convert_enum_export.py --output-dir generated/enum
PYTHONPATH=examples uv run --no-sync uvicorn enum_api:app --app-dir generated/enum --host 127.0.0.1 --port 8000
```

In another terminal, from the same checkout:

```sh
curl --fail-with-body http://127.0.0.1:8000/export -H 'Content-Type: application/json' \
  -d '{"source":"input.txt","output":"http-result","to":["html","text"]}'
PYTHONPATH=examples uv run --no-sync python examples/call_converted_mcp.py enum '{"source":"input.txt","output":"mcp-result","to":["html","text"]}' --server-dir generated/enum
```

The script writes `enum_api.py` and `enum_mcp.py`. The client starts the MCP server,
prints its result, and closes it. Both generated targets retain the source package as
a dependency: keep `examples` on `PYTHONPATH` or install that package. Invalid enum
values are rejected before output files. Native omission can be `None` or `[]` depending
on Typer; this application's default branch handles both. Explicit empty arrays are
not a universal transport-omission contract.

<a id="pdfly-x2pdf-unreleased"></a>
### pdfly x2pdf (v0.18.0)

```sh
uv sync --locked --all-extras --python 3.11
uv pip install 'pdfly==0.7.0' pillow httpx
uv run --no-sync python examples/external_pdfly_x2pdf.py pdfly-x2pdf-results
```

Use a new output directory. The native CLI, loopback HTTP server and stdio MCP
server each receive an image, a two-page PDF and the same image again. Compare
page dimensions and image counts, and verify empty input produces no output.
All paths are local to the server. A failed conversion can leave a partial PDF;
check the response, not just whether a file exists.

<a id="pdfly-signing-and-verification-unreleased"></a>
### pdfly signing and verification (v0.18.0)

```sh
uv sync --locked --all-extras --python 3.11
uv pip install 'pdfly==0.7.0' pillow httpx
uv run --no-sync python examples/external_pdfly_signing.py pdfly-signing-results
```

Use a new output directory. The example creates a disposable test CA and signer,
then signs the same PDF through native `sign`, generated FastAPI (TestClient)
and stdio MCP. Each `check-sign` interface verifies all three PDFs against the
test CA. `capture_stdout()` returns the default and verbose verification text.
Expected failures for a missing signing destination and an unsigned PDF can
produce server error logs. The source stays unchanged.

The temporary signing archive is removed before verification. Only use local
test material. Do not expose these handlers as a network signing service or
install the test CA in a system trust store.

<a id="pdfly-text-unreleased"></a>
### pdfly text (v0.18.0)

```sh
uv sync --locked --all-extras --python 3.11
uv pip install 'pdfly==0.7.0' httpx
uv run --no-sync python examples/external_pdfly_stdout.py pdfly-text-results
```

Use a new directory. The example selects `meta`, `pagemeta` and `extract_links`,
opts into `.capture_stdout()` and compares native text and JSON with FastAPI
responses and stdio MCP results. It also checks invalid choices. Run with the
same terminal width and color settings for each process. The installed helper
must be importable in a new Python interpreter. Binary output is unsupported.

<a id="pdfly-file-paths-unreleased"></a>
### pdfly file paths (v0.18.0)

From the checkout, use a new output directory and Python 3.11:

```sh
uv sync --locked --all-extras --python 3.11
uv pip install 'pdfly==0.7.0' pillow httpx
uv run --no-sync python examples/external_pdfly_paths.py pdfly-path-results
```

The example generates one HTTP app and one stdio MCP server with five commands:
`compress`, `uncompress`, `extract-annotated-pages`, `extract-images` and
`update-offsets`. Each consumer gets its own copy of a synthetic PDF. The driver
compares page dimensions, order and annotation counts, or extracted image names
and bytes, against the native CLI. It does not require file sizes to shrink.
The default annotated-page destination exercises `Path.with_name`; the explicit
image directory exercises `Path.mkdir`. Use trusted server-local paths only.

<a id="pdfly-cat-unreleased"></a>
### pdfly cat (v0.18.0)

Run from the checkout with Python 3.11. Use a new destination directory:

```sh
uv sync --locked --all-extras --python 3.11
uv pip install 'pdfly==0.7.0'
uv run --no-sync python examples/external_pdfly_cat.py pdfly-results
```

The driver selects `cat` from the installed CLI, generates HTTP and stdio MCP
servers, then compares page counts, dimensions and order against native output.
It uses a synthetic three-page PDF, first without a positional tail and then
with a slice, a repeated filename and duplicate page indices. Always supply a
server-local `output` path: pdfly otherwise writes binary data to stdout, which
would disrupt stdio MCP. This is not an upload service, a path-validation
guarantee or a full-app conversion. The generated servers still require pdfly.

**Checkout only (unreleased):** The current driver also submits a missing file
and a directory as the first input in both modes. Native pdfly exits 2, HTTP
returns 422 and MCP reports an invalid input path. No destination is created.
Only the scalar `filename` has this check, not the later filename/range strings.
Use the tagged driver with v0.18.0 for the original file-output cases.

**Checkout only (unreleased):** To return a PDF without an `output` path, run
`uv run --no-sync python examples/external_pdfly_cat.py pdfly-binary --binary`.
The driver generates both servers from the terminal and compares them with
`intpot.load(pdfly.cli.__file__).select("cat").capture_stdout(binary=True)`.
It checks the same explicit files, then omits
`output`, decodes HTTP `result` and MCP text with `base64.b64decode(value, validate=True)`
and compares both to native stdout. With an explicit file, the captured payload
is empty. Only use trusted helpers: all bytes written to `sys.stdout.buffer`
are disclosed. The limit is 1 MiB and the worker timeout is 15 seconds.

To generate the servers yourself, activate the environment from the setup above:

```sh
source .venv/bin/activate
source_file="$(python -c 'import pdfly.cli; print(pdfly.cli.__file__)')"
intpot to api "$source_file" --tool cat --capture-stdout binary -o cat_http.py
intpot to mcp "$source_file" --tool cat --capture-stdout binary -o cat_stdio.py
```

Use `--tool meta --capture-stdout text` instead to return printed metadata.
Capture is opt-in for exactly one tool in a single CLI file. Keep pdfly installed
in the server environment. `--output` here names the generated server, not a PDF.

<a id="plain-string-list-file-manifest-unreleased"></a>
### Plain string-list file manifest (v0.17.0)

`file_manifest.py` hashes server-local source files and records path/label order,
including duplicates. It has no authentication or upload boundary. Create the inputs,
run the native CLI, convert and call HTTP/MCP as follows:

```sh
printf 'first file\n' > createfirst.txt
printf 'second file\n' > createsecond.txt
uv run --no-sync python examples/file_manifest.py createfirst.txt createsecond.txt createfirst.txt --output native.json --label red --label blue --label red
uv run --no-sync python examples/convert_file_manifest.py --output-dir generated/manifest
uv run --no-sync uvicorn manifest_api:app --app-dir generated/manifest --host 127.0.0.1 --port 8000
```

From another terminal, send the generated HTTP body's named object and exercise the
stdio MCP client:

```sh
curl --fail-with-body http://127.0.0.1:8000/manifest -H 'Content-Type: application/json' \
  -d '{"source":["createfirst.txt","createsecond.txt","createfirst.txt"],"output":"http.json","label":["red","blue","red"]}'
uv run --no-sync python examples/call_converted_mcp.py manifest '{"source":["createfirst.txt","createsecond.txt","createfirst.txt"],"output":"mcp.json","label":["red","blue","red"]}' --server-dir generated/manifest
```

The converter emits `manifest_api.py` and `manifest_mcp.py`; the MCP client starts
and closes its server. The generated manifest implementation retains its standard-library
imports; this example does not need an application-package import path. Paths are trusted server-local
filesystem inputs; this workflow does not provide upload handling, authorization, or
a safe public filesystem boundary. API/MCP availability here is not a general claim
for every string-collection shape. This conversion requires v0.17.0 or newer.

### Explicitly select a tool

`selected_tools.py` contains a whitespace-normalizing `slug(text)` command and a
separate callback-guarded command. Full-app conversion refuses the callback; selecting
`slug` preserves its required input without editing the source registry.

```sh
uv run --no-sync python examples/selected_tools.py slug 'Hello World'
# hello-world
uv run --no-sync python examples/convert_selected_tools.py --output-dir generated/selected
uv run --no-sync uvicorn selected_api:app --app-dir generated/selected --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
curl --fail-with-body http://127.0.0.1:8000/slug -H 'Content-Type: application/json' -d '"Hello World"'
uv run --no-sync python examples/call_converted_mcp.py selected '{"text":"Hello World"}' --server-dir generated/selected
```

The HTTP body is a **JSON string**, because this generated operation has one body
parameter. MCP uses the named object. Both return `hello-world` in their native
envelopes. The converter writes `selected_api.py` and `selected_mcp.py`; selection is
not full-application conversion or permission to bypass selected-tool guards.

### Explicit informational callback policy

`convert_informational.py` reuses the unchanged `informational_text/app.py` and opts
into `exclusive-informational`. Default callback conversion still refuses. Use
Python 3.11: parameter callbacks exposing deferred `__annotate__` providers on the
tested Python 3.14 are refused without evaluating those providers.

```sh
uv run --no-sync python examples/informational_text/app.py --version --format invalid
uv run --no-sync python examples/convert_informational.py --output-dir generated/info
PYTHONPATH=examples uv run --no-sync uvicorn informational_api:app --app-dir generated/info --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
curl --fail-with-body http://127.0.0.1:8000/convert -H 'Content-Type: application/json' \
  -d '{"source":"input.txt","output":"http-info.html","format":"html"}'
curl --fail-with-body http://127.0.0.1:8000/convert -H 'Content-Type: application/json' \
  -d '{"version":true,"format":"invalid"}'
PYTHONPATH=examples uv run --no-sync python examples/call_converted_mcp.py informational '{"version":true,"format":"invalid"}' --server-dir generated/info
```

The ordinary request writes escaped HTML. A single information flag prints
`informational-text 1.0` before irrelevant conversion fields are validated. Simultaneous
`version=true` and `formats=true` reject; unordered requests do not emulate CLI token
order. Generated filenames are `informational_api.py` and `informational_mcp.py`.
Workers need the original package on `PYTHONPATH`. Active callbacks are trusted Python;
fresh workers isolate captured output, not arbitrary effects or shared mutable state.
See [the complete informational example](informational_text/README.md) for limits.
Full Docling conversion is not established.

## Repeatable enum-option conformance

Run `python examples/enum_collection_conformance.py --output-dir /path/to/new-evidence`
from the synchronized checkout. It creates a synthetic package and compares native CLI,
generated CLI, real loopback HTTP and stdio MCP, including defaults, ordered duplicate
selections and invalid-element rejection before files. This is not Docling conversion.

## Existing third-party applications

[The Docling experiment](external-applications/docling.md) compares native HTML,
Markdown and CSV conversion with generated loopback HTTP and stdio MCP. It checks
nested directories, filename collisions, missing inputs and files left behind
when one document in a batch fails to convert.
Run `external_docling.py` with the pinned package installed.
The selected command requires trusted package imports and informational callback
handling; unadapted conversion still refuses. The selected export workflow requires
v0.18.0 or later. This checkout's driver uses unreleased `recover_helpers=True`
to import six functions, one parameter enum, the module logger, two registry
key lists and the Rich stderr console. No `--source-binding` flags are needed.
It checks invalid chart and VLM presets as well as file exports through both
CLI-generated servers.
Use the matching tagged driver for v0.18.0.
This does not establish full-app conversion.

[The trkit case study](external-applications/trkit.md) compares a packaged Turkish
slug command through its original CLI, generated HTTP and real MCP stdio server.
Run `external_trkit.py` after installing its pinned source; the generated files and
copy-paste commands are described in the guide. This exercises required text, an
omitted/custom separator, Unicode, missing input and helper errors without editing
upstream source. Only the selected workflow is qualified (available in v0.17.0).

[The csv2vcard case study](external-applications/csv2vcard.md) runs an unmodified,
pinned contact-conversion CLI, retains real vCard artifacts, and records current
Intpot discovery/conversion boundaries. Run it with `external_csv2vcard.py`; it
does not claim that the full third-party application converts successfully.

<a id="cruft-project-creation-unreleased"></a>
### Cruft project creation (v0.17.0)

[The Cruft case study](external-applications/cruft.md) exercises an unchanged,
pinned application's selected noninteractive project-creation command. Run
`external_cruft.py` with its separately installed official package. It compares
native CLI, live HTTP and real stdio MCP, including project/tracking-file bytes,
existing-destination rejection and explicit overwrite. Its local Cookiecutter
template is explicitly synthetic. This qualifies the selected workflow and the
silent-result adaptation, not Cruft's full application or interactive behavior.

## Runnable application conversions

These are standalone Python applications generated from the three source examples,
not test fixtures. They include the supported business helpers and numeric validation,
and do not import intpot. The application-led numeric conversion guarantees are available
in v0.17.0.

```bash
uv sync --all-extras --locked --python 3.11
```

### Storage-cost and inventory CLIs

```bash
uv run --no-sync python examples/conversions/storage_quote_to_cli.py 100 --days 30
# {'cost': 120.0, 'size_gb': 100, 'days': 30, 'replicas': 2}

uv run --no-sync python examples/conversions/inventory_reservation_to_cli.py 25 --packs 3
# {'quantity': 25, 'packs': 3, 'cost': 900}
```

Optional `--receipt ./receipt.txt` writes a result after successful validation and
business-policy checks. Size `0` and quantity `0` are rejected. A reservation of
`100 --packs 2` exceeds available stock and fails without writing a receipt.

### Batch-order and inventory HTTP APIs

Start the batch-order API in one terminal:

```bash
uv run --no-sync python examples/conversions/batch_quote_to_api.py
```

Call it from another terminal:

```bash
curl --fail-with-body http://127.0.0.1:8000/quote \
  -H 'Content-Type: application/json' -d '{"quantity":3}'
# {"result":75}
```

Stop that server with Ctrl-C before starting the inventory API, which also uses port 8000:

```bash
uv run --no-sync python examples/conversions/inventory_reservation_to_api.py
```

```bash
curl --fail-with-body http://127.0.0.1:8000/reserve_inventory \
  -H 'Content-Type: application/json' -d '{"quantity":25,"packs":3}'
# {"quantity":25,"packs":3,"cost":900}
```

Both servers bind only to loopback. These examples use in-process policy calculations,
not persistent stock transactions or authenticated production services.

### Batch-order and storage MCP servers

`call_converted_mcp.py` starts each standalone server as a subprocess, calls its tool
through MCP stdio, prints the returned content and closes the connection:

```bash
uv run --no-sync python examples/call_converted_mcp.py batch '{"quantity":3}'
# 75

uv run --no-sync python examples/call_converted_mcp.py storage '{"size_gb":100,"days":30}'
# {"cost":120.0,"size_gb":100,"days":30,"replicas":2}
```

To connect another MCP client directly, configure its command as the environment's Python
and its argument as `examples/conversions/batch_quote_to_mcp.py` or
`examples/conversions/storage_quote_to_mcp.py` (use absolute paths outside this checkout).
The server runs on stdio; it is not an HTTP endpoint.

## Run the current source examples

The application-led conversion examples below are available in public v0.17.0.

```bash
uv sync --all-extras --locked --python 3.11
uv run --no-sync python scripts/verify_generated_examples.py
```

The verifier runs existing framework/diagnostic smoke tests **and all three application
conformance drivers**. They compare results, omitted defaults, invalid/missing inputs,
business errors and receipt effects through actual framework consumers. No network
server is left running. Native error/response formats can differ; explicit-null coercion
is not covered by the shared finite numeric input domain.

Run an individual application comparison with:

```bash
uv run --no-sync python examples/application_conformance.py
uv run --no-sync python examples/api_application_conformance.py
uv run --no-sync python examples/mcp_application_conformance.py
```

Each command prints a JSON report after its assertions pass. Valid calls write temporary
receipts; invalid inputs and business errors must not write them. Temporary files are
removed on exit. The batch-order comparison includes a low-level generated CLI check;
public same-source conversion remains refused.

`inventory_reservation.py` starts from MCP: numeric validation, defaults, stock-limit
policy and receipt effects. Run `mcp_application_conformance.py` for original native MCP
and generated CLI/HTTP comparison (available in v0.17.0).

`storage_quote.py` is an HTTP storage-cost service with typed inclusive bounds, defaults,
ordinary helpers and receipt side effects. Run `api_application_conformance.py` to compare
its original HTTP and generated CLI/MCP consumers. This API-source numeric-validation
capability is available in v0.17.0.

`batch_quote.py` is a real bounded-order Typer CLI with same-module helpers, defaults
and receipt side effects. `application_conformance.py` executes the original and
generated CLI/API/MCP consumers and verifies valid totals, rejected inputs and failures
before receipt writes. Numeric-range conversion is available in v0.17.0.

`reference_locations.py` requires v0.16.0 or newer. It runs an original
HTTP API with a dynamic binding, checks exact original identifier ranges and Python/CLI
JSON parity, then proves unchanged refusal before writes and unavailable ranges after
a source change.

`binding_chains.py` requires v0.15.0 or newer. It runs a helper-backed
original HTTP API and generated CLI, then explains an explicitly caller-authored
incomplete schema. A separate real-source refusal verifies CLI/Python report parity
and no output writes; the synthetic fixture does not expand source recovery.

`source_provenance.py` (requires v0.14.0 or newer) executes an original HTTP API
with TestClient, verifies tool/helper definition coordinates, compares Python and
CLI JSON assessments, and preserves refusal before writes. Dynamic/synthetic
metadata stays unavailable; definition bounds are not exact missing-name positions.

This directory contains example source files and their generated conversions.

## Source Files

### Basic

| File | Framework | Description |
|------|-----------|-------------|
| `cli_app.py` | Typer CLI | Two commands: `add` and `greet` |
| `mcp_server.py` | FastMCP | Two tools: `add` and `greet` |
| `api_app.py` | FastAPI | Two endpoints: `/add` and `/greet` |

### Advanced

| File | Framework | Description |
|------|-----------|-------------|
| `advanced_cli.py` | Typer CLI | Task manager with `json`, multiple commands, booleans |
| `advanced_mcp.py` | FastMCP | Notes server with `hashlib`, `datetime`, `json`, async tools |
| `advanced_api.py` | FastAPI | User CRUD with `Body(...)`, `Optional`, path params, multiple HTTP methods |
| `dependency_api.py` | FastAPI | Authenticated profile route with `Depends()`; intentionally rejected by CLI/MCP conversion |

## Definition-binding diagnostics

`definition_bindings.py` exercises the eager diagnostics published in v0.11.1 and the
v0.12.0 string/postponed-annotation name check. It creates a
temporary FastAPI source with a Pydantic `Model` annotation and requests the original endpoint.
It then reports `missing_definition_binding` for MCP and `missing_annotation_binding` for CLI.
Both conversions raise `MissingBindingError` before any output directory, even with scaffold opt-in.

```bash
uv run --all-extras --with httpx python examples/definition_bindings.py
```

This checks missing global roots; it does not recover classes or certify complete annotation resolution.
The example starts no network server and removes its temporary source on exit.

## Generated Conversions

The `conversions/` directory contains 18 standalone conversion outputs: 6 basic,
6 advanced and 6 application conversions listed above. `bash scripts/demo.sh`
regenerates all of them from their source applications.

### Basic

| Output File | Command |
|-------------|---------|
| `conversions/cli_to_mcp.py` | `intpot to mcp examples/cli_app.py` |
| `conversions/cli_to_api.py` | `intpot to api examples/cli_app.py` |
| `conversions/mcp_to_cli.py` | `intpot to cli examples/mcp_server.py` |
| `conversions/mcp_to_api.py` | `intpot to api examples/mcp_server.py` |
| `conversions/api_to_cli.py` | `intpot to cli examples/api_app.py` |
| `conversions/api_to_mcp.py` | `intpot to mcp examples/api_app.py` |

### Advanced

| Output File | Command |
|-------------|---------|
| `conversions/advanced_cli_to_mcp.py` | `intpot to mcp examples/advanced_cli.py` |
| `conversions/advanced_cli_to_api.py` | `intpot to api examples/advanced_cli.py` |
| `conversions/advanced_mcp_to_cli.py` | `intpot to cli examples/advanced_mcp.py` |
| `conversions/advanced_mcp_to_api.py` | `intpot to api examples/advanced_mcp.py` |
| `conversions/advanced_api_to_cli.py` | `intpot to cli examples/advanced_api.py` |
| `conversions/advanced_api_to_mcp.py` | `intpot to mcp examples/advanced_api.py` |

`dependency_api.py` deliberately exercises FastAPI `Depends()`. It remains runnable and
inspectable, but conversion to CLI or MCP is expected to fail before writing output until
[dependency mapping](https://github.com/tugrulguner/intpot/issues/20) is implemented. The
demo verifies both rejection paths while retaining the complete supported conversion set.

## Regenerating

To regenerate all conversions, verify the expected dependency rejections, and execute the
selected checked-in generated CLI/API/MCP artifacts, the dependency FastAPI route,
and all three application conformance suites:

```bash
bash scripts/demo.sh
```
