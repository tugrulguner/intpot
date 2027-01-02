# intpot CLI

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


**Regular-package file loading (v0.17.0+):** `intpot to api|mcp path/to/pkg/cli.py`
keeps qualified import context for regular packages with `__init__.py`. Initializers
execute normally; matching cached modules are reused rather than re-executed. Cached
module origins or package search paths from another source tree refuse rather than
being replaced. Use a fresh process after edits or when changing trees. Loader-owned
import-path changes are removed afterward; standalone source files still do not gain
an implicit sibling-import directory. Namespace-only packages and root CLI lifecycle
translation are not promised. Use `--tool NAME` for an explicitly selected workflow.

**intpot** does two things: it lets you define tools once and serve them as a Typer CLI,
FastAPI app, or FastMCP server, and it converts existing apps between those three
frameworks.

## When to Use

- The user wants one set of functions available as a CLI, an HTTP API, **and** an MCP
  server without maintaining three codebases — use `intpot.App`
- The user has an existing Typer / FastMCP / FastAPI app and wants it in another
  framework — use `intpot to ...`
- The user wants to see what intpot extracts from a file before converting — use
  `intpot inspect`
- The user wants a new project skeleton — use `intpot init`

Scaffold commands require a project name followed by `--type`:

```bash
intpot init my-project --type cli
intpot init my-project --type mcp
intpot init my-project --type api
```

## Write once, serve everywhere

Define tools with `@app.tool()` in a plain Python file:

```python
from intpot import App

app = App("my-app")

@app.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

Serve the same file in any mode:

```bash
intpot serve app.py --cli          # Typer CLI
intpot serve app.py --api          # FastAPI on 127.0.0.1:8000
intpot serve app.py --mcp          # FastMCP server
```

In `--cli` mode, arguments after the flags go to the app:

```bash
$ intpot serve app.py --cli add 2 3
5
```

Use `--` when the app defines a flag intpot also defines (`--host`, `--port`):

```bash
intpot serve app.py --cli -- mytool --port 5
```

Export the same app as standalone framework code, with no intpot dependency:

```bash
intpot eject app.py --to api       # or cli, mcp
intpot eject app.py --to cli --output cli_app.py
```

## Convert an existing app

```bash
intpot to cli server.py            # MCP or API source -> Typer CLI
intpot to mcp app.py               # CLI or API source -> FastMCP server
intpot to api app.py               # CLI or MCP source -> FastAPI app

