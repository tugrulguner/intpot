"""Guards against documentation drifting away from the code it describes.

These live as tests rather than as review guidance because a test runs for every
contributor on every PR, whether or not they use an agent. Both failures they catch
have happened: #64 shipped a CLI reference missing several flags, and AGENTS.md
referenced a path that had moved.
"""

from __future__ import annotations

import re
import subprocess
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import pytest
from typer.main import get_command

from intpot.cli import app

REPO_ROOT = Path(__file__).resolve().parent.parent

# Typer generates these; they are not intpot's interface to document.
_GENERATED_FLAGS = {"--help", "--install-completion", "--show-completion"}


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "src/intpot/templates/skills/intpot-cli.md",
        "src/intpot/templates/skills/intpot-python.md",
        "website/src/content/docs/conversion-boundaries.md",
    ],
)
def test_annotation_diagnostics_release_availability(path):
    text = (REPO_ROOT / path).read_text()
    assert "String/postponed annotation bindings (v0.12.0)" in text
    assert "**Availability:** requires v0.12.0 or newer." in text
    assert "Until v0.12.0 is available from your package index" not in text
    assert "String/postponed annotation bindings (unreleased)" not in text


def _cli_flags() -> list[tuple[str, str]]:
    """Every long option the CLI exposes, as (command path, flag)."""
    found: list[tuple[str, str]] = []

    def walk(command: Any, path: list[str]) -> None:
        for param in command.params:
            for opt in getattr(param, "opts", []):
                if opt.startswith("--") and opt not in _GENERATED_FLAGS:
                    found.append((" ".join(path), opt))
        # Duck-typed: typer vendors its own click, so `isinstance(command,
        # click.Group)` matches nothing and this walk silently stopped
        # descending into subcommands. See test_cli_flag_discovery_is_not_vacuous.
        children = getattr(command, "commands", None)
        if isinstance(children, dict):
            for name, sub in children.items():
                walk(sub, [*path, name])

    walk(get_command(app), ["intpot"])
    return sorted(set(found))


# Every command that exposes at least one long flag. Hard-coded on purpose:
# deriving it from the same walk being tested would make the check circular.
_COMMANDS_WITH_FLAGS = [
    "intpot serve",
    "intpot inspect",
    "intpot eject",
    "intpot init",
    "intpot to cli",
    "intpot to mcp",
    "intpot to api",
    "intpot add skills",
]


def test_cli_flag_discovery_is_not_vacuous():
    """A parametrised test that collects nothing still reports green.

    The walk above used to gate on `isinstance(command, click.Group)`. typer
    0.27 vendors click, so that matched nothing, the walk never descended, and
    this file quietly went from 22 flag assertions to 1 — with the whole suite
    still passing. A silently empty guard is worse than no guard.
    """
    flags = _cli_flags()
    discovered = {command for command, _ in flags}

    assert len(flags) >= 15, f"only {len(flags)} flags discovered: {flags}"
    missing = [c for c in _COMMANDS_WITH_FLAGS if c not in discovered]
    assert not missing, f"not discovered: {missing} (found {sorted(discovered)})"


@pytest.mark.parametrize(("command", "flag"), _cli_flags())
def test_readme_documents_every_cli_flag(command: str, flag: str) -> None:
    readme = (REPO_ROOT / "README.md").read_text()
    # Whole-token match: `--to` must not be satisfied by `--total`, and a flag
    # documented in prose ("`intpot --version`") counts as documented.
    pattern = rf"(?<![\w-]){re.escape(flag)}(?![\w-])"
    assert re.search(pattern, readme), (
        f"`{command} {flag}` is not mentioned in README.md. "
        f"Add it to the CLI Reference section."
    )


# A backticked token is treated as a repo path if it looks like one. Prose and
# code samples in the README use plenty of paths that intentionally don't exist
# (`app.py`, `mcp_server.py`), so only the two contributor-facing docs are checked.
_DOC_FILES = ("AGENTS.md", "CONTRIBUTING.md", "docs/reviewing.md", "docs/releasing.md")

