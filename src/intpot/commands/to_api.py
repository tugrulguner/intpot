"""Convert a source app to a FastAPI app."""

from __future__ import annotations

from pathlib import Path

import typer

from intpot.commands._convert import (
    callback_policy_option,
    capture_stdout_option,
    conversion_option,
    convert,
    recover_helpers_option,
    source_binding_option,
    tool_selection_option,
)
from intpot.core.models import SourceType


def to_api(
    source: Path = typer.Argument(
        ..., help="Path to a source Python file or directory"
    ),
    output: Path = conversion_option(
        None, "--output", "-o", help="Output file or directory path"
    ),
    verbose: bool = conversion_option(
        False, "--verbose", "-v", help="Print detection details to stderr"
    ),
    dry_run: bool = conversion_option(
        False, "--dry-run", help="Preview output without writing files"
    ),
    tools: list[str] = tool_selection_option(),
    callback_policy: str = callback_policy_option(),
    capture_stdout: str = capture_stdout_option(),
    bindings: list[str] = source_binding_option(),
    recover_helpers: bool = recover_helpers_option(),
    allow_scaffold: bool = conversion_option(
        False,
        "--allow-scaffold",
        help="Emit explicit NotImplementedError scaffolds for missing bodies",
    ),
) -> None:
    """Convert a CLI or MCP source to a FastAPI app."""
    convert(
        source,
        output,
        target=SourceType.API,
        label="FastAPI app",
        suffix="_api",
        verbose=verbose,
        dry_run=dry_run,
        allow_scaffold=allow_scaffold,
        tools=tools or None,
        callback_policy=callback_policy,
        capture_stdout=capture_stdout,
        bindings=bindings or None,
        recover_helpers=recover_helpers,
    )
