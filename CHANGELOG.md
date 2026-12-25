# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Unreleased changes live as fragment files in [`changelog.d/`](changelog.d/) until a
release assembles them here — run `make changelog-draft` to preview them.

<!-- towncrier release notes start -->

## [0.18.0] - 2026-12-25

### Added

- Added a runnable example that signs PDFs with disposable test certificates and compares pdfly signature verification across the native CLI, generated HTTP and stdio MCP interfaces.
- Convert optional Typer positional string lists declared as `list[str] | None = typer.Argument(None)` to HTTP and MCP, preserving omission, order and duplicates. The pdfly `cat` example demonstrates explicit file output.
- Convert required variadic Typer path arguments to nonempty arrays for HTTP and MCP. Handlers receive server-local `Path` objects in input order, including repeated paths.
- Opt into per-request text capture with `app.capture_stdout()` for CLI commands that forward scalar arguments to a single installed module helper. Generated HTTP and MCP servers return the printed text without redirecting the server's stdout.
- Selected CLI commands can explicitly import missing globals from their original package and combine informational flags with file exports through HTTP and MCP.
- Support ordinary importable `Enum` classes with distinct string values as scalar Typer choices, preserving member identity and defaults across generated CLI, HTTP and MCP interfaces.
- The Docling example now checks multi-file and directory exports, filename collisions and missing inputs against native behavior through HTTP and MCP.
- The Docling example now compares Markdown and CSV exports across CLI, HTTP and MCP, including files retained after a document fails to convert.
- The opt-in `exclusive-informational` callback policy now accepts plain synchronous helper functions defined directly inside the active branch. Default callback refusal is unchanged.

### Fixed

