# intpot Python API

**Verified relative imports (v0.17.0+):** for a normally imported framework instance,
source imports relative to its callable package may be emitted absolutely only when
the existing package context resolves to an already-loaded module/export matching the
live global binding by identity. No candidate import or dynamic attribute hook is used.
The package stays a runtime dependency. `intpot.load(imported_app)` remains supported.
Regular-package file paths are also supported (v0.17.0+) with qualified package
context and normal import caching. Cached modules from a different source tree refuse
rather than being overwritten; use a fresh process when changing trees or source.
Standalone files keep isolated loading without adding their directory to sys.path.
Root CLI lifecycle equivalence remains outside this guarantee.

**intpot** exposes two APIs: `intpot.App` for defining tools once and serving them as a
CLI, API, or MCP server, and `intpot.load()` for converting existing framework code
programmatically.

## When to Use

- Define tools once and serve or export them in any framework — `App`
- Convert apps inside scripts, build tools, or CI — `load()`
- Inspect an app as stable framework-neutral data — `.schema`
- Generate from a live app instance rather than a file — `load(instance)`

## `intpot.App` — write once, serve everywhere

```python
from intpot import App

app = App("my-app")

@app.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

The tool's name and description default to the function name and its docstring. Override
either — useful when the docstring explains the code to a maintainer but an agent needs
different wording:

```python
@app.tool(name="lookup", description="Look up a customer by account number.")
def fetch_customer_record(account_id: str) -> dict:
    """Hit the accounts table. Caller must have validated account_id."""
    ...
```

`async def` tools work in every mode. Variadic tool signatures using `*args` or `**kwargs`
are rejected because they cannot expose one consistent CLI, API, and MCP interface; use
explicit named parameters instead.

### Serving and exporting

```python
app.serve(mode="cli")                     # run as a Typer CLI
app.serve(mode="api", port=8000)          # FastAPI on 127.0.0.1 by default
app.serve(mode="api", host="0.0.0.0")     # opt in to network exposure
app.serve(mode="mcp")                     # FastMCP server

cli_code = app.eject("cli")               # standalone source, as a string
api_code = app.eject("api")
mcp_code = app.eject("mcp")
```

`serve(mode="api")` and `eject("api")` expose the same HTTP interface: arguments come
from a JSON request body.

## `intpot.load(source)` — convert existing code

Accepts a file path or a live app instance; returns an `IntpotApp`.

```python
import intpot

app = intpot.load("mcp_server.py")

from fastmcp import FastMCP
mcp = FastMCP("my-server")

@mcp.tool()
def greet(name: str) -> str:
    return f"Hello, {name}!"

app = intpot.load(mcp)
```

`load()` executes the file to find the app instance — treat unfamiliar sources with the
same caution as `exec`.

### `IntpotApp`

Since v0.17.0, `selected = app.select("mapping")` returns an independent conversion view
of exact canonical source tool names, preserving source order and immutable metadata.
Use `selected.assess()`, `.project()`, `.write()` or `.to_*()` normally. Ordinary flat
Typer sources can skip detailed inspection of unselected commands; other sources still
require full inspection. Empty, duplicate and unknown selections fail; selected
callbacks/dependencies/missing bindings still refuse and scaffold permission cannot bypass
them. Selection does not mutate the original framework application or its wrapper.

```python
app = intpot.load("server.py")

cli_code = app.to_cli()                   # generated source, as a string
mcp_code = app.to_mcp()
api_code = app.to_api()

app.write("output/cli_app.py", "cli")     # generate and write, returns the Path
app.write("output/cli_app.py", "cli", encoding="latin-1", overwrite=False)

