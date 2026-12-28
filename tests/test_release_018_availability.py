"""Check the release boundary where readers encounter each feature."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize(
    "feature",
    [
        "classes with distinct string values",
        "list[str] | None = typer.Argument(None)",
        "scalar Typer `Path` inputs",
        "required positional `list[Path]`",
        ".capture_stdout()",
        ".with_source_bindings(",
        "plain synchronous helper directly",
    ],
)
def test_readme_release_boundary(feature):
    blocks = (ROOT / "README.md").read_text().split("\n\n")
    paragraphs = (" ".join(p.split()) for p in blocks)
    paragraph = next(p for p in paragraphs if feature in p)
    assert "v0.18.0" in paragraph
    assert "unreleased" not in paragraph.lower()


def test_roadmap_distinguishes_selected_exports_from_full_conversion():
    roadmap = (ROOT / "ROADMAP.md").read_text()
    section = roadmap.split("## v0.18 — Current foundation", 1)[1].split("\n## ", 1)[0]
    assert "Docling" in section and "pdfly" in section
    assert "full application conversion" in section