- Source discovery now accepts Python files with a UTF-8 BOM or a declared source encoding. ([#274](https://github.com/tugrulguner/intpot/issues/274))
- FastAPI inspection now discovers endpoints and dependencies in included routers when FastAPI defers route resolution.
- Generated HTTP and MCP handlers now report failures for nonzero positional and keyword `typer.Exit` codes computed by CLI commands instead of returning an empty success.
- Live Typer commands now preserve argument and option validation, callbacks and aliases without declaring annotated parameters twice.
- Preserve scalar Typer `pathlib.Path` inputs and string path defaults in generated HTTP and MCP handlers instead of passing strings to filesystem methods. This does not replicate CLI filesystem validation.
- The MCP and development extras now require patched docutils and filelock versions respectively, and the website uses patched selector and version-parsing dependencies.


## [0.17.0] - 2026-11-28

### Added

- Convert ordinary bounded numeric CLI options and arguments with their types and inclusive validation preserved, backed by an executable order-quote conformance example; unsupported range semantics remain refused.
- Convert qualified eager informational CLI callbacks to HTTP and MCP with the explicit exclusive-informational policy across Python and CLI workflows, preserving ordinary input validation and refusal of unsupported callbacks.
- Preserve optional repeatable CLI string-enum options as typed HTTP/MCP arrays, retaining native defaults, element identity, order and duplicates while refusing unsupported collection shapes.
- Preserve ordinary importable scalar CLI string-enum choices and defaults in generated interfaces, with native validation and a reproducible Docling baseline documenting remaining conversion barriers.
- Preserve ordinary inclusive numeric validation when converting MCP tools to CLI and HTTP, with a runnable inventory-reservation conformance example and explicit refusal of unsupported numeric validation.
- Preserve ordinary inclusive numeric validation when converting typed FastAPI parameters to CLI and MCP, with a runnable storage-cost conformance example and explicit refusal of unsupported numeric validation.
- Select explicitly named tools for conversion with IntpotApp.select() or repeatable --tool flags, retaining selected-tool guards and verified conditional imports so independent commands can be converted without rewriting the source application.

### Changed

- Add runnable enum-export, selected-tool, informational conversion, and project-bootstrap examples, index capability coverage, and synchronize guides, release availability, and shipped skills.
- Add six standalone CLI, HTTP and MCP application conversions, a runnable MCP stdio client, and copy-paste usage instructions; refresh the demo to regenerate and exercise the examples.

### Fixed

- Convert selected commands from ordinary flat Typer apps without inspecting unsupported sibling parameters, and preserve required MCP inputs declared after optional ones.
- Load regular-package source files in their qualified package context so CLI conversions preserve relative imports without duplicate module execution.
- Preserve ordinary CLI string-list arguments and optional repeatable options in generated interfaces, retaining native omission, order, duplicates, and required-argument cardinality with validation before command effects.
- Preserve plain terminal CLI echo text through generated MCP tools so numeric results satisfy their declared output schema without disabling client validation.
- Preserve successful silent CLI commands as valid empty-text MCP results without changing their file effects or disabling client validation. Retain the empty-text fallback when a suppressed context-manager exit exception interrupts a return and execution completes normally.
- Prevent native Typer tree construction from evaluating unsupported parameter-callback annotation providers during inspection and conversion, including whole Annotated type aliases, argument callbacks and overridden command signatures.
- Recognize framework applications constructed inside module-level conditional and try blocks, including optional-CLI applications, without treating function or class bodies as module startup.
- Recover verified relative imports from normally imported package applications so generated modules can run outside the original package context.
- Restore inspection and conversion of Typer 0.29 applications without dropping typed parameters or bypassing callback refusal.
- Run website checks and deployment with version-matched preinstalled Playwright browsers instead of fetching Ubuntu system packages on every run.

### Security

- Update the repository lockfiles to patched versions of dnspython, joserfc, OpenTelemetry API, and Astro. Existing consumer lockfiles need their own updates; Intpot's declared Python dependency minimums are unchanged.


## [0.16.0] - 2026-10-29

### Added

- Missing-body-binding references can identify exact original identifier ranges when captured source fingerprints and retained bodies still match, while uncertain ranges remain unavailable and conversion refusals stay unchanged.


## [0.15.0] - 2026-10-28

### Added

- Missing-binding diagnostic references include deterministic bounded dependency chains through emitted owned definitions, with unavailable paths kept explicit and conversion/refusal behavior unchanged.

  The release interval also updates the development lock to Authlib 1.9.1 and dnspython 2.9.0 for security fixes. These lock-only changes do not raise declared dependency minimums or automatically upgrade existing consumer locks.


## [0.14.0] - 2026-10-27

### Added

- Conversion diagnostics retain bounded verified tool/helper definition locations through schema adapters and JSON, while keeping unavailable and synthetic origins explicit and preserving refusal before writes.


## [0.13.0] - 2026-10-26

### Added

- Conversion assessments now explain callback and FastAPI dependency refusals per affected target, including skipped binding analysis and route context.
- Missing-binding assessments include generated-definition references, named corrective suggestions, and an explicit unavailable original-source location without changing refusal-before-write behavior.

### Changed

- The README and website illustrate target-specific conversion checks and refusal before writes with a supplementary diagram; the existing overview retains its artwork with the canonical schema label corrected.

### Fixed

- Converter assessment now detects missing forward-reference types nested in standard `collections.abc.Callable` annotations, including directly imported, aliased, and module-qualified forms.
- The README places its conversion-assessment diagram beside the existing-app conversion workflow and groups binding/recovery diagnostics under conversion guarantees, before architecture, community and roadmap sections.


## [0.12.0] - 2026-10-22

### Fixed

- Public conversion now reports missing global names in generated string/postponed annotations and refuses before writes, without evaluating annotations or bypassing the check through scaffold permission.
- Repository lockfiles include patched MCP SDK, Vite, PostCSS selector parser and development virtualenv dependencies; public dependency minimums are unchanged, so existing consumer environments must update their own resolved dependencies.


## [0.11.1] - 2026-10-21

### Changed

- Installed wheel and sdist packages are now checked in CI and before release for working CLI commands, shipped skills, and generated CLI, API, and MCP consumers.

### Fixed

- Add accessible social links and a product-specific feedback route to the Intpot website.
- Conversion now refuses missing or late bindings in generated function decorators, defaults and eager annotations before writing output, while retaining per-target inspection diagnostics.
- Correct the single-tool first-use CLI commands and distinguish them from multiple-tool subcommands.
- Fixes the Intpot wordmark so its `int` prefix is off-white and its joined `pot` suffix is amber across the canonical lockup and social preview.
- Keep a direct, clearly labeled Feedback action visible in compact navigation, while retaining ModePot in the menu and keeping feedback context limited to the canonical public page.
- Keep personal GitHub, LinkedIn and X links beside the creator attribution with restrained text sizing instead of crowding project navigation.
- Keep the Intpot site-header prefix neutral and its pot suffix flask amber in light and dark themes.
- Preserve validated referring domains and direct visits in privacy-sanitized website analytics without retaining private URL queries or fragments.
- The Markdown downloads index now describes its guides clearly, and each guide advertises its own Markdown export.


## [0.11.0] - 2026-10-14

### Added

- Converters now recover a bounded closure of plain same-module helpers and immutable literal constants into standalone CLI, API, and MCP output, while retaining before-write refusal for unsupported state and ambiguous bindings.
- Public conversion now diagnoses missing retained-body bindings per target and refuses before output writes, while inspection remains available and explicit scaffolds cannot bypass this guard.

### Changed

- Adds privacy-safe browser-local playground outcome events. The shared `playground_preview_started` / `playground_preview_completed` contract includes only bounded project, mode, result, failure class, and an ephemeral per-attempt correlation ID; it excludes request values and output. No library telemetry was added.
- Clarify the roadmap's next milestone: scope-aware missing-binding diagnostics followed by executable same-module helper/constant recovery, with installed-artifact and generated-consumer verification gates.
- Intpot's architecture diagram now appears on the website homepage and relevant reference pages, with an accessible description and full-size link.

### Fixed

- Sanitize website SDK URL and acquisition payloads, disable generic autocapture and unused flags, and add emitted-hook and real-SDK automatic navigation privacy regressions.


## [0.10.0] - 2026-10-09

### Added

- Conversions now report and refuse tools whose function bodies cannot be recovered, with an explicit opt-in for `NotImplementedError` scaffolds.
- The Intpot homepage includes a bounded browser-local greeting playground showing one function's CLI, HTTP, and MCP representations without running Python adapters.
- The Intpot website provides product-owned documentation for the typed-tool workflow, supported interfaces, and conversion boundaries.
- The browser playground now has a dedicated `/playground/` page and illustrates the shipped greeting function, including its optional `excited` flag and string return value.

### Changed

- Add a compact Intpot family mark for small-size brand and package contexts.
- Add task-oriented build and conversion guides, schema and architecture references, and canonical Markdown downloads for deeper human and agent documentation.
- Expose the source-generated project roadmap as a secondary action in the homepage hero.
- Improved the documentation site's search, social-preview, structured-data, and AI-agent discovery metadata.
- Instrument intpot.modepot.io with privacy-conscious shared ModePot PostHog page analytics.
- Intpot's homepage now presents the canonical typed-tools promise, installation command, and browser-local playground boundary in a consistent landing-page flow.
- Intpot’s homepage, documentation, and playground now share the ModePot family’s typography, neutral light/dark surfaces, header, and control styling.
- Intpot’s site now keeps ModePot, GitHub, Community, and creator links visible in consistent desktop and compact navigation.
- Prioritize inspectable conversion diagnostics and bounded same-module dependency recovery in the roadmap, with behavioral conformance and compatibility acceptance gates.
- Replaced the crowded Intpot hero and social artwork with a minimal lockup built from the existing compact mark.
- Standardized the README hero to 600px and added a visible link to the ModePot family.
- The Intpot homepage and browser-local greeting playground share a gold-and-charcoal visual identity with a clearer, more compact hierarchy.
- The Intpot playground now aligns its Code, Run, and Output panels and makes interface choices, output views, and the Run action easier to distinguish.
- The Intpot playground pairs its typed Python definition with focused CLI, HTTP, and MCP request previews in a readable gold-and-charcoal workbench.
- The README now links directly to Intpot's live quick start, playground, and reference docs.
- The README prominently links to the project website beside the ModePot family link.
- The browser playground keeps result, typed arguments, interface response, and request trace in one bounded, keyboard-navigable output inspector beside the request and source.
- The website now explicitly loads documentation through Astro's glob content loader after the Astro upgrade.
- The website now publishes revision-linked README and roadmap pages generated from repository sources.

### Fixed

- Correct ModePot links in the website and public agent metadata.
- Expose editable CLI, HTTP API, and MCP request previews with independent validation, results, and typed-argument traces in the browser-local Intpot explorer.
- Header controls, including social links and search, now meet the minimum target size and have a visible search boundary.
- Refuse CLI-to-API/MCP conversion of parameter callbacks instead of silently dropping validation or transformation, while keeping callback metadata inspectable.
- The Intpot playground now keeps requests and their results together and uses readable, theme-aware colors.


## [0.9.0] - 2026-09-28

### Added

- FastAPI inspection, live serving, and generated applications now preserve operation IDs, route names, summaries, descriptions, tags, and deprecation state.
- FastAPI parameter aliases and exact Typer option declarations are now preserved across inspection, live serving, target projection, and generated applications.

### Changed

- CLI, FastAPI, and FastMCP now share explicit target parameter-placement rules across live and generated interfaces.
- Live and generated CLI, FastAPI, and FastMCP interfaces now preserve explicit framework-visible tool names separately from Python-safe bindings.

### Fixed

- Generated CLI, FastAPI, and FastMCP code now preserves valid source callable parameter bindings when canonical sanitization or collision suffixing changes their names.
- Live and ejected interfaces now share executable parity coverage for CLI, FastAPI, and FastMCP behavior, including defaults, naming, async results, errors, unannotated parameter contracts, and renamed recursive tools. Self-reference adaptation preserves parameters, local assignments, nested-scope shadowing, replacement-name collisions, and explicit `global` declarations. Generated CLIs preserve canonical underscore command names and top-level help, safely await coroutine objects returned by synchronous tools, and keep their framework helpers collision-safe. FastAPI routes preserve canonical names and parameter descriptions, and unknown HTTP methods consistently fall back to POST.
- FastAPI and FastMCP functions now preserve early-return control flow when converted to generated CLI commands, including functions with source-framework return annotations.
- Generated code now preserves imports required by function bodies and annotations using structural, per-binding analysis, including aliases, forward references, augmented assignments, and deletions. Generated framework imports use private aliases, and unavoidable public binding collisions fail explicitly instead of producing incorrect code.


## [0.8.0] - 2026-09-01

### Added

- Intpot now compiles runtime and converted applications into an immutable, inspectable `ApplicationSchema` with target projections shared by generation, with a runnable canonical-schema example.

### Changed

- Canonical schemas now reject enum, opaque, timezone-aware/folded temporal, and Decimal NaN defaults that standalone code or stable hashing cannot preserve; render supported structured defaults through private collision-resistant imports; distinguish source types in equality and strict JSON using an unambiguous ``$intpot`` envelope; and keep copied ``App.tools`` compatibility metadata available while retaining identity for opaque defaults Python cannot copy.
- The README now visualizes how Intpot connects one normalized schema to live and generated interfaces and links the shared ModePot Discord community.


## [0.7.2] - 2026-08-28

### Changed

- Add structured contributor onboarding and issue-backed or generated orphan changelog fragments.

### Fixed

- Checked-in generated examples are now executed through real CLI, MCP, and FastAPI behavior during verification.
- FastAPI conversions now reject unsupported dependency injection instead of generating code that can fail at runtime.
- Typer 0.9 remains usable with current Click releases across intpot's public CLI and Typer app conversion.
- FastMCP 2.x applications are inspected correctly, and MCP parameter descriptions are preserved across conversions.


## [0.7.1] - 2026-08-24

### Changed

- The README, roadmap, and installed coding-agent guidance now state the converter's current fidelity limits and planned correctness work. ([#107](https://github.com/tugrulguner/intpot/pull/107))

### Fixed

- Function body extraction no longer crashes on Python 3.14, which removed the deprecated `ast.Str` alias. ([#108](https://github.com/tugrulguner/intpot/pull/108))


## [0.7.0] - 2026-08-21

### Changed

- `AGENTS.md` is no longer included in the installed wheel. It documents the repository for contributors and was never useful to installed packages. ([#97](https://github.com/tugrulguner/intpot/pull/97))
- Directory conversion now mirrors the source tree. `myproject/alpha/tools.py`
  becomes `converted/alpha/tools_mcp.py` rather than `converted/tools_mcp.py`, so output
  paths change for any nested directory conversion.

  This also fixes data loss: outputs were named from the source basename alone, so two
  sources sharing a filename in different packages wrote to the same path and the second
  silently replaced the first — while the command printed a success line for each, so the
  count looked right unless you listed the directory. `tools.py`, `main.py` and `cli.py`
  are exactly the names projects repeat across packages. ([#99](https://github.com/tugrulguner/intpot/pull/99))

### Fixed

- Imports are no longer dropped from generated code. `import os.path` binds `os`, but the
  scan recorded the binding as `os.path`, so it never matched a body using
  `os.path.join(...)`. A statement importing several names was also kept or dropped as a
  whole, so `import os.path, typer` lost `os.path` when the framework import was filtered
  out. Both left a file that compiled cleanly and raised `NameError` when the command ran.
  Imports are now tracked per bound name, and only the names a body actually uses are
  emitted. ([#100](https://github.com/tugrulguner/intpot/pull/100))
- A source that cannot be imported or parsed is now reported instead of crashing or
  vanishing. `intpot inspect`, `to *`, `eject` and `serve` dumped a full traceback and
  exited 2 when the source raised during import; a source calling `sys.exit()` at import
  made intpot exit with that source's own code and print nothing, and stopped a directory
  scan dead; and a file with a syntax error was reported as simply having no app in it,
  indistinguishable from a valid module, and skipped silently during a scan. All of these
  now say what went wrong, name the file, and exit 1, while a scan reports the bad file and
  converts the rest. Missing-framework hints also stopped guessing: a module merely
  containing "fastapi" in its name no longer advises installing `intpot[api]`. Separately, a
  tool with a parameter named `_fn` no longer breaks `serve --cli`. ([#101](https://github.com/tugrulguner/intpot/pull/101))


## [0.6.0] - 2026-08-15

### Changed

- **Breaking:** `@app.tool()` now rejects functions with `*args` or `**kwargs`, raising
  `ValueError` when the tool is registered — which is import time for most apps. Variadic
  parameters have no representation that means the same thing as a CLI argument, an HTTP
  request body, and an MCP tool schema, so intpot refuses rather than guessing. Replace them
  with explicit named parameters. In the same change, positional-only parameters and
  ordinary parameters named `self` or `cls` are now preserved and called correctly in all
  three modes, where before they raised `TypeError` or were silently dropped. ([#88](https://github.com/tugrulguner/intpot/pull/88))

### Fixed

- Tools that return nothing are no longer annotated as returning `str`. An ejected FastAPI
  endpoint over a body returning `None` failed response validation on every call — a 500 —
  and a tool with no return annotation did the same as soon as it returned a non-string.
  `-> None` now stays `None`, and an unannotated return becomes `Any`. ([#83](https://github.com/tugrulguner/intpot/pull/83))
- Converting a Typer command that prints more than once no longer loses output. Each
  `typer.echo` became its own `return`, so an echo inside a loop returned on the first
  iteration and a command that printed every item produced exactly one — silently. Bodies
  with several echoes, or echoes inside control flow, now collect their output and return
  all of it; a single trailing echo still returns its value directly. ([#84](https://github.com/tugrulguner/intpot/pull/84))
- Agent guidance installed by `intpot add skills` now uses valid activation metadata and updates shared files without overwriting project content. ([#85](https://github.com/tugrulguner/intpot/pull/85))
- Single-file conversions now report detection failures clearly and create missing output directories. ([#86](https://github.com/tugrulguner/intpot/pull/86))
- FastAPI conversions now accept functions that return values on only some control-flow paths. ([#87](https://github.com/tugrulguner/intpot/pull/87))


## [0.5.1] - 2026-08-14

### Added

- `AGENTS.md` documents the codebase for coding agents working on intpot — the pipeline,
  the `ToolInfo` contract, the contribution workflow, the review criteria, and the
  conventions that exist because breaking them shipped real bugs. `docs/reviewing.md`
  covers the review procedure itself. Both are read by every agent and by humans; nothing
  tool-specific is kept in the repository. ([#66](https://github.com/tugrulguner/intpot/pull/66))

### Changed

- The roadmap now reflects what is built. It described basic body transforms, return-type
  coercion, round-trip tests and import resolution as future v2 work months after they
  shipped, and still labelled 0.4 as current. Remaining items link to their issues. ([#68](https://github.com/tugrulguner/intpot/pull/68))

### Fixed

- The CLI reference in the README now covers every command and flag. `intpot inspect` had
  no section at all, `--dry-run` and `--verbose` went unmentioned on the conversion
  commands, and `serve --cli` was still documented as though it could not take arguments. ([#64](https://github.com/tugrulguner/intpot/pull/64))
- The skills installed by `intpot add skills` now describe the current API. They had not
  been updated since 0.3.0 and covered only the conversion commands — an agent reading them
  learned nothing about `intpot.App`, `@app.tool`, `serve` or `eject`, and one example
  referenced a `ParameterInfo.annotation` field that does not exist. ([#65](https://github.com/tugrulguner/intpot/pull/65))
- `intpot add skills --agent claude` now installs skills Claude Code can actually find. It
  wrote a flat `.claude/skills/intpot-cli.md` with no YAML frontmatter; Claude Code
  discovers skills as `.claude/skills/<name>/SKILL.md` and reads the frontmatter to decide
  relevance, so the installed files were never loaded. The other five agents were
  unaffected. ([#67](https://github.com/tugrulguner/intpot/pull/67))
- FastAPI endpoints named `root` are no longer dropped during conversion. Built-in routes
  were filtered by function name and `root` was on that list, so the usual handler for `/`
  silently disappeared from every conversion. FastAPI's own documentation routes are now
  excluded by route type instead, which is exact. ([#70](https://github.com/tugrulguner/intpot/pull/70))
- Tools written on a single line — `def double(x: int) -> int: return x * 2` — now convert
  correctly. The extracted body included the `def` line itself, so the generated command or
  endpoint defined a nested function and never called it, producing no output at all. ([#71](https://github.com/tugrulguner/intpot/pull/71))
- `intpot add skills` no longer installs into projects that use no AI agent. `.github/` was
  treated as evidence of Copilot and `AGENTS.md` as evidence of Codex, so an ordinary repo
  with a CI workflow had intpot's skills appended to its own AGENTS.md. Copilot is now
  detected from `.github/copilot-instructions.md`, and Codex must be requested with
  `--agent codex`. ([#72](https://github.com/tugrulguner/intpot/pull/72))
- Generated and scaffolded FastAPI servers now bind `127.0.0.1` instead of `0.0.0.0`.
  `intpot serve --api` already defaulted to loopback, but `eject --to api` and
  `init --type api` produced files that listened on every network interface. ([#73](https://github.com/tugrulguner/intpot/pull/73))
- Typer apps are readable again on typer 0.27, which vendors its own copy of click. Every
  `isinstance` and identity check against the standalone `click` package stopped matching,
  so `intpot inspect`, `to mcp`, `to api` and `to cli` found no tools at all in any Typer
  source, and would have typed every parameter `str` had they found them. ([#77](https://github.com/tugrulguner/intpot/pull/77))
- Generated code now parses regardless of what the source app contains. A parameter
  description holding a quote, newline or backslash produced an unterminated string literal
  from `to cli` and `to api`; two parameters whose names sanitised onto the same identifier
  produced a duplicate argument; non-ASCII names like `café` were mangled to `caf_`; and
  `intpot init` accepted project names containing quotes, scaffolding a project that would
  not parse. ([#79](https://github.com/tugrulguner/intpot/pull/79))


## [0.5.0] - 2026-08-10

### Changed

- `intpot serve --api` now reads tool arguments from the request body instead of the
  query string, matching the code that `intpot eject --to api` generates. Serving and
  ejecting the same app previously produced two different HTTP interfaces. Parameters
  carrying an explicit source — `Query`, `Header`, or `Path` — are honoured as declared.
  **If you call a served app with query-string arguments, send a JSON body instead.** ([#54](https://github.com/tugrulguner/intpot/pull/54))
- The package description now reflects what intpot does — define tools once and serve them
  as a CLI, API, or MCP server, as well as converting between the three. The old text
  described only the converter, which predates the `intpot.App` runtime. ([#55](https://github.com/tugrulguner/intpot/pull/55))
- `intpot serve --api` and `App.serve(mode="api")` now bind `127.0.0.1` instead of
  `0.0.0.0`, so a served app is no longer reachable from the network by default. **Pass
  `--host 0.0.0.0` if you were relying on that.** Alongside it, `intpot --version` no
  longer crashes when package metadata is unreadable, and identifiers keep their leading
  underscores — `_name` used to be rewritten to `name`, which could collide with a real
  `name` in generated code. ([#60](https://github.com/tugrulguner/intpot/pull/60))

### Fixed

- `intpot eject --to api` no longer generates code that fails on every request. The
  handler was annotated `-> dict` regardless of what the preserved function body actually
  returned, so FastAPI validated the response against `dict` and raised
  `ResponseValidationError`. The annotation now follows the tool's real return type. ([#52](https://github.com/tugrulguner/intpot/pull/52))
- Generated Typer CLIs now print what their commands return. `intpot eject --to cli`
  emitted the preserved function body directly under `@app.command()`, and Typer discards
  return values, so the command computed its result and printed nothing — the same bug
  fixed for `intpot serve --cli` in 0.4.1, which never reached the code generator. Async
  tools are also fixed: the generated command was `async def`, which Typer never awaits,
  and now runs the body through `asyncio.run`. ([#53](https://github.com/tugrulguner/intpot/pull/53))
- `intpot to api` no longer generates handlers that fail on every request. Converted
  handlers are annotated `-> dict`, but the body returned whatever the source function
  returned, so FastAPI rejected the response. Scalar returns are now wrapped as
  `{"result": ...}` — matching the stub the converter already emits for tools with no
  body — while sources that already return a mapping are left as they are. ([#56](https://github.com/tugrulguner/intpot/pull/56))
- The worked examples in the README and `examples/conversions/` now match what the
  generators actually emit. Every example showed output from an older version of the
  templates — one of them a Pydantic request model that has not been generated in a long
  time. ([#57](https://github.com/tugrulguner/intpot/pull/57))
- `intpot serve --cli` can now actually run your tools. Arguments meant for the served app
  were rejected by intpot's own argument parser, and any that got past it were discarded
  before Typer saw them, so the command could only ever print an error. Use `--` to pass
  through a flag that intpot also defines, such as `--port`. ([#58](https://github.com/tugrulguner/intpot/pull/58))
- Converting a directory no longer aborts when one file fails to import. Discovery
  executes each candidate module to find its app instance, and any error other than a
  missing app propagated out and killed the whole scan, so none of the working files were
  converted either. Bad files are now skipped with a message on stderr. ([#59](https://github.com/tugrulguner/intpot/pull/59))
- Tools declaring `*args` or `**kwargs` no longer break `intpot serve --api` — variadic
  parameters have no HTTP equivalent and are left out of the route instead of producing a
  signature FastAPI cannot serve. Generated code also stops reformatting the blank lines
  inside a preserved function body; only the spacing between top-level definitions is
  normalised. ([#61](https://github.com/tugrulguner/intpot/pull/61))

## [0.4.2] - 2026-08-08

### Added

- `@app.tool()` accepts a `description` argument to override the description that would
  otherwise be derived from the function's docstring — useful when the docstring is
  written for developers reading the code rather than for the agent calling the tool.
  Thanks @itniuma2026 for a first contribution! ([#44](https://github.com/tugrulguner/intpot/pull/44))

### Fixed

- `async def` tools now actually run under `intpot serve --cli`. The CLI wrapper called
  the function but never awaited it, so an async tool printed a coroutine repr instead of
  its result; the coroutine is now run to completion before its return value is echoed.
  Thanks @guyua9 for a first contribution! ([#45](https://github.com/tugrulguner/intpot/pull/45))
- Converting a FastAPI app no longer collapses every parameter into a request body.
  `Query`, `Header`, `Path`, and `Body` sources are now detected during inspection and
  preserved in generated code, so a query parameter stays a query parameter instead of
  becoming `Body(...)`. Thanks @MhussainD4772 for a first contribution! ([#47](https://github.com/tugrulguner/intpot/pull/47))

## [0.4.1] - 2026-04-08

### Fixed

- `intpot serve --cli` now prints return values — tool functions were executing but silently dropping output because Typer commands require explicit `typer.echo()` calls. The CLI builder now wraps registered functions so return values are printed automatically.

## [0.4.0] - 2026-04-07

### Added

- **`intpot.App` — write once, serve everywhere runtime** — define tools with `@app.tool()` and serve them as CLI, API, or MCP server without any conversion step
- **`intpot serve` command** — `intpot serve app.py --cli/--api/--mcp` serves an intpot App as a Typer CLI, FastAPI server, or FastMCP server
- **`intpot eject` command** — `intpot eject app.py --to cli/api/mcp` exports an intpot App as standalone framework code (uses existing generators)
- `App.tool()` decorator — registers functions with full signature introspection (types, defaults, docstrings, async support)
- `App.serve(mode, host, port)` — programmatic serving in any mode
- `App.eject(target)` — programmatic code generation returning standalone framework code as a string
- `App.tools` property — access normalized `ToolInfo` list for all registered tools
- Runtime builders: `build_typer_app`, `build_fastapi_app`, `build_fastmcp_app` — dynamically construct live framework instances from registered tools
- `examples/universal_app.py` — example demonstrating the new App pattern
- 32 new tests covering App class, runtime builders, serve command, and eject command (136 total)

### Changed

- The existing conversion pipeline (`intpot to cli/mcp/api`, `intpot.load()`, `IntpotApp`) is fully preserved and unchanged

## [0.3.0] - 2026-03-26

### Added

- **`intpot add skills` command** — install intpot skills/rules for AI coding agents directly into your project
- Auto-detects which agents are configured by checking for `.claude/`, `.cursor/`, `.windsurf/`, `.github/`, `.clinerules/`, and `AGENTS.md`
- Supports 6 agents: **Claude Code**, **Cursor**, **Windsurf**, **GitHub Copilot**, **Cline**, and **OpenAI Codex CLI**
- `--agent` flag to target a specific agent (e.g. `intpot add skills --agent claude`)
- `--path` flag to target a specific project directory
- Installs two skill files per agent: **intpot CLI** (command reference) and **intpot Python API** (programmatic usage)
- Idempotent — safe to run multiple times without duplicating content
- Each agent gets the correct file format: `.md` for Claude/Windsurf/Cline, `.mdc` with frontmatter for Cursor, appended sections for Copilot/Codex
- 14 new tests covering all agents, auto-detection, edge cases, and content quality

## [0.2.6] - 2026-03-16

### Fixed

- FastAPI `Body(...)` no longer emits `PydanticUndefined` as a literal default — parameters using `Body(...)` are now correctly treated as required
- MCP `ctx: Context` parameters are filtered out during inspection so they don't bleed into CLI/API output where `Context` is undefined
- `copy.deepcopy` in transforms no longer breaks `_SENTINEL` identity checks — `_SENTINEL` is now a singleton class that survives copy/deepcopy
- Generated code now includes source imports (e.g. `import json`) that the original function body references, preventing `NameError` at runtime
- CLI inspector now unwraps Typer-decorated callbacks before extracting source imports (Typer wraps callbacks, causing `inspect.getfile` to resolve to `typer/main.py` instead of the user's source file)
- Template whitespace cleanup — removed extra blank lines emitted when no extra imports are present

### Added

- `extract_source_imports(fn)` utility — AST-based extraction of imports referenced by a function body
- `source_imports` field on `ToolInfo` for carrying per-tool import requirements through the pipeline
- Extra imports rendering in all three output templates (CLI, MCP, API)
- Dependency injection comments in generated code — `Depends()` parameters are surfaced as `# NOTE:` comments
- Generated API code now includes `if __name__ == "__main__": uvicorn.run(...)` entry point, matching CLI and MCP templates
- Advanced example apps (`advanced_cli.py`, `advanced_mcp.py`, `advanced_api.py`) exercising real-world patterns
- `scripts/demo.sh` — full demo script that runs all conversions, scaffolding, and directory discovery, saving outputs to `examples/conversions/`
- `scripts/manual_test.py` — targeted verification script for all v0.2.4 bug fixes
- 8 new roundtrip tests validating generated code compiles and preserves tool signatures (90 total)

## [0.2.3] - 2026-03-04

### Fixed

- CLI inspector now converts hyphenated command names to underscores (e.g. `add-numbers` → `add_numbers`) to produce valid Python identifiers
- PascalCase generator handles camelCase, snake_case, and hyphenated names correctly (was using Jinja2 `capitalize` which lowercased everything)
- CLI inspector uses Click's `param.required` flag instead of checking `default is not None` — fixes false defaults for required params
- MCP inspector async fallback uses `ThreadPoolExecutor` instead of deprecated `get_event_loop()`
- Detector uses path-hashed module names to prevent collisions when loading multiple files with the same stem
- Detector cleans up `sys.modules` after loading source files
- Discovery narrows exception catching to `DetectionError | SyntaxError | ImportError | OSError` instead of bare `Exception`
- Templates escape triple-quotes in docstrings via `escape_doc` filter
- API template conditionally imports pydantic only when needed
- API template uses `http_method` from `ToolInfo` instead of hardcoding POST

### Added

- `--version` / `-V` flag on CLI
- `IntpotApp.__repr__()` for better debugging
- `IntpotApp.tools` public property
- `IntpotApp.write()` accepts `SourceType` enum in addition to strings
- `ToolInfo.http_method` field — API inspector captures HTTP methods from routes
- Friendly `ModuleNotFoundError` messages pointing to `pip install intpot[mcp]` / `intpot[api]`
- Path separator validation in `intpot init`
- 16 new tests (60 total)

### Changed

- Deduplicated CLI command logic into shared `_convert.py` module
- Shared `python_type_name` utility in `inspectors/_utils.py`
- Release workflow requires CI to pass before publishing
- Removed unused `rich` dependency
- Fixed README reference to `ToolDef` → `ToolInfo`

## [0.2.1] - 2026-03-02

### Added

- **Python API** — `intpot.load()` accepts file paths or live app instances (FastMCP, Typer, FastAPI) and returns an `IntpotApp` with `.to_cli()`, `.to_mcp()`, `.to_api()` methods
- **`.write(path, target)`** — generate and write to a file in one step from the Python API
- **Directory auto-discovery** — `intpot to cli ./myproject/` scans a directory for convertible apps
- `detect_instance()` function for detecting live Python objects (not just files)
- `discover_sources()` function for recursive directory scanning
- `IntpotApp` wrapper class for programmatic conversions
- Pyright type checking (`make typecheck`) with `[tool.pyright]` config
- pytest-cov for test coverage reporting
- CI typecheck job and coverage in test job
- Example conversion files with input/output headers for all 6 directions
- Full README rewrite with architecture diagram, Python API docs, CLI reference
- CONTRIBUTING.md project structure and type checking sections
- New tests for Python API, discovery, and `.write()` (44 total)

## [0.1.0] - 2026-03-02

### Added

- Core inspection engine for CLI (Typer), MCP (FastMCP), and API (FastAPI) apps
- Code generation for all 6 conversion directions (CLI↔MCP↔API)
- `intpot to cli` command — convert MCP/API source to a Typer CLI
- `intpot to mcp` command — convert CLI/API source to a FastMCP server
- `intpot to api` command — convert CLI/MCP source to a FastAPI app
- `intpot init` command — scaffold new CLI, MCP, or API projects
- Jinja2-based template rendering for generated code
- Auto-detection of source framework type
- Full test suite (29 tests)