print(app.source_type)                    # SourceType.MCP / CLI / API
print(app.schema.to_dict())               # inspect canonical source semantics
api_schema = app.project("api")           # inspect target semantics before generation
```

`write()` writes UTF-8 and replaces an existing file. `encoding` chooses the source-file
encoding — UTF-8, Latin-1, cp1252, or ASCII — all ASCII-compatible, because Python cannot
load source that is not; anything other than UTF-8 gets a PEP 263 encoding declaration on
the first line. `overwrite=False` creates the file exclusively and raises `FileExistsError`
rather than replacing a file that already exists, including one created while the code was
being generated. Text that came from the source is written as it was written, so a source
holding characters the chosen encoding cannot represent is refused with `ValueError`
instead of being written unreadable.

Calling `to_cli()` on a source that is already a CLI raises `ValueError`; same for the
other two.

Generated strings still need runtime verification. Successful generation does not prove
the result works: compile it, import it with its runtime dependencies installed, then
invoke a real CLI command, API request, or MCP tool.

Current unsupported or lossy conversions include nested Typer sub-apps, repeatable CLI options other than the bounded optional
string-enum list subset and plain `list[str]` forms described below, some FastAPI `Annotated[..., Body(...)]` parameters, factory-created apps, and
routes with multiple HTTP methods. FastAPI `Depends()`, `Security()`, nested, and
route/router/app-level dependencies remain available through `.tools` and `inspect_app`,
but `.to_cli()`, `.to_mcp()`, and `.write()` raise
`intpot.UnsupportedFastAPIDependencyError` rather than emit broken code. Full dependency
mapping remains tracked in issue #20. A body that cannot be recovered becomes a
missing implementation; conversion raises `intpot.MissingFunctionBodyError` before output
writes. Use `allow_scaffold=True` only to generate explicitly unimplemented scaffolds.

Typer/Click parameter callbacks remain inspectable as `unsupported_callback=True` on
parameter metadata (`to_dict()` includes the marker only when true). CLI-to-API/MCP
projection and generation raise `intpot.UnsupportedCLIParameterCallbackError`, naming
all affected tools/parameters and the target, rather than dropping callback validation or
transformation. Assignment-style and `Annotated` declarations are detected. The CLI
reports refusal on stderr with exit status 1 before writing output; `--dry-run` also
refuses. This is a focused known-loss guard, not a general conversion assessment or
callback transpiler. Source CLI behavior is unchanged.

intpot carries direct import statements referenced by a tool body. It does not yet copy
same-module helpers, constants, classes, models, or closure values. It does not discover
or install transitive dependencies across imported modules. Direct file loading does not
add the source directory to `sys.path`, so sibling imports may require installing the
package or setting `PYTHONPATH`. intpot does not reproduce configuration or provision
external services.

## Canonical application schema

Both `intpot.App` and `IntpotApp` expose `.schema`, an immutable
`ApplicationSchema`. It contains immutable `ToolSchema` and `ParameterSchema` records;
`.project("cli" | "mcp" | "api")` returns the exact target semantics used for
generation without mutating the source snapshot. `.to_dict()` provides a sentinel-free,
JSON-compatible representation for inspection. Non-JSON-native defaults use unambiguous
`{"$intpot": {"type": ...}}` envelopes. Enum and opaque defaults, plus temporal defaults
with timezone or `fold` semantics, are rejected rather than exposed through the frozen
schema.

```python
schema = app.schema
print(schema.name, schema.source_type, schema.target_type)
print(schema.to_dict())

for tool in schema.tools:
    print(tool.name, tool.description, tool.return_type, tool.is_async)
    for param in tool.parameters:
        print(param.name, param.type_annotation, param.required)
```

`.tools` remains available for compatibility and returns copied mutable `ToolInfo`
metadata. Copyable defaults are detached; opaque defaults that Python cannot copy remain
available by identity, so mutating such a default can mutate runtime state. Canonical
generation still rejects those opaque values through `.schema`.

```python
for tool in app.tools:
    print(tool.name, tool.description, tool.return_type, tool.is_async)
    for param in tool.parameters:
        print(f"  {param.name}: {param.type_annotation}")
        print(f"    required={param.required} default={param.default}")