# Paths in AGENTS.md's layout table are relative to the package, not the repo.
_PATH_ROOTS = (Path(), Path("src/intpot"))

_PATH_TOKEN = re.compile(r"`([A-Za-z0-9_.*/-]+/[A-Za-z0-9_.*/-]*)`")


def _documented_paths() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name in _DOC_FILES:
        text = (REPO_ROOT / name).read_text()
        for token in _PATH_TOKEN.findall(text):
            if token.startswith(("http", "//")):
                continue
            # A repo-relative path carries an extension or a trailing slash.
            # Without that rule an org/repo slug like `tugrulguner/intpot`
            # reads as a path.
            if "." not in token.rsplit("/", 1)[-1] and not token.endswith("/"):
                continue
            found.append((name, token))
    return sorted(set(found))


def _tracked_paths() -> set[str]:
    out = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return set(out.splitlines())


_TRACKED = _tracked_paths()


def _git_knows(rel: str) -> bool:
    """Whether git tracks this path, the directory it names, or the glob it spells."""
    if rel in _TRACKED:
        return True
    # A doc added in this same commit isn't tracked yet.
    if (REPO_ROOT / rel).exists():
        return True
    if any(p.startswith(rel.rstrip("/") + "/") for p in _TRACKED):
        return True
    return "*" in rel and any(fnmatch(p, rel) for p in _TRACKED)


def _git_ignores(rel: str) -> bool:
    """Some paths are named in the docs precisely because they must not be committed.
    Asking git rather than the filesystem keeps this test from depending on whatever
    happens to be lying around in a given checkout."""
    return (
        subprocess.run(
            ["git", "check-ignore", "-q", rel], cwd=REPO_ROOT, check=False
        ).returncode
        == 0
    )


# Guidance for agents working on intpot belongs in AGENTS.md and docs/reviewing.md,
# which every tool reads. It used to live in .claude/skills/, where no other agent
# could see it and two rules went wrong unnoticed. `intpot add skills` writing these
# directories into a *user's* project is the product and is unaffected.
_VENDOR_DIRS = (".claude/", ".cursor/", ".windsurf/", ".clinerules/", ".github/copilot")


def test_no_vendor_specific_agent_files_are_tracked() -> None:
    tracked = sorted(p for p in _TRACKED if p.startswith(_VENDOR_DIRS))
    assert not tracked, (
        f"Vendor-specific agent files are tracked: {tracked}. "
        f"Put the guidance in AGENTS.md or docs/reviewing.md so every agent reads it, "
        f"and keep any tool-specific wrapper untracked."
    )


@pytest.mark.parametrize(("doc", "token"), _documented_paths())
def test_docs_reference_only_paths_that_exist(doc: str, token: str) -> None:
    for root in _PATH_ROOTS:
        rel = str(root / token) if str(root) != "." else token
        if _git_knows(rel) or _git_ignores(rel):
            return
    tried = " or ".join(str(r) if str(r) != "." else "<repo root>" for r in _PATH_ROOTS)
    pytest.fail(
        f"{doc} references `{token}`, which git does not know about under {tried}"
    )


@pytest.mark.parametrize(
    ("doc", "command", "expected"),
    [
        (
            "website/src/content/docs/quickstart/index.mdx",
            "intpot serve app.py --cli -- Ada",
            "Hello, Ada!",
        ),
        (
            "website/src/content/docs/build-an-app.md",
            "intpot serve app.py --cli -- Ada --excited",
            "Hello, Ada!",
        ),
        (
            "README.md",
            "intpot serve app.py --cli greet World --greeting Hi",
            "Hi, World!",
        ),
    ],
)
def test_documented_cli_runs_its_corresponding_declaration(
    doc: str, command: str, expected: str, tmp_path: Path
) -> None:
    import shlex
    import sys

    text = (REPO_ROOT / doc).read_text()
    assert command in text
    declaration = re.search(r"```python\n(.*?)```", text, re.DOTALL)
    assert declaration is not None
    (tmp_path / "app.py").write_text(declaration.group(1))
    result = subprocess.run(
        [str(Path(sys.executable).with_name("intpot")), *shlex.split(command)[1:]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == expected
