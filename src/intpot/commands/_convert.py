"""Shared conversion logic for CLI commands."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import typer
import typer.core

from intpot.converter import (
    IntpotApp,
    MissingBindingError,
    MissingFunctionBodyError,
    UnsupportedAPINumericRangeError,
    UnsupportedCLINumericRangeError,
    UnsupportedCLIParameterCallbackError,
    UnsupportedFastAPIDependencyError,
    UnsupportedMCPNumericRangeError,
)
from intpot.core.inspectors.base import InspectionError
from intpot.core.models import SourceType


def conversion_option(default: bool | None, *flags: str, help: str) -> Any:
    """Avoid legacy Typer passing None as an explicit Click flag value."""
    backend = getattr(typer.core, "click", None)
    unset = getattr(getattr(backend, "core", None), "UNSET", None)
    options = {"flag_value": unset} if unset is not None else {}
    return typer.Option(default, *flags, help=help, **options)


def tool_selection_option() -> Any:
    return conversion_option(
        None, "--tool", help="Convert only these canonical tool names (repeatable)"
    )


def source_binding_option() -> Any:
    return conversion_option(
        None,
        "--source-binding",
        help="Import a missing global from the trusted command package (repeatable; one --tool)",
    )


def recover_helpers_option() -> Any:
    return conversion_option(
        False,
        "--recover-helpers",
        help="Import verified functions, parameter enums, module loggers, registry key lists and Rich stderr consoles (one trusted --tool)",
    )


def capture_stdout_option() -> Any:
    return conversion_option(
        None,
        "--capture-stdout",
        help="Return a trusted helper's entire stdout as text or binary (Base64). Requires one --tool.",
    )


def callback_policy_option() -> Any:
    """Keep the opt-in policy a value option on legacy and vendored Typer."""
    return conversion_option(
        None,
        "--callback-policy",
        help="Opt in to exclusive-informational CLI callbacks (API/MCP only)",
    )


def _schema_or_exit(
    source_type: SourceType,
    app_instance: object,
    target: SourceType,
    *,
    source_path: Path,
    allow_scaffold: bool = False,
    tools: list[str] | None = None,
    callback_policy: str | None = None,
    bindings: list[str] | None = None,
    recover_helpers: bool = False,
    capture_stdout: str | None = None,
):
    try:
        application = IntpotApp(source_type, app_instance, source_path=source_path)
        if tools is not None:
            application = application.select(*tools)
        if capture_stdout is not None:
            application = application.capture_stdout(binary=capture_stdout == "binary")
        if bindings or recover_helpers:
            from intpot.core.detector import _package_import_target

            package = _package_import_target(source_path.resolve())
            module = sys.modules.get(package[0]) if package else None
            if source_type != SourceType.CLI or module is None:
                raise ValueError("Source bindings require a packaged CLI command")
            # Preserve callback and other projection refusals before adapting.
            try:
                application.project(
                    target,
                    allow_scaffold=allow_scaffold,
                    callback_policy=callback_policy,
                )
            except MissingBindingError as missing:
                try:
                    application = application.with_source_bindings(
                        module,
                        *(bindings or []),
                        recover_helpers=recover_helpers,
                        callback_policy=callback_policy,
                    )
                except ValueError as exc:
                    raise MissingBindingError(f"{exc}. {missing}") from None
            else:
                raise ValueError("No missing bindings on this target")
        return application.project(
            target, allow_scaffold=allow_scaffold, callback_policy=callback_policy
        )
    except (
        InspectionError,
        TypeError,
        ValueError,
        UnsupportedFastAPIDependencyError,
        UnsupportedCLIParameterCallbackError,
        UnsupportedCLINumericRangeError,
        UnsupportedAPINumericRangeError,
        UnsupportedMCPNumericRangeError,
        MissingFunctionBodyError,
        MissingBindingError,
    ) as exc:
        typer.echo(str(exc), err=True)
        if isinstance(exc, MissingBindingError) and source_type == SourceType.CLI:
            typer.echo(
                "For one trusted package command, use --tool NAME and review "
                "each missing global before adding --source-binding NAME. "
                "Use --recover-helpers for verified functions, parameter enums, module loggers, registry key lists and Rich stderr consoles.",
                err=True,
            )
        raise typer.Exit(1) from None


def _mirrored_destination(
    file_path: Path,
    source_root: Path,
    output: Path | None,
    suffix: str,
) -> Path:
    """Where one discovered source's output belongs, mirroring the source tree.

    Only the filename changes; the directories between the scanned root and the
    source are preserved. Naming outputs after the basename alone meant
    `alpha/tools.py` and `beta/tools.py` both wrote `tools_mcp.py`, and the
    second silently replaced the first.
    """
    # discover_sources resolves the directory it scans and yields absolute
    # paths, so the root has to be resolved too or relative_to raises.
    relative = file_path.resolve().relative_to(source_root.resolve())
    mirrored = relative.parent / f"{relative.stem}{suffix}.py"
    return (output / mirrored) if output else mirrored


def _plan_destinations(
    sources: list[tuple[Path, SourceType, object]],
    source_root: Path,
    output: Path | None,
    suffix: str,
) -> list[Path]:
    """Resolve every destination before writing any of them.

    Mirroring makes the source-to-destination mapping injective, so a collision
    here means an assumption broke rather than a project being unusual. Either
    way, finding out before the first write beats finding out after the last.
    """
    destinations = [
        _mirrored_destination(file_path, source_root, output, suffix)
        for file_path, _, _ in sources
    ]

    claimed: dict[Path, Path] = {}
    for (file_path, _, _), destination in zip(sources, destinations, strict=True):
        previous = claimed.get(destination)
        if previous is not None:
            typer.echo(
                f"Refusing to write: {previous} and {file_path} both map to "
                f"{destination}. Please report this — mirroring the source tree "
                f"is meant to make that impossible.",
                err=True,
            )
            raise typer.Exit(1)
        claimed[destination] = file_path

    return destinations


def convert(
    source: Path,
    output: Path | None,
    target: SourceType,
    label: str,
    suffix: str,
    *,
    verbose: bool = False,
    dry_run: bool = False,
    allow_scaffold: bool = False,
    tools: list[str] | None = None,
    callback_policy: str | None = None,
    bindings: list[str] | None = None,
    recover_helpers: bool = False,
    capture_stdout: str | None = None,
) -> None:
    """Shared conversion logic for all `intpot to *` commands.

    Args:
        source: Source file or directory.
        output: Output file or directory path (None for stdout).
        target: Target framework type (used to skip same-type sources).
        label: Human-readable label for output messages (e.g. "CLI app").
        suffix: File suffix for directory output (e.g. "_cli").
        verbose: Print discovery/detection details to stderr.
        dry_run: Print generated code to stdout without writing files.
        allow_scaffold: Emit NotImplementedError for unrecovered tool bodies.
    """
    from intpot.core.generators.api import APIGenerator
    from intpot.core.generators.cli import CLIGenerator
    from intpot.core.generators.mcp import MCPGenerator

    generators = {
        SourceType.CLI: CLIGenerator,
        SourceType.MCP: MCPGenerator,
        SourceType.API: APIGenerator,
    }
    generator = generators[target]()

    if capture_stdout is not None:
        if capture_stdout not in ("text", "binary"):
            typer.echo("--capture-stdout requires text or binary", err=True)
            raise typer.Exit(1)
        if source.is_dir() or len(tools or []) != 1:
            typer.echo(
                "--capture-stdout requires one file and exactly one --tool", err=True
            )
            raise typer.Exit(1)
        if bindings or recover_helpers or callback_policy is not None:
            typer.echo(
                "--capture-stdout cannot be combined with source bindings, helper recovery or callback policies",
                err=True,
            )
            raise typer.Exit(1)

    if (bindings or recover_helpers) and (source.is_dir() or len(tools or []) != 1):
        typer.echo("Source bindings require one file and exactly one --tool", err=True)
        raise typer.Exit(1)

    if source.is_dir():
        from intpot.core.discovery import discover_sources

        sources = [
            (p, st, app)
            for p, st, app in discover_sources(source, verbose=verbose)
            if st != target
        ]
        if not sources:
            typer.echo("No convertible sources found.", err=True)
            raise typer.Exit(1)

        # Every destination is resolved up front, and dry-run reports exactly
        # the paths a real run would write.
        destinations = _plan_destinations(sources, source, output, suffix)

        planned: list[tuple[Path, Path, str]] = []
        for (file_path, source_type, app_instance), destination in zip(
            sources, destinations, strict=True
        ):
            schema = _schema_or_exit(
                source_type,
                app_instance,
                target,
                source_path=file_path,
                allow_scaffold=allow_scaffold,
                tools=tools,
                callback_policy=callback_policy,
            )
            planned.append((file_path, destination, generator.generate(schema)))

        for file_path, destination, code in planned:
            if dry_run:
                typer.echo(f"# --- Would generate: {destination} ---")
                typer.echo(code)
            elif output:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(code)
                typer.echo(f"Generated {label}: {destination}")
            else:
                # The relative path, not the basename: two `tools.py` in
                # different packages are indistinguishable otherwise.
                relative = file_path.resolve().relative_to(source.resolve())
                typer.echo(f"# --- {relative} ---")
                typer.echo(code)
        return

    from intpot.core.detector import DetectionError, detect_source

    if verbose:
        print(f"Detecting: {source}", file=sys.stderr)

    try:
        source_type, app_instance = detect_source(source)
    except DetectionError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc

    if verbose:
        print(f"FOUND: {source} ({source_type.value})", file=sys.stderr)

    if source_type == target:
        typer.echo(f"Source is already a {label}.", err=True)
        raise typer.Exit(1)

    schema = _schema_or_exit(
        source_type,
        app_instance,
        target,
        source_path=source,
        allow_scaffold=allow_scaffold,
        tools=tools,
        callback_policy=callback_policy,
        bindings=bindings,
        recover_helpers=recover_helpers,
        capture_stdout=capture_stdout,
    )
    code = generator.generate(schema)

    if dry_run:
        out_path = output or Path(f"{source.stem}{suffix}.py")
        typer.echo(f"# --- Would generate: {out_path} ---")
        typer.echo(code)
    elif output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(code)
        typer.echo(f"Generated {label}: {output}")
    else:
        typer.echo(code)