```

`ToolInfo` fields: `name`, `description`, `parameters`, `return_type`, `http_method`,
`function_body`, `is_async`, `route_path`, `dependencies`, `source_imports`,
`interface_name`, `operation_id`, `route_summary`, `route_description`, `route_tags`,
`route_deprecated`, `support_definitions`, `source_location`, `support_source_locations`,
`source_digest`, `support_source_digests`. `name` is a Python-safe binding; `interface_name` preserves an explicit
framework-visible spelling such as `send-email` when it differs.

`ParameterInfo` fields: `name`, `type_annotation`, `default`, `description`,
`param_source`, `placement`, `binding_name`, `interface_name`, `aliases`,
`unsupported_callback`, `minimum`, `maximum`, `unsupported_numeric_range`,
`unsupported_api_numeric_range`, `unsupported_mcp_numeric_range`, `string_enum`,
`minimum_items`, `plain_cli_scalar`, `path_checks`,
`informational_callback`, plus a
`required` property. `binding_name` preserves a source callable's valid Python parameter
spelling when canonical sanitization changes it. `interface_name` is the primary
framework-visible parameter spelling; `aliases` retains exact additional Typer/Click
option declarations such as `--customer-id` and `-c`. `placement` is the explicit target
location selected by a projection (`cli_argument`, `cli_option`, `api_body`, `api_query`,
`api_header`, `api_path`, or `mcp_parameter`); source inspection may leave it as `None`.

`minimum_items` is optional metadata (`None` or `1`), copied through mutable/immutable
records, hashing and JSON; absent values are omitted. It records only an explicitly
required CLI variadic list's minimum, never an API/MCP required-array inference.
Intpot v0.17.0 and later support native `list[str]` required variadic arguments (at least one
value) and optional repeatable `list[str]` options, retaining order, duplicates, and
source builtin normalization (`None` on modern Typer, `[]` on the legacy floor).
Outer `Optional[list[str]]` repeatable options are supported.

**Scalar path checks (unreleased):** Ordinary CLI-to-HTTP and CLI-to-MCP
conversion checks Typer `Path` and `Path | None` arguments and options with
`exists=True` on each request. `file_okay`, `dir_okay`, `readable`, `writable`
and `resolve_path` follow the source declaration. Missing or disallowed paths
produce HTTP 422 or an MCP tool error before the command runs. Use trusted
server-local paths only. This is not authorization or an upload mechanism. The
checks exclude lists, dash-enabled paths and custom parsers. For checked paths,
omit `path_type` or use `path_type=Path`; other overrides stop conversion before writing.
`path_checks` is immutable schema metadata and omitted from JSON when absent.

Intpot v0.18.0 supports required positional `list[Path]` and
`list[Annotated[Path, typer.Argument(...)]]` use `list[pathlib.Path]` with
`minimum_items=1`. HTTP and MCP preserve order and duplicates. Only pass trusted
server-local paths; no uploads or filesystem validation. Optional path lists,
repeatable path options and custom parsers are unsupported.

Intpot v0.18.0 supports `list[str] | None = typer.Argument(None)` as an optional
positional string list with no minimum. Omission follows native Typer behavior.
Other positional list defaults, nested collections, nullable elements, and
context/environment/prompt/parser/factory-dependent forms refuse before writes.
Required repeatable options also refuse before writes.

For one trusted CLI command, `app.with_source_bindings(module, *names)` (v0.18.0)
returns a new view importing explicit body globals missing on both HTTP and MCP
from the loaded command package. Keep it installed; imports run package code,
not a snapshot. Pass `callback_policy="exclusive-informational"` separately
for assessment and generation when needed. See `examples/external_docling.py`
for selected local HTML exports, not full Docling conversion or filesystem safety.

Unreleased checkout only: `app.with_source_bindings(module, *names, recover_helpers=True)`
also imports unambiguous, source-verified top-level functions without decorators.
Positional and keyword-only defaults must match immutable scalar literals,
tuples of supported values or directly named members of local string enums
with literal declarations. Mutable and computed defaults remain explicit.
It can reuse an inspected string-enum parameter type if the same
command module still exports that exact class with unchanged members. Serialized
metadata alone is insufficient. A direct `log = logging.getLogger(__name__)`
assignment also qualifies if the binding is the registered module logger.
For a direct `ids = Options.names()` assignment, recovery can also reuse a
nonempty plain list of strings when the same-package imported class exposes a
verified class method returning only `list(cls.registry.keys())`. The class's own
plain dictionary must have exactly those string keys in order. Inspection does
not rerun the method; this is a current-value check, not a history of mutations.
Recovery also recognizes `from rich.console import Console` followed by an
unambiguous `errors = Console(stderr=True)` used only for `errors.print(...)`.
The existing console must have verified non-Jupyter output, unchanged print
and buffer dispatch, and no explicit file, recording, quiet mode, live display
or render hooks. Missing Rich state requires an explicit binding.
Other runtime values remain explicit. This imports trusted package code and
does not guarantee anything about its side effects.
The unreleased `to api` and `to mcp` equivalents use one packaged file, one
`--tool`, repeatable `--source-binding NAME` and optional `--recover-helpers`.

**The type field is `type_annotation`, not `annotation`.** `default` is a private sentinel
when the parameter is required — check `param.required` rather than comparing against
`None`.

`unsupported_callback` records a source CLI parameter callback as a boolean, never the
callable itself. It survives immutable schema and detached compatibility round trips;
Default API/MCP generation refuses it. This does not add callback support to `App.tool()`.
`informational_callback`, when present, is pure immutable candidate identity metadata
for an already-loaded eager boolean callback, not permission to run it. Decoding does
not import code. Live captures retain separate weak export identity evidence and a
code snapshot; inspection never calls the callback. The callback refusal stays active
regardless of this candidate field or scaffold permission. Deferred/custom annotation
providers remain unqualified: reading annotations must not execute a provider.
Experimental source-checkout-only `to_api(callback_policy="exclusive-informational")`
and matching `to_mcp(...)` adapt verified eager informational callbacks: at most one flag may be true,
conflicts reject, normal inputs stay typed, and information returns a result-text object.
A bounded fresh worker invokes the original callback package; this is not shared-state
or lifecycle equivalence. Dynamic environment/default-map activation stays refused.
The generated MCP tracer has been exercised on FastMCP 4.1.2 / MCP 2.2.0,
2.14.7 / MCP 1.30.0 and 2.0.0 with MCP 1.12.4 and 1.6.0. Older protocols
without structured output return checked native text instead; no validation is disabled.
These are bounded workflow checks. `assess()`, `project()` and `write()` accept the same
programmatic policy; projected `ApplicationSchema.callback_policy` directs standalone
generation. A legacy `to_tools()` list restores callback refusal because it cannot carry
application-level policy. Runtime qualification uses Python 3.11; callbacks exposing
`__annotate__` providers, including ordinary callbacks on tested Python 3.14.9, remain
refused without reading their annotations. Registry preflight must precede native
Typer tree construction, including whole `Annotated` type aliases, argument callbacks
and opaque/overridden command signatures; registered
inspection retains the parameter and refusal. Do not claim Python 3.14 callback adaptation.
The CLI exposes the same explicit
`--callback-policy exclusive-informational` on `to api`, `to mcp` and `inspect`
in Intpot v0.17.0 and later.

`param_source` is `ParamSource.query` / `header` / `path` / `body` for FastAPI sources
that declared one, otherwise `None`.


**Terminal equivalents (unreleased):** With one trusted CLI source file and one
`--tool`, `intpot to api` and `intpot to mcp` accept `--capture-stdout text` for
`.capture_stdout()` or `--capture-stdout binary` for `.capture_stdout(binary=True)`.
Do not combine capture with binding, recovery or callback flags.

**Binary CLI results (unreleased):** `app.select("cat").capture_stdout(binary=True)`
returns Base64 in HTTP `result` and MCP text. Decode with `base64.b64decode(value,
validate=True)`. Use only for a trusted synchronous imported helper forwarding
all inputs once (positional prefix, then direct keyword values). Supported scalar
inputs and plain CLI string lists qualify. Only `sys.stdout.buffer` writes are
captured, not raw descriptors or stderr. Text writes, over 1 MiB or a 15-second
timeout fail the call. Explicit file writes may yield an empty payload and are
not rolled back. This does not enable uploads or protect server-local paths.

**Printed CLI results (v0.18.0):** Use `app.select("meta").capture_stdout()` only
for trusted CLI commands forwarding all scalar arguments in order to one
installed synchronous module helper. HTTP `result` and MCP text include all
printed text, not stderr or binary data. Each call starts a fresh interpreter
with a 15-second timeout and a 1,048,576-character output limit. Do not use
this for explicit returns, direct prints or helpers relying on shared state.
Custom parsers and unsupported annotations such as `datetime` and `UUID` are
refused even when inspection displays a string input. `plain_cli_scalar` records
an exact `str`, `int`, `float` or `bool` annotation matching the inspected type
without a custom parser or Click type. Paths and enums use separate checks.

**Ordinary CLI string enums (v0.17.0+):** `string_enum` is detached immutable
`StringEnumSpec(module, name, members, nullable)` metadata. The initial subset is a
module-level `str, Enum` or `StrEnum` exported by an already-loaded regular package.
Intpot v0.18.0 also accepts a direct `Enum` subclass with distinct
plain string values. This does not extend to lists of plain `Enum` members or
turn output printed by imported helpers into a response.
Defaults use immutable `StringEnumDefault(enum, member)` descriptors, not live enum
objects. JSON includes the descriptor only when present; its data-only `from_dict`
helpers do not import modules. Live captures also retain weak, process-local identity
evidence outside the schema, so replacing an export with an identical-member class
refuses before writes. Fresh captures are independent; JSON-decoded descriptors
carry data snapshots, not proof of an earlier process identity. Generated annotations/defaults import the original
package enum with collision-safe aliases, preserving instances and allowed-value
validation. The original application package remains a dependency. Local/unimportable,
custom/non-string enums, duplicate-value aliases and case-insensitive choices are refused.
Optional repeatable `list[Enum]` and `Optional[list[Enum]]` CLI options carry `many=True`
(omitted from scalar JSON). Generated typed arrays retain enum instances, order,
duplicates and native None/empty/nonempty defaults. Required/positional/nested
collections, tuple annotations and nullable elements remain refused. HTTP uses the
option alias, MCP the canonical parameter name. Explicit HTTP null follows the installed FastAPI
type/default behavior (legacy versions can treat it as omission); nonnullable MCP
arrays reject explicit null. Option(None) omission is measured with the installed
Typer builtin converter: modern versions preserve None, the legacy floor yields []. Explicit `click_type` and `parser` overrides on enum parameters
and enum default factories, explicit `envvar` declarations, effective automatic environment option bindings, context-default-map-backed enum parameters, custom lookup containers, token normalization, resilient parsing or prompt-backed options are also refused in both constructed and registered-command inspection, before writes
even with scaffold permission. Enum module components, type/member names and introduced aliases must preserve exact spelling under Python NFKC identifier normalization. Non-stable names are refused, not rewritten; stable Unicode remains supported. This does not add API/MCP-source enum recovery or general
callback translation. Existing live `App` callable/default behavior remains separate.

### `intpot.inspect_app(source_type, app_instance)`

Low-level: extract `ToolInfo` from a live instance without wrapping it.

```python
from intpot import SourceType, inspect_app

