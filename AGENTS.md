# AGENTS.md

Documentation changes must distinguish source-checkout capabilities from public
availability. Keep examples/index, README, roadmap, shipped skills, and canonical
website Markdown/MDX aligned; do not update generated website exports in a feature
worktree. For plain CLI `list[str]`, document required variadic minimum one and optional
repeatable lists only, preserve source omission normalization, and state unsupported
forms and before-write refusal precisely. `minimum_items` is CLI-explicit metadata only,
not inferred API/MCP array validation. Do not claim Docling conversion or PyPI availability
for unreleased source behavior.

Guidance for coding agents working **on intpot**. If you want intpot's skills for your
*own* project instead, run `intpot add skills`.

## What intpot is

Two halves that meet at one schema:

- **Runtime** — `@app.tool()` registers a function; `App.serve()` builds a live Typer /
  FastAPI / FastMCP instance, `App.eject()` returns standalone source.
- **Converter** — `intpot to cli|mcp|api` reads an existing Typer / FastMCP / FastAPI app
  and generates the equivalent in another framework.

Both compile an immutable `ApplicationSchema` (`src/intpot/core/models.py`) containing
`ToolSchema` and `ParameterSchema` records. Inspectors and registrations still create
mutable `ToolInfo` compatibility models at the edges; projection and generation consume
the canonical schema directly. When you add a capability, ask which side of that boundary
it belongs on.

```
   @app.tool()                    source .py file
        |                    DETECT -> INSPECT
        +-----> ApplicationSchema <----+
                     ToolSchema[]
              |                  |
     live framework          GENERATE
       instance            (Jinja template)
```

## Layout

| Path | What's there |
|------|--------------|
| `core/models.py` | Canonical `ApplicationSchema`/`ToolSchema`/`ParameterSchema` plus compatibility models |
| `core/detector.py` | Identifies the framework; **imports the source file to do it** |
| `core/inspectors/` | Framework → `ToolInfo` |
| `core/generators/` + `templates/*.j2` | `ApplicationSchema` (or legacy `ToolInfo`) → source code |
| `core/transforms.py` | Rewrites bodies and return types between frameworks |
| `runtime.py`, `runtime_builders.py` | The `App` class and live instance builders |
| `commands/` | One module per CLI command; `cli.py` wires them together |
| `templates/skills/` | Shipped to *users* by `intpot add skills` |

## Coding guidelines

Rules for changing intpot source — including the ones that each cost a real bug — and
the architectural contracts a change has to keep live in
[`src/intpot/AGENTS.md`](src/intpot/AGENTS.md). Agents read the nearest file in the
directory tree, so editing source picks them up automatically.

## Workflow

```bash
uv sync --all-extras     # never install globally; never use bare pip
make check               # ruff + pyright + pytest — must pass before a PR
```

Run Python through `.venv/bin/python` or `uv run`.

**Every user-facing change needs a changelog fragment.** Tracked work uses
`changelog.d/<issue-number>.<type>.md`. For a small direct change without an issue, run
`uv run towncrier create +.changed.md` and replace `changed` with `added`, `deprecated`,
`removed`, or `fixed` when appropriate. Numeric fragments refer to issues, never pull
requests. Write one sentence about what changed *for a user*, not what you did to the code.
CI rejects removed-only fragments and PR-number identifiers; a maintainer applies the
`skip-changelog` label for genuinely internal work. Never edit `CHANGELOG.md` by hand—it is
assembled at release time. See `changelog.d/README.md`.

**Never hand-edit the version**, and never bump it as part of a feature PR. It lives only
in `pyproject.toml`; `uv version 0.5.1` updates it and the lockfile together, and
`__version__` reads it back through `importlib.metadata`. Cutting a release is a
maintainer task — see `docs/releasing.md`.

**Do not commit** conflict copies (`file 2.py`), `.venv`, or your agent's own config
directory. Stage explicit paths rather than `git add -A`.

## Keeping the docs honest

Two doc surfaces rot, for different reasons, and both are read by agents rather than by
people who would notice:

| What | Read by | Update it when |
|------|---------|----------------|
| This file, and `docs/reviewing.md` | Anyone working **on** intpot | An internal contract changes: a field on `ToolInfo`/`ParameterInfo`, a base-class signature, a new inspector/generator/command, a new exception, a new Jinja filter, a return-type rule, a test convention |
| `src/intpot/templates/skills/*.md` | **Users'** agents, via `intpot add skills` | The public API changes: `@app.tool()`, `App.serve`, `App.eject`, `intpot.load`, any CLI command or flag — and update the README's CLI reference in the same PR |

The shipped skills went five months describing an API that no longer existed. Update
whichever surface applies in the same PR as the change, not afterwards.

