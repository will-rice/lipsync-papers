"""Tests for removing papers from the corpus."""

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from papers_pipeline.batching import expected_figures, expected_markdown
from papers_pipeline.errors import PipelineError
from papers_pipeline.indexing import write_index, write_title_index
from papers_pipeline.inventory import read_inventory, write_inventory
from papers_pipeline.models import FailureAttempt, Paper, PipelineState
from papers_pipeline.pipeline import remove_papers
from papers_pipeline.state import load_state, save_state

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
KEPT = Paper(
    identifier="arxiv:2401.12345",
    title="Kept",
    abstract="Abstract.",
    authors=("A. Author",),
    published=datetime(2024, 1, 2, tzinfo=timezone.utc),
    url="https://arxiv.org/abs/2401.12345",
    source="arxiv",
    input_format="html",
    input_url="https://arxiv.org/html/2401.12345",
    arxiv_id="2401.12345",
)
DROPPED = KEPT.model_copy(
    update={
        "identifier": "arxiv:2307.12950v3",
        "title": "Dropped",
        "published": datetime(2023, 7, 24, tzinfo=timezone.utc),
        "arxiv_id": "2307.12950v3",
    }
)
# The same paper, converted before its row learned its arXiv version.
OLDER_COPY = DROPPED.model_copy(update={"identifier": "arxiv:2307.12950"})
# A DOI ending like an arXiv version names no other copy.
BLOCKED = KEPT.model_copy(
    update={
        "identifier": "doi:10.1000/blockedv2",
        "title": "Blocked",
        "arxiv_id": None,
        "doi": "10.1000/blockedv2",
    }
)
BLOCKED_LOOKALIKE = BLOCKED.model_copy(update={"identifier": "doi:10.1000/blocked"})
README = "# Papers\n\n<!-- papers-index:start -->\n<!-- papers-index:end -->\n"


def write_corpus(root: Path) -> None:
    """Write a repository with converted, blocked and duplicated papers."""
    write_inventory(root / "papers.csv", [KEPT, DROPPED, BLOCKED])
    for paper in (KEPT, DROPPED, OLDER_COPY, BLOCKED_LOOKALIKE):
        markdown = expected_markdown(root, paper)
        markdown.parent.mkdir(exist_ok=True)
        markdown.write_text(f"# {paper.title}\n\nBody.\n", encoding="utf-8")
        figures = expected_figures(root, paper)
        figures.mkdir()
        (figures / "figure-1.webp").write_bytes(b"webp")
    expected_markdown(root, BLOCKED).with_suffix(".fixme.txt").write_text(
        "blocked\n", encoding="utf-8"
    )
    attempts = [FailureAttempt(occurred_at=NOW, error="timeout")]
    save_state(
        root / ".papers-state.yml",
        PipelineState(
            failures={DROPPED.identifier: attempts, KEPT.identifier: attempts}
        ),
    )
    (root / "README.md").write_text(README, encoding="utf-8")
    write_index(root, [KEPT, DROPPED, BLOCKED])
    write_title_index(root, [KEPT, DROPPED, BLOCKED])


def test_remove_deletes_the_papers_files_and_their_older_copies(
    tmp_path: Path,
) -> None:
    """Rows, files, older copies, failures and index entries all go."""
    write_corpus(tmp_path)

    changed = remove_papers(tmp_path, [DROPPED.identifier, BLOCKED.identifier])

    assert read_inventory(tmp_path / "papers.csv") == [KEPT]
    for paper in (DROPPED, OLDER_COPY, BLOCKED):
        markdown = expected_markdown(tmp_path, paper)
        assert not markdown.exists()
        assert not markdown.with_suffix(".fixme.txt").exists()
        assert not expected_figures(tmp_path, paper).exists()
    for paper in (KEPT, BLOCKED_LOOKALIKE):
        assert expected_markdown(tmp_path, paper).exists()
        assert (expected_figures(tmp_path, paper) / "figure-1.webp").exists()
    assert set(load_state(tmp_path / ".papers-state.yml").failures) == {KEPT.identifier}
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "The 1 most recent of 1 papers." in readme
    assert "Dropped" not in readme
    assert "Blocked" not in readme
    # 2023 held only the dropped paper, so its title index file goes too.
    assert not (tmp_path / "index" / "2023.md").exists()
    assert "Blocked" not in (tmp_path / "index" / "2024.md").read_text()
    assert sorted(changed) == [
        tmp_path / "README.md",
        tmp_path / "index" / "2024.md",
        tmp_path / "index" / "README.md",
    ]


def test_remove_keeps_files_of_a_remaining_row_at_the_versionless_identifier(
    tmp_path: Path,
) -> None:
    """A versionless copy that is a row of its own stays with that row."""
    write_corpus(tmp_path)
    write_inventory(tmp_path / "papers.csv", [KEPT, DROPPED, OLDER_COPY])
    marker = expected_markdown(tmp_path, OLDER_COPY).with_suffix(".fixme.txt")
    marker.write_text("blocked\n", encoding="utf-8")
    attempts = [FailureAttempt(occurred_at=NOW, error="timeout")]
    save_state(
        tmp_path / ".papers-state.yml",
        PipelineState(failures={OLDER_COPY.identifier: attempts}),
    )

    remove_papers(tmp_path, [DROPPED.identifier])

    assert read_inventory(tmp_path / "papers.csv") == [OLDER_COPY, KEPT]
    assert not expected_markdown(tmp_path, DROPPED).exists()
    assert expected_markdown(tmp_path, OLDER_COPY).exists()
    assert marker.exists()
    assert (expected_figures(tmp_path, OLDER_COPY) / "figure-1.webp").exists()
    assert set(load_state(tmp_path / ".papers-state.yml").failures) == {
        OLDER_COPY.identifier
    }


def test_remove_with_an_unknown_identifier_changes_nothing(tmp_path: Path) -> None:
    """One unknown identifier stops the removal before any file changes."""
    write_corpus(tmp_path)
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    with pytest.raises(PipelineError, match=r"^not in papers.csv: arxiv:9999.99999$"):
        remove_papers(tmp_path, [DROPPED.identifier, "arxiv:9999.99999"])

    assert {
        path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()
    } == before


def test_remove_command_reports_an_unknown_identifier(tmp_path: Path) -> None:
    """The command exits 2 with the error and leaves the inventory alone."""
    write_corpus(tmp_path)

    result = subprocess.run(
        [sys.executable, "-m", "papers_pipeline.cli", "remove", "arxiv:9999.99999"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert (result.returncode, result.stderr) == (
        2,
        "error: not in papers.csv: arxiv:9999.99999\n",
    )
    assert read_inventory(tmp_path / "papers.csv") == [DROPPED, KEPT, BLOCKED]