tools = inspect_app(SourceType.MCP, mcp_instance)
```

## Installation

```bash
pip install intpot[all]   # install both framework runtimes
```

Install `[mcp]` or `[api]` when intpot must inspect or load a source using that framework,
or when you import, serve, or invoke that target. Emitting source text alone does not
require the target extra, but verifying or running the emitted program does.


### Missing implementation source

`app.assess()` returns `body_recovery_complete`, `missing_function_body`, and per-tool
`diagnostics` as JSON-compatible data while keeping `app.schema` inspectable. The
body-recovery fields do not imply general conversion readiness. `.project()`, `.to_cli()`,
`.to_api()`, `.to_mcp()`, and `.write()` raise `intpot.MissingFunctionBodyError` by default.
Explicit `allow_scaffold=True` emits labeled `NotImplementedError` implementations and
does not override callback/dependency guards. Low-level generators retain legacy scaffold
behavior; live `App` behavior is unchanged.

`ToolSchema.support_definitions` (and mutable `ToolInfo.support_definitions`) carries ordered recovered source definitions; it is separate from `source_imports`.

## Missing body bindings (v0.11)

Public conversion now raises `intpot.MissingBindingError` before output writes when a
retained implementation refers to globals absent from the generated target module.
`app.assess()` and conditional `intpot inspect --json` assessment include per-target
`missing_binding` diagnostics with `tool`, `target`, and sorted `names`. Existing
`body_recovery_complete` and `missing_function_body` fields retain their meaning:
recovering a body does not mean its dependencies are available.

Analysis reuses Python scope-aware binding analysis against statically rendered target
implementations, accounting for locals, nested scopes, comprehensions, retained imports,
builtins and generated self-recursion bindings. It renders but does not execute generated
code. Binding availability assumes a normally file-loaded Python module, including
loader-provided `__file__`, `__cached__`, and other standard module globals. Their values
belong to the generated file; this does not preserve the original path, resources, or
package environment. Custom `exec` namespaces must provide their own module globals.
Targets blocked by existing rendering guards report `reference_analysis_unavailable`
in assessment instead of implying a successful binding check. Inspection still imports
trusted source code and is not a sandbox.

This first slice checks retained body bindings, not complete annotations/defaults,
import availability, conditional binding initialization, runtime state, validation parity,
or arbitrary Python equivalence. Recovery of the bounded subset is described below. Callback and
FastAPI dependency refusal remain authoritative; `allow_scaffold=True` / `--allow-scaffold`
does not bypass missing-binding refusal. Live `App` serving/ejection and direct low-level
generator compatibility are unchanged. See `examples/missing_binding.py` for an original
helper-based implementation with a dynamically initialized dependency that returns 21 and is explicitly refused.

## Definition-evaluation binding diagnostics

**Availability:** included in Intpot v0.11.1 and later.

Run `uv run --all-extras --with httpx python examples/definition_bindings.py` from a source checkout for a working original HTTP API whose MCP export reports the eager missing `Model` annotation and whose CLI export reports the v0.12.0 postponed-annotation diagnostic described below. Both refuse before output, even with scaffold opt-in. The consumer check requires `httpx`.

Public converter assessment also reports `missing_definition_binding` when generated
function decorators, defaults, or non-postponed annotation expressions refer to an absent
or later module binding. Diagnostics retain `tool`, `target`, sorted `names`, and an
actionable message; provide the required import/definition before the affected function,
or adapt the source to the supported subset. Checks include generated wrappers and the
ordered support functions owned by each tool, without executing generated code.

Projection, conversion, and writes raise `MissingBindingError` for these diagnostics,
including `--dry-run` and `--allow-scaffold`; mixed-directory conversion writes nothing.
Inspection remains available, and body-recovery fields still describe bodies only.

This is a bounded ordered binding check, not full annotation/default readiness. Later
framework resolution, called initializer behavior, arbitrary conditional initialization,
import availability, and Python equivalence are not certified. Lambda bodies and generator
bodies are deferred; comprehension locals are not module dependencies. Live `App` and direct
low-level generators are unchanged.



## MCP-source numeric validation (v0.17.0+)

`examples/inventory_reservation.py` is an MCP inventory reservation service with
bounded quantities and packs, defaults, a helper's stock-limit error and optional
receipts. Run `uv run --all-extras --with httpx python examples/mcp_application_conformance.py`
to compare its native MCP client with generated CLI and HTTP consumers. Required
quantity becomes a positional CLI argument; the HTTP adapter uses its projected route
and JSON request body. Valid calls write receipts; rejected inputs and stock-limit
failures do not. No mutable stock state or transaction semantics are claimed.

Ordinary primitive int/float inclusive finite Field/Annotated constraints retain the
existing minimum/maximum fields. Supported defaults embedded inside Annotated Field
metadata remain defaults, not required inputs. Constrained or validated None defaults
are explicitly refused. Numeric defaults are checked even without bounds: unsupported
strings, booleans, nonintegral integer defaults and nonfinite numbers refuse conversion
rather than changing omitted-input behavior. Additional numeric validators, exclusive/multiple-of/
strict constraints, unsupported defaults and factories are not silently discarded:
`unsupported_mcp_numeric_range` remains inspectable, assessment reports that code, and
`intpot.UnsupportedMCPNumericRangeError` refuses generation before writes, even with
scaffold permission. This is not general Pydantic, context, dependency, structured-model
or arbitrary MCP behavior conversion. Inputs are a documented shared numeric domain;
coercion, responses and errors remain framework-native.

## API-source numeric validation (v0.17.0+)

The storage-cost service in `examples/storage_quote.py` is a second application-led
conformance case, with an HTTP API as its source. Run
`uv run --all-extras --with httpx python examples/api_application_conformance.py`.
It compares original HTTP, generated CLI and native MCP results, omitted defaults,
rejected/missing inputs, a helper's capacity error and receipts written only on success.

Ordinary primitive `int`/`float` FastAPI parameters retain finite inclusive `ge`/`le`
bounds in the existing `minimum`/`maximum` schema fields. Default-style and Annotated
Query/Body/Header/Path metadata use normalized FastAPI fields; ordinary required
parameters and supported defaults retain their existing interface placement.
Generated CLI/MCP adapters enforce their native bounds before the business body.

Exclusive bounds, multiple-of/strict/custom numeric validation, unknown validation
metadata and unsupported constrained defaults are not silently stripped. Inspection
retains `unsupported_api_numeric_range`; assessment reports that code per target, and
`intpot.UnsupportedAPINumericRangeError` refuses projection/generation before writing,
even with scaffold permission. Existing dependency/callback refusal precedence remains.
The marker is preserved through immutable schemas, adapters, hashes and detached JSON;
false is omitted. This is a bounded numeric contract, not general Pydantic model or
validator conversion. String constraints and arbitrary annotation metadata are not
certified; input coercion and error/response formats remain target-native.

## Bounded numeric-range conversion (v0.17.0+)

**Availability:** requires Intpot v0.17.0 or later.

A Typer CLI can declare inclusive numeric bounds with `typer.Option(min=..., max=...)`
or `typer.Argument(min=..., max=...)`. The bounded conversion slice preserves ordinary
integer/floating types and finite inclusive bounds, including one-sided ranges, through
the canonical parameter schema and generated CLI, HTTP API and MCP interfaces. Generated
targets enforce their native validation before calling the retained business body.

Parameters append optional `minimum` and `maximum` bounds and an
`unsupported_numeric_range` marker. Absent bounds/false markers are omitted from JSON.
`unsupported_cli_numeric_range` assessment diagnostics explain refusals;
`intpot.UnsupportedCLINumericRangeError` preserves the Python exception boundary.

Clamping, exclusive endpoints, unsupported range shapes and non-native or out-of-range
defaults remain explicitly refused;
scaffold permission must not bypass that refusal. Custom callbacks remain unsupported.
This CLI-source capture is complemented by the separately documented API-source
inclusive-bound slice; general MCP/Pydantic constraint or arbitrary metadata recovery
is not certified. Native input coercion and transport/error
formats remain framework-specific. The conformance example compares a finite shared input
domain rather than claiming arbitrary Python equivalence.

Run `uv run --all-extras --with httpx python examples/application_conformance.py`.
It loads the real `examples/batch_quote.py` CLI, executes the source and generated CLI,
HTTP and MCP consumers, compares business totals and omitted defaults, checks rejected
inputs and business errors, and verifies receipts are written only after successful
validation. Public same-source conversion remains refused; the generated CLI check
uses the existing low-level schema renderer. The source now uses plain terminal numeric
`typer.echo(total)`: the CLI-to-MCP conversion evaluates that expression once and
returns text matching the MCP `str` output schema. Plain numeric/text/None terminal echoes
are covered; API scalar result types are unchanged. This is not general terminal capture:
output options, binary streams, arbitrary explicit returns and all echo/control-flow
forms are not certified. The MCP client still validates results against the output schema.
This is executable application evidence, not a generated-text snapshot.

### Silent CLI commands (v0.17.0+)

CLI-to-MCP conversion also maps normal completion without a returned value, bare
`return`, and literal `return None` to empty text, consistent with its declared
`str` output schema. Nested helper/function/class return values are unchanged.
Effects execute once and errors still propagate; client result validation stays on.
Existing CLI-to-HTTP response shapes are unchanged. This does not certify arbitrary
explicit return values, interactive commands, or general terminal capture.

The [Cruft project-creation case study](https://github.com/tugrulguner/intpot/blob/main/examples/external-applications/cruft.md)
compares an unchanged application's selected noninteractive `create` workflow through
native CLI, real HTTP and stdio MCP. Generated project and tracking-file bytes,
existing-destination refusal and explicit overwrite are checked. Full-application
conversion, arbitrary templates/hooks and public filesystem safety are not claimed.


## Exact body-reference locations (v0.16.0)

**Availability:** requires v0.16.0 or newer; included in the published release.
v0.15.0 does not include
`references[*].reference_locations`, `source_digest` or `support_source_digests`.

Each binding reference adds `reference_locations`: a source-ordered list of original
identifier ranges, or `null` when exact attribution is unavailable. Each range has
`path`, `line`, `column`, `end_line` and `end_column`. Lines and Unicode character
columns are 1-based; the end position is exclusive. These are identifier occurrences,
not whole-definition bounds, runtime traces or proof that a branch executes.

The first slice maps only body-global name loads in a plain function body. Definition
headers, defaults, decorators, string/forward annotations, generated wrappers, nested
scopes (including comprehensions and lambdas), global/nonlocal rebinding and unmatched
transforms remain unavailable. Local variable annotations are not treated as executed
body loads. At most 64 occurrences per name are reported; exceeding that bound declines
the owner's occurrence mapping rather than returning a misleading partial list.

Inspected `ToolInfo`/immutable `ToolSchema` add optional `source_digest` and
`support_source_digests`. They contain lowercase SHA-256 fingerprints of decoded source
text encoded as UTF-8, captured from the same code-verified source used for definition
provenance. Helper mappings are detached/sorted immutable tuples in the canonical schema
and objects in JSON. Absent digest metadata is omitted from tool JSON.

Assessment rereads the owning file without executing it, requires the captured fingerprint
and definition bounds to match, and compares the complete retained body with both the
original body and an emitted suffix after generator argument guards. Docstrings are
excluded from that comparison. Missing, changed or unmatched source yields `null`.
Existing cached definition locations and dependency chains are unchanged. Schema-provided
metadata remains caller-owned, not authenticated provenance; an application path alone
never establishes an occurrence location.

Python `assess()` and CLI `inspect --json` carry the same ranges. No recovery or conversion
policy is broadened, no generated code is executed for assessment, and existing exception,
scaffold and before-write refusal behavior remains intact. Run the real-source example:
`uv run --all-extras --with httpx python examples/reference_locations.py`.

## Bounded binding chains (v0.15.0)

**Availability:** requires v0.15.0 or newer. v0.14.0 does not include
`references[*].dependency_chain`.

For `missing_binding`, `missing_definition_binding` and `missing_annotation_binding`,
each reference adds `dependency_chain`: one shortest list of emitted Python definition
names from the target's public wrapper to that reference's owning definition. The
missing binding remains `reference.name`, separate from the list. For example,
`["calc", "_calc_impl", "scale", "leaf"]` ends at the helper using the missing name.
Equal-length paths use lexically sorted edges, and cycles are visited once.

This is a static binding-reference explanation, not an execution trace, call graph,
proof of reachability, or evaluation-order guarantee. Edges use the existing scope-aware
body-global analysis and only that tool's emitted implementation, wrapper and retained
helpers. Local/parameter shadowing does not create a global helper edge. Global
rebinding or an unanalyzable owner makes its path unavailable; an unconnected helper
keeps `dependency_chain: null`. Attribute calls, dynamic dispatch, imports and arbitrary
alias/type/default evaluation are not resolved into additional edges.

Existing codes, missing names, suggestions, source-definition locations and ordering
remain intact. Generated wrapper origins remain unavailable. Paths add no recovery
capability, change no conversion policy and do not bypass before-write refusal or
scaffold restrictions. Python `assess()` and CLI `inspect --json` expose the same paths;
source-code output and string-returning conversion APIs are unchanged.

Run `uv run --all-extras --with httpx python examples/binding_chains.py` from the
source checkout. It executes an original helper-backed HTTP API and its generated CLI,
uses an explicitly caller-authored incomplete schema for the transitive missing-name
fixture, and separately checks real source-loading CLI/Python parity and refusal before
writes. Source inspection does not gain unresolved-helper recovery from that fixture.

## Bounded definition provenance (v0.14.0)

**Availability:** available in published v0.14.0 and newer. v0.13.0 does not include captured definition
coordinates.

Inspected `ToolInfo` and immutable `ToolSchema` carry optional `source_location`
and `support_source_locations`. JSON locations have `path`, `line`, and `end_line`:
an absolute owning-file path and inclusive, 1-based definition bounds. The first
line is the `def`/`async def`, not its decorators. Helper locations are keyed by
recovered helper name. Schema adapters and projections preserve these snapshots.

Capture reads and compiles the owning file without executing it, then requires a
matching existing function code object. Where existing inspector recovery unwraps
a callable, provenance describes the recovered original, not wrapper execution.
Dynamic functions, closures and otherwise unverifiable callables have no captured
location. Missing, unreadable or
changed function bodies also yield no location. This is bounded code/definition
provenance at inspection time, not proof that annotations/default values or the
whole application are unchanged. Manually supplied schema metadata is caller-owned.

A diagnostic's top-level `source_location` identifies the affected tool definition,
including callback/dependency refusals; it does not locate the callback, dependency,
or exact missing-name occurrence. When provenance is available, binding references
also carry the originating implementation/helper definition location. Synthetic
public wrappers have `source_location: null`. Without provenance, reference shapes
remain compatible and top-level locations stay `null`. Cached schemas retain their
inspection snapshot; they do not continuously track filesystem edits.

Conversion policy, code-string return types, exception precedence and refusal
before writes are unchanged. Inspection still imports trusted source code and is
not a sandbox. Run `uv run --all-extras --with httpx python examples/source_provenance.py`
for source behavior, helper coordinates, Python/CLI report parity and refusal checks.

## Actionable binding context (v0.13.0)

Requires v0.13.0 or newer. v0.12.0 does not include these additional fields. The three missing-binding
diagnostic codes expose `references`
(each missing `name` and its `generated_definition`), `suggested_action`, and
`source_location`. Generated names identify owned helpers, wrappers and implementations;
they are not source locations. Published v0.13.0 uses `None`/JSON `null`; v0.14.0
adds bounded definition provenance, available in the published package. Never
infer original coordinates from `source_path`. Existing codes, tool/target/names/message fields and refusal exceptions
stay unchanged. Suggestions distinguish eager before-definition ordering from body and
postponed-annotation availability before use. Inspection remains available; scaffold
permission does not bypass refusal. Run `examples/diagnostic_context.py` from source.

## String/postponed annotation bindings (v0.12.0)

**Availability:** requires v0.12.0 or newer. Older versions, including v0.11.1, do not
include `missing_annotation_binding`.

Public assessment reports `missing_annotation_binding` for missing global roots in parsed
string annotations and annotations postponed by an emitted future import. It checks the
actual generated implementations, wrappers and owned support functions against bindings
in the completed emitted module, not just those preceding a function. Names are sorted
and deduplicated per tool/target. Annotation-only declarations do not create bindings.
Projection and writes refuse before output, including dry-run and scaffold opt-in;
inspection and body-recovery fields remain unchanged.

Type-position strings are parsed inside nested quotes, unions and recognized builtin/typing
generics. Unknown/custom subscriptions and assignment aliases keep strings as values;
their type-argument semantics are not certified. Imported
`typing`/`typing_extensions` aliases for `Literal` and `Annotated` preserve value strings:
`Literal["red"]` and `Annotated[int, "label"]` do not invent type dependencies. Strings in
call arguments are values, not recursively parsed types. Analysis never evaluates the
annotation expression; source detection still imports trusted user code and is not a sandbox.

This is name availability, not type resolution, alias-value validation or class recovery.
Late framework registration/resolution, imported attributes, dynamic aliases, malformed or
excessively nested annotation syntax and arbitrary expression behavior remain uncertified.
An empty diagnostic list is not a guarantee that `get_type_hints()` or a framework succeeds.

## Bounded helper recovery (v0.11)

Converters recover required undecorated functions and immutable literal constants from
an inspected callable's owning module, including transitive helpers, ordinary imports,
and recursive helper calls. Ordered `support_definitions` is separate from
`source_imports`, immutable in `ToolSchema`, and detached in `ToolInfo` compatibility views.
Generated output remains ordinary framework Python with no intpot runtime bridge.

Recovery reads the actual callable's globals and source file, verifies helper code and
literal defaults against the live function, and rejects ambiguous or rebound bindings.
It does not copy unrelated startup statements or app registration. Mutable globals,
closures, decorated helpers, classes, dynamic defaults/global lookup, and helpers that
write global/nonlocal state remain outside the supported subset. Unsupported dependencies
still diagnose/refuse before writes; explicit scaffold permission does not bypass them.
Conflicting support bindings and collisions with generated public names are refused.
This is bounded source recovery, not purity analysis or arbitrary Python equivalence.
Live `App` serving/ejection is unchanged; recovery currently applies to existing framework
applications inspected by the CLI, API, and MCP inspectors.

Run `uv run python examples/helper_recovery.py` to exercise the helper chain returning 21
through generated CLI, HTTP API, and MCP consumers. `examples/missing_binding.py` retains
a refusal control using a dynamically initialized module value rather than a recoverable
literal. These capabilities are included in v0.11.0; the documented unsupported cases remain explicit.

## Callback and dependency refusal diagnostics (v0.13.0)

Requires v0.13.0 or newer. `app.assess()` and `intpot inspect --json`
expose `unsupported_cli_parameter_callback` and `unsupported_fastapi_dependency`
diagnostics. Callback entries identify `tool`, `parameter`, and `target`; dependency
entries identify `tool`, `target`, normalized `dependencies`, and `route` context
(`path`, `operation_id`, `name`). Each refusal includes `source_location: null`,
`consequence`, `suggested_action`, and `reference_analysis: "skipped_due_to_refusal"`.
This status means target binding analysis was skipped, not that bindings are known good.
Consequences describe what would be lost without equivalent implementation; conversion
is refused. Scaffold permission cannot bypass these guards. FastAPI dependency
diagnostics apply only to API source schemas. See `examples/conversion_refusals.py`.
