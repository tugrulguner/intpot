# Docling: compare local document exports across CLI, HTTP and MCP

This experiment uses the unchanged [Docling](https://github.com/docling-project/docling)
application at commit `07154cdc82500058ad9377bac92beed3de820458` (MIT;
`docling-slim` 2.145.0). It compares native Markdown and JSON files with those
written by generated consumers of the selected `convert` command. Intpot v0.18.0
supports this command with two explicit Python adaptations, not a full app conversion.

## Run the experiment

Use Python 3.11 and this source checkout for the unreleased helper recovery example.
For Intpot v0.18.0 use the [original driver](https://github.com/tugrulguner/intpot/blob/v0.18.0/examples/external_docling.py)
with its explicit list of 11 names. Preserving scalar `Path` inputs does not remove the three parameter
callbacks that block conversion.

```bash
git clone https://github.com/docling-project/docling.git /path/to/docling
git -C /path/to/docling checkout --detach 07154cdc82500058ad9377bac92beed3de820458

uv venv --python 3.11 .venv-docling
source .venv-docling/bin/activate
uv pip install '.[all]' '/path/to/docling[standard]' httpx
python examples/external_docling.py \
  --source-checkout /path/to/docling \
  --output-dir /path/to/new-docling-evidence
```

The output directory must not already exist. The driver verifies the clean pinned
checkout and all installed `docling/**/*.py` source bytes, writes explicitly synthetic
HTML containing Unicode text, a list, a table and a local link, and invokes the actual
installed `docling` and `intpot` console executables. It retains literal commands,
stdout/stderr, exit codes, destination snapshots, output files and a JSON report.
The driver checks default refusals, compares CLI-generated code with the Python
API (`cli_matches_python`), then runs those CLI files over loopback HTTP and stdio MCP against
the native cases below. `generated_consumers_verified` requires matching file
hashes and destination inventories as well as successful responses or expected
errors. `full_application_conversion_verified` stays false.

The official `standard` extra is intentional. An initial installation using only
`[cli,format-html]` installed successfully but its CLI refused local conversion because
its eager local-stack/plugin initialization required `torch`. The standard bundle
resolved that environment prerequisite without changing Docling. This workflow needs
no model-weight download, but installing the standard dependencies is substantially
larger than installing only the HTML parser.

## Native result observed

The actual native commands were equivalent to:

```bash
docling convert case.html --from html --output native
docling convert case.html --from html --to md --output native
```

The default output and explicit Markdown output matched. Repeated `--to md --to json`
and reversed `--to json --to md` selections produced both outputs; duplicate `--to md`
succeeded with one Markdown destination. The driver checks their document content,
not export iteration order. Invalid format validation is also crossed with a valid
`--to md` selection. The driver seeds `case.md`
with sentinel content before the second call and verifies that the real conversion
replaces it with the original Markdown bytes. Heading/text, Unicode, list and table
content are checked. A missing input returned exit 1; an invalid output format returned
exit 2. Neither rejection produced its destination directory or output files in the
recorded run. The report records effects independently of error messages.

### Multiple sources and directories

The driver also passes two paths in one invocation and compares that with passing
their parent directory. With `--from html`, Docling finds the nested HTML file,
ignores a `.txt` sibling and writes both Markdown files directly into the output
directory. HTTP and MCP take the same ordered paths in the `source` array.

**Check for duplicate filenames before exporting.** In the pinned example,
`docs/item.html` and `second/item.html` both write `item.md`. The driver checks
the surviving text in both input orders: the last input wins. Use separate output
directories if both documents must survive.

The mixed case places a missing path after a valid file. Docling resolves these
paths before exporting, so the driver expects failure and no destination directory.
This does not establish rollback after conversion has started.

### A failed batch can still write files

The driver first selects Markdown and CSV from a directory containing `guide.md`,
`fruit.csv` and `bad.json`. It checks the exported heading, paragraph and table
rows. It then passes the files explicitly, placing `bad.json` between the valid
inputs and adding `json_docling` to the accepted formats. The JSON is syntactically
valid but does not describe a valid Docling document.

| Failure policy | Native exit | HTTP | MCP |
| --- | --- | --- | --- |
| Default | 1 | 500 | Tool error |
| `--fail-on never` | 0 | 200 | Success |

Both policies leave `guide.md` and `fruit.md` byte-identical to the directory
control. Neither produces `bad.md`. Check the destination before retrying a
failed call, and don't infer that every input converted from a successful call.

For HTTP use `"fail-on": "never"`; for MCP use `"fail_on": "never"`. The
`consumers` entries in `report.json` record the request, transport outcome and
output snapshot separately. These cases leave `abort_on_error` at its default.

`HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` are set by the driver. Those flags alone
do not prove zero network access. A separate local investigation also reproduced the
native output with Python socket DNS/connect attempts blocked by an audit hook. That
instrumented result covers those Python audit events, not all native-library or
subprocess network paths; it is not a network-sandbox claim.

## Current Intpot boundary

### Generate both servers from the terminal (unreleased)

In the activated environment above, run this in Bash from a fresh output directory.
Keep the trusted package installed: the generated servers execute its imports.

```bash
source_file="$VIRTUAL_ENV/lib/python3.11/site-packages/docling/cli/main.py"
for target in api mcp; do
  intpot to "$target" "$source_file" --tool convert \
    --callback-policy exclusive-informational --recover-helpers \
    --output "doc_${target}.py" || break
done
```

### Refusal controls

Without these options:

```bash
intpot to api "$source_file" \
  --tool convert --output converted-api.py
intpot to mcp "$source_file" \
  --tool convert --output converted-mcp.py
```

Both return exit 1 with callback refusal identifying `convert.show_external_plugins`,
`convert.version` and `convert.docling_logo`. No requested generated file is created.
The driver also repeats both commands with `--callback-policy exclusive-informational`
and separate destinations. On Python 3.11, all three callbacks now pass the opt-in
source checks, including the local table printer inside the plugin callback.
Callback policy alone leaves missing bindings and writes no file. The CLI and
Python recipes no longer name individual globals. Both servers still import
all eleven from the installed command module:

- `recover_helpers=True` finds `_expand_from_formats`, `_is_office_lock_file`,
  `_iter_input_paths_from_directory`, `_require_local_model_stack` and
  `_resolve_asr_options`. These are plain module functions. Importing them keeps
  their original dependencies rather than copying their bodies into the server.
- The `html_image_fetch` parameter already identifies `HtmlImageFetchMode`.
  Recovery checks the live class and its members before importing it for the
  command body. This does not infer unrelated classes from their names.
- `_log` is the registered module logger. Recovery checks the direct assignment
  `_log = logging.getLogger(__name__)` and imports the existing package binding.
  It does not copy logging configuration or call the factory during analysis.
- `export_documents` has literal defaults and `ChunkerType.HYBRID`. Intpot checks
  the live defaults against the function and enum declarations. It imports the
  function rather than copying it or evaluating its default expressions.
- `chart_extraction_preset_ids` and `vlm_preset_ids` come from class methods
  returning `list(cls._presets.keys())`. Intpot verifies the method source and
  compares the existing string lists with the dictionaries in order. It does not
  call those methods again. A mismatch requires an explicit binding.
- `err_console` is a direct `Console(stderr=True)` from `rich.console`, used
  only for `.print(...)` diagnostics. Recovery checks the existing instance and
  the print and buffer methods and properties without calling the constructor
  or reading the stream. It rejects Jupyter display, redirected output,
  replaced dispatch methods, recording, quiet mode, active
  render hooks or live displays. If the installed Rich state cannot be verified,
  review the binding and pass `--source-binding err_console` explicitly.

The checkout driver also sends an unknown chart preset and an unknown VLM model
with `--pipeline vlm`. Native Docling lists available presets and exits 2 and 1,
respectively. Both generated transports must fail without creating a destination
(HTTP 500 and MCP tool error). This checks rejection and file effects, not identical
error text across transports.

```python
import docling.cli.main as module
import intpot

policy = "exclusive-informational"
selected = intpot.load(module.__file__).select("convert")
bound = selected.with_source_bindings(
    module, recover_helpers=True, callback_policy=policy
)
bound.write("doc_api.py", "api", callback_policy=policy)
bound.write("doc_mcp.py", "mcp", callback_policy=policy)
```

Keep the same trusted package installed: importing it executes package code and
does not freeze process state. The policy on `with_source_bindings` only selects
the assessment; generation needs its own opt-in. For `/convert`, send `source`
as a path array, `from` as `["html"]`, `to` as `["md", "json"]` and `output`
as a server-local directory. MCP uses `from_formats` and `to_formats` instead.
Read the files, not the silent command's HTTP null or MCP text. Use isolated,
trusted inputs only: neither transport authorizes paths or prevents overwrites.

Qualification does not run or certify arbitrary callback code. In a separate
Python 3.11.12 check, native `docling convert --version` and `--logo` matched
the callback worker's stdout. Both native `--show-external-plugins` and the
worker raised `NameError` for `BaseFactory` in the local helper annotation.
The driver does not load external plugins to test this. These worker checks
are not requests to generated Docling servers.

At baseline `f167cd4`, the first actual failure was instead Intpot's unconditional
rejection of enum defaults during canonical schema construction. The v0.17.0 release
supports ordinary importable scalar choices and defaults. A real intermediate run
then reached the existing refusal for Docling's three parameter callbacks.
Intpot v0.17.0 also identifies unsupported enum collections during inspection and
supports optional repeatable enum lists and their defaults. The three callbacks
therefore remain the first blocker. Required/positional/nested collections
remain refused rather than becoming unchecked strings.

Source inspection found 76 parameters on Docling's selected `convert` command, including
collections, enum choices, and three eager callback parameters (`show_external_plugins`,
`version`, `docling_logo`). Fixing enum defaults alone would not establish conversion of
this command. No parameters were removed, callbacks disabled, helper wrappers substituted,
or upstream files edited to manufacture a successful result.

## Scope of enum support

The v0.17.0 release implements ordinary importable scalar string-enum parameters
and defaults with detached immutable schema data, normal source-package type imports,
allowed-value validation and rejected-input checks before file effects. Native CLI,
generated CLI, HTTP and MCP exercise a controlled package fixture, not the Docling command.
Optional repeatable `list[Enum]` and `Optional[list[Enum]]` options are also supported
in v0.17.0. The controlled `enum_collection_conformance.py` driver compares
native/generated CLI, real HTTP and stdio MCP file effects: omission, ordered multiple
selections, duplicates and invalid elements. Native `Option(None)` omission remains
None in the pinned experiment environment, not an invented empty list. The separate
legacy Typer floor instead yields [], and inspection preserves that native behavior.
JSON arrays expose an explicit empty-list value; HTTP null follows the installed
FastAPI type/default behavior, whereas nonnullable MCP arrays reject null.
This controlled fixture is not Docling's full converter.

Unimportable/custom/non-string enums, member aliases, case-insensitive choices,
required/positional/nested enum collections, nullable elements and prompt-backed
enum options remain refused. Native prompt-backed omission may abort without file
effects, so it must not silently become an ordinary None default in HTTP/MCP.
These local HTML, Markdown and CSV cases do not qualify plugin execution, model downloads,
other document formats, group lifecycle or concurrent conversions.

The server-side path contract is also distinct from a file-upload/download API and from
safe public filesystem access. This experiment makes neither promise.