**Verify each claim against the source, not against the previous wording.** Two rules in
this repo's review criteria survived a rewrite while being wrong, because they were edited
as prose: "the API return type is always `dict`" (false since #56) and "`discover_sources`
skips files silently" (false since #59). If a rule came from a real bug, name the bug —
that is what stops the next person deleting it as noise.

`tests/test_skills_content.py` and `tests/test_docs.py` catch the mechanical cases: a
shipped skill naming a field that no longer exists, a CLI flag missing from the README, a
path in this file that git doesn't know about. They can't catch a rule that is merely
wrong.

**Nothing vendor-specific is tracked in this repo.** There is no `.claude/`, `.cursor/`,
or `.windsurf/` directory here, and there was: the review criteria lived in Claude-only
skill files, where no other agent could read them and nobody noticed two of them going
wrong. Guidance goes in this file or `docs/reviewing.md`, both of which every tool and
every human reads. If your agent wants a shortcut wrapping them, keep it untracked.

(`intpot add skills` writing `.claude/skills/` into a *user's* project is the product, and
unrelated — it emits six formats and privileges none of them.)

**Informational policy propagation (unreleased):** `ApplicationSchema.callback_policy`
is an optional immutable application-level marker, omitted from JSON when absent.
Explicit `exclusive-informational` assessment/projection/build/write paths share
`core/informational_projection.py` qualification; source schemas remain unchanged.
Direct API/MCP generators requalify policy-bearing snapshots and dispatch conditional
rendering, clearing the marker only on their internal ordinary-renderer snapshot.
Legacy `to_tools()` lists cannot represent the policy and restore callback refusal.
Never silently discard it or let scaffold permission qualify a callback. The unreleased
CLI exposes `--callback-policy exclusive-informational` on `to api`, `to mcp` and
`inspect`; use canonical projection for conversion and policy-aware assessment without
mutating raw inspection metadata. Preserve batch-before-write and dry-run behavior.
Full Docling conversion remains unfinished.

**CLI string enums (unreleased):** `ParameterInfo`/`ParameterSchema.string_enum`
contains pure immutable `StringEnumSpec` metadata; `StringEnumDefault` is a symbolic
member default, never a live enum class/member. Keep hashes/adapters/runtime copies/
JSON/source defaults aligned; omit absent metadata. Data decoding must not import
modules. CLI inspection verifies loaded package exports and rejects unsupported
custom/local/non-string/alias/case-insensitive enums and unsupported collection shapes.
Optional repeatable `list[Enum]`/`Optional[list[Enum]]` options use `many=True`;
preserve None versus empty-list defaults, element identity, order and duplicates.
Required/positional/nested enum collections still refuse. Shared rendering
allocates collision-safe enum/typing imports and `parameter_type` annotations; actual native
clients must reject invalid values before effects. Preserve all callback guards and
source-package dependencies; Docling native baseline is not converted-consumer proof.

**Explicit tool selection (unreleased):** `IntpotApp.select(*tool_names)` creates an
independent immutable-schema wrapper, preserving source order,
source metadata and all selected-tool guards. Use exact canonical names; reject empty,
duplicate and unknown selections. CLI repeatable `--tool` uses the same selection path;
directory batches validate every source before writes. Before a full snapshot exists,
ordinary flat Typer apps can skip detailed extraction for unselected commands after
choosing the inspection path on the original app. Preserve group shape and context.
Never mutate the source framework
app, remove a selected tool's callback parameter, or interpret selection as permission
to bypass callback/dependency/body/binding refusal. Conditional absolute source imports
under module-level if/try require live binding identity against already-loaded module
exports; do not evaluate conditions, import candidates or enter function/class scopes.
Relative imports from an already-imported callable can become absolute only with valid
package context and the same loaded-export identity evidence. Regular-package file
loading preserves qualified package context and normal import caching; reject cached
modules from another source tree rather than replacing them. Restore loader-owned
import-path changes on errors too. Standalone files retain isolated loading without
adding their directory to sys.path. Root lifecycle equivalence is not certified.

**Converter missing-body assessment:** source schemas remain inspectable when function source cannot be recovered, but public conversion refuses those tools by default. `allow_scaffold=True` / `--allow-scaffold` emits a labeled `NotImplementedError`; never use successful dummy returns. Keep callback and dependency guards non-bypassable. Direct low-level generators remain backward compatible and do not guarantee converter assessment.

**Missing body bindings:** public converter assessment statically renders target implementations and reuses scope-aware global analysis to diagnose absent bindings. Keep `missing_binding` per-target and do not bypass refusal with scaffold permission. Body-recovery fields remain body-only. Ordered generated function decorator/default/eager-annotation loads use `core/definition_bindings.py` and per-target `missing_definition_binding` diagnostics, including support functions and public wrappers. Use `annotation_missing()` for per-target `missing_annotation_binding` on string/postponed annotation global roots against actual completed-module bindings, excluding annotation-only declarations. Parse type-position strings without evaluating them; preserve imported Literal/Annotated aliases and their value strings. `annotation_missing()` also recognizes nested type-position strings in imported standard `collections.abc.Callable` annotations (including aliases and qualified imports), alongside the existing typing forms; unknown subscriptions and Literal metadata remain value-safe and are not interpreted as types. Keep before-write refusal and scaffold non-bypassability. This does not certify type resolution, alias values, framework registration timing, initializer behavior, imports or runtime initialization. Direct generators and live App remain separate compatibility paths.

**MCP-source numeric validation (unreleased):** preserve ordinary finite inclusive primitive Field/Annotated bounds through minimum/maximum. Carry unsupported_mcp_numeric_range through records/hash/adapters/true-only JSON/runtime detachment, with source-specific UnsupportedMCPNumericRangeError and assessment/refusal before writes even with scaffolds. Inspect actual annotation validators as well as bounds; do not trust JSON schema alone or execute factories. Preserve optional dependency imports and existing guard precedence. Exercise inventory_reservation.py via mcp_application_conformance.py through original native MCP, generated CLI/HTTP, defaults, rejections, stock-limit error and receipts. No general Pydantic/context/model conversion promise.

**API-source numeric validation (unreleased):** reuse minimum/maximum for ordinary finite inclusive ge/le constraints on primitive int/float fields, inspecting normalized Query/Body/Header/Path metadata (including ordinary required Annotated declarations). Preserve `unsupported_api_numeric_range` through records, immutable equality/hash, adapters, detached runtime copies and true-only JSON. Refuse exclusive/multiple-of/strict/custom/unknown numeric validation and unsupported defaults with UnsupportedAPINumericRangeError before writes/scaffolds; retain dependency/callback precedence. Execute storage_quote.py via api_application_conformance.py: source HTTP, native generated CLI/MCP, defaults, validation, helper error and receipt side effects. No broad Pydantic/model/MCP-source constraint recovery claim.

**Application-led numeric ranges (unreleased):** preserve ordinary CLI integer/float inclusive finite bounds through `minimum`/`maximum` parameter fields, adapters, hashes, JSON and generation. `unsupported_numeric_range` marks clamp/exclusive/custom range semantics for explicit assessment and `UnsupportedCLINumericRangeError` before writes, even with scaffold permission. Reuse the canonical schema and native target validation, preserving existing callback/dependency precedence. Run `examples/application_conformance.py` through native clients: original CLI, low-level same-source CLI renderer, public CLI-to-API/MCP conversion; test valid totals/defaults, rejected bounds/types, business errors and receipt side effects. Public same-source conversion remains refused. Plain terminal CLI echoes targeting MCP evaluate once and return text matching the existing str output schema (None becomes empty text); reserve original parameter/body names for local builtins/value aliases and leave API scalar returns unchanged. No client validation bypass. General output options/binary streams/explicit-return/control-flow equivalence and reverse API/MCP constraint recovery are not certified.

**Exact body-reference locations (v0.16.0):** `core/reference_locations.py` maps only unchanged captured plain-body global loads to source ranges, using `source_digest`/`support_source_digests` from verified decoded source. Recheck digest and bounds; require whole retained-body equality to the original and emitted suffix. Decline nested/deferred scopes, transformed or stale source and over-budget ranges explicitly. Columns are 1-based Unicode characters, with exclusive end positions. Preserve definition-location snapshots, dependency chains, guards and policy; caller metadata is not authenticated.

**Bounded binding chains (v0.15.0):** `core/binding_chains.py` adds `references[*].dependency_chain` to missing body/definition/annotation binding diagnostics. Use only scoped global-body references among that tool's emitted wrapper, implementation and retained helpers; choose one shortest lexically deterministic path per owner and leave unreachable, rebound or unanalyzable owners unavailable. Paths are static binding dependencies, not runtime calls or execution traces. Preserve existing diagnostic fields, provenance, guards, code-string APIs and before-write/scaffold behavior. The transitive missing-helper example uses an explicit caller-authored schema, not expanded source recovery.

**Definition provenance (v0.14.0):** `core/provenance.py` captures owning-file definition bounds by matching existing callable code to compiled file source without executing it. `ToolInfo`/`ToolSchema` carry `source_location` and `support_source_locations` through adapters, projections and JSON. Top-level diagnostic locations describe tool definitions; generated references may identify implementation/helper origins, while synthetic wrappers remain unavailable. Never infer coordinates from application source_path or generated AST positions. These are inspection snapshots and caller-supplied schema metadata is not authenticated evidence. Keep conversion/refusal behavior unchanged.

**Bounded helper recovery:** inspector callable globals/file/code establish provenance, not application source_path. Carry ordered `support_definitions` separately through ToolInfo/ToolSchema adapters and JSON; reserve and validate support bindings at generation. Do not copy module startup, dynamic state, closures, decorated helpers, or arbitrary classes. Keep the unsupported dynamic-value refusal example alongside the successful runnable helper example.

**v0.13.0 refusal assessment:** `unsupported_cli_parameter_callback` is per source parameter and target; `unsupported_fastapi_dependency` is only for `SourceType.API` and includes route context. Both refuse before writes even with scaffold permission. Their `reference_analysis="skipped_due_to_refusal"` field is per refusal diagnostic: do not imply binding analysis ran for blocked targets. Consequences say behavior would be lost without equivalent implementation; conversion is refused. Keep README and shipped CLI/Python skills explicit that these diagnostics require v0.13.0 or newer.