intpot to cli server.py --output cli_app.py
intpot to cli ./myproject/         # every app in a directory
intpot to cli server.py --dry-run  # print output; do not write generated files
intpot to mcp app.py --verbose     # detection details on stderr
```

## Inspect without generating

```bash
intpot inspect server.py           # table of extracted tools
intpot inspect server.py --json    # canonical tool schema as JSON
```

Prefer `--json` when you need to reason about the result programmatically.

## Options

| Option | Applies to | Description |
|--------|-----------|-------------|
| `--output`, `-o` | `to *`, `eject` | Output path (prints to stdout if omitted) |
| `--dry-run` | `to *` | Preview generated code without writing files |
| `--tool NAME` | `to *` | Select exact canonical tool names; repeatable. Ordinary flat Typer apps can skip inspection of unselected parameters; selected guards still apply (v0.17.0+) |
| `--callback-policy exclusive-informational` | `to api`, `to mcp`, `inspect` | Explicitly qualify exclusive informational CLI callbacks; ordinary calls remain typed and unqualified callbacks still refuse (v0.17.0+) |
| `--capture-stdout text` or `--capture-stdout binary` | `to api`, `to mcp` | Unreleased. Return all printed text or Base64 from one trusted CLI file and exactly one `--tool`. Do not combine with source bindings, helper recovery or callback policy. |
| `--source-binding NAME` | `to api`, `to mcp` | Unreleased. Repeat for missing globals in one trusted CLI package file with one `--tool`. Imports run package code; keep it installed. |
| `--recover-helpers` | `to api`, `to mcp` | Unreleased. Import verified helpers (including checked literal and local string-enum defaults), live string-enum parameter types, registered `logging.getLogger(__name__)` loggers, verified registry key lists and direct Rich `Console(stderr=True)` instances used only for `.print(...)` from the same command module. Does not enable callbacks. |
| `--allow-scaffold` | `to *` | Opt in to `NotImplementedError` stubs when source recovery fails |
| `--verbose`, `-v` | `to *`, `inspect` | Show detection details on stderr |
| `--json` | `inspect` | Emit JSON instead of a table |
| `--host` / `--port` | `serve --api` | Defaults `127.0.0.1` / `8000` |
| `--version`, `-V` | top level | Print the installed version |

## Things to know

- **Binary stdout (unreleased):** For trusted forwarded CLI commands such as
  pdfly `cat`, pass `--tool cat --capture-stdout binary` to return Base64 in HTTP
  `result` and MCP text (1 MiB before encoding). Never write raw PDF bytes to a
  stdio MCP connection. Use `--capture-stdout text` only for text helpers.

- **Detection imports the source file.** `intpot to ...` and `intpot inspect` execute the
  module to find the app instance, so arbitrary module-level code still runs. `--dry-run`
  only prevents generated output files from being written; it is not a sandbox. Only
  convert source code you trust.
- **`serve --api` binds `127.0.0.1`.** Pass `--host 0.0.0.0` to expose it on the network.
  Code from `eject --to api` and `init --type api` binds loopback too; change the `host=`
  argument in the generated file to opt in.
- **`serve --api` reads arguments from a JSON body**, not the query string — the same
  shape `eject --to api` generates.
- **Converted code carries the original body over** where the frameworks agree, and
  rewrites it where they don't. A tool whose body can't be recovered gets a
  refusal by default; `--allow-scaffold` opts into a labeled failing implementation.

## Verify generated code

Successful generation does not prove that the generated program works. After every
conversion or eject:

1. **Compile** it with `python -m py_compile generated.py`.
2. **Import** the generated module in the environment where it will run.
3. **Invoke** real behavior: run a generated CLI command, issue a request with FastAPI's
   `TestClient`, or call a generated MCP tool. Checking text or `--help` alone is not a
   behavioral test.

Current unsupported or lossy cases include nested Typer sub-apps, repeatable CLI options
outside the bounded optional string-enum list and plain `list[str]` subsets described above,
some FastAPI `Annotated[..., Body(...)]` parameters, factory-created apps, and routes with
multiple HTTP methods. FastAPI `Depends()`, `Security()`, nested, and route/router/app-level
dependencies remain visible to `intpot inspect`, but API-to-CLI/MCP conversion refuses
them instead of emitting broken code; full mapping remains tracked in issue #20. A missing
recoverable body makes conversion refuse before output writes. `--allow-scaffold`
explicitly requests labeled `NotImplementedError` implementations, not working programs.
`inspect --json` adds an `assessment` with per-tool body-recovery diagnostics when missing.
This is not general fidelity assessment and never bypasses callback/dependency guards.

**Plain string-list conversion (v0.17.0+):** required variadic
`list[str]` arguments need at least one value; optional repeatable `list[str]` options
retain input order and duplicates, and normalize omission using the installed source
Typer behavior (`None` on modern releases, `[]` on the legacy floor). `minimum_items`
is optional metadata on `ParameterInfo`/`ParameterSchema`, limited to `None` or `1`,
omitted from JSON when absent, and used only for explicitly required CLI variadics—not
inferred for API/MCP required arrays.
Outer `Optional[list[str]]` repeatable options are supported.

**Scalar path checks (unreleased):** Ordinary CLI-to-HTTP and CLI-to-MCP
conversion checks Typer `Path` and `Path | None` arguments and options with
`exists=True` on each request. `file_okay`, `dir_okay`, `readable`, `writable`
and `resolve_path` follow the source declaration. Missing or disallowed paths
produce HTTP 422 or an MCP tool error before the command runs. Use trusted
server-local paths only. This is not authorization or an upload mechanism. The
checks exclude lists, dash-enabled paths and custom parsers. For checked paths,
omit `path_type` or use `path_type=Path`; other overrides stop conversion before writing.

Intpot v0.18.0 supports required positional `list[Path]` and
`list[Annotated[Path, typer.Argument(...)]]` use nonempty arrays of trusted
server-local path strings. Order and duplicates are preserved. No uploads or
filesystem validation. Optional path lists, path options with multiple values
and custom parsers are unsupported.

Intpot v0.18.0 supports `list[str] | None = typer.Argument(None)` as an optional
positional string list with no minimum. Omission follows native Typer behavior.
Other positional list defaults, nested collections, nullable elements, and
context/environment/prompt/parser/factory-dependent forms refuse before writes.
Required repeatable options also refuse before writes. Do not assert general
collection support or a validation marker/error field.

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
external services; verify those explicitly rather than assuming generated code is
standalone.

## Installation

```bash
pip install intpot            # core: init, inspect, add skills, Typer CLI output
pip install intpot[mcp]       # + FastMCP support
pip install intpot[api]       # + FastAPI support
pip install intpot[all]       # everything
```

Install `[mcp]` or `[api]` when intpot must inspect or load a source using that framework,
or when you serve, import, or invoke that target. Emitting source text alone does not
require the target extra, but verifying or running the emitted program does.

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
