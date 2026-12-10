"""Tests for adding arXiv papers by ID with ``papers-pipeline add``."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from conftest import FixtureTransport

from papers_pipeline.cli import add_arxiv_papers
from papers_pipeline.config import (
    AdapterConfig,
    ConcurrencyConfig,
    ConversionConfig,
    FetchConfig,
    PipelineConfig,
    RepositoryConfig,
    TopicConfig,
)
from papers_pipeline.convert import CommandRunner
from papers_pipeline.http import Deadline, RequestClient
from papers_pipeline.inventory import read_inventory

FETCH = FetchConfig(
    request_timeout_seconds=5, retries=0, backoff_seconds=0, total_deadline_seconds=60
)
README = b"# Papers\n\n<!-- papers-index:start -->\n<!-- papers-index:end -->\n"
SPEECH_ENHANCEMENT = TopicConfig(
    include_any=["speech enhancement", "dereverberation"],
    categories=["eess.AS", "cs.SD"],
)


class RecordingRunner(CommandRunner):
    """Stands in for the prettier process and records each command."""

    def __init__(self) -> None:
        """Start with no recorded commands."""
        super().__init__()
        self.calls: list[list[str]] = []

    async def run(
        self, argv: Sequence[str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        """Record the command and report success."""
        self.calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")


def config(topic: TopicConfig) -> PipelineConfig:
    """Build a pipeline config with the given topic gate."""
    return PipelineConfig(
        repository=RepositoryConfig(
            name="Example Papers", slug="example-papers", description="Example topic"
        ),
        adapters=[
            AdapterConfig(
                name="arxiv",
                lookback_days=30,
                page_size=10,
                max_pages=1,
                max_results=10,
                filters={"search_query": "all:*"},
            )
        ],
        topic=topic,
        fetch=FETCH,
        conversion=ConversionConfig(
            max_batches_per_run=1,
            max_papers=1,
            max_cost=10,
            html_cost=1,
            latex_cost=1,
            pdf_cost=1,
        ),
        concurrency=ConcurrencyConfig(html=1, latex=1, pdf=1),
    )


def client(fixture_transport: FixtureTransport, arxiv_id: str) -> RequestClient:
    """Build a client that replays the recorded arXiv answer for one ID."""
    return RequestClient(
        FETCH,
        Deadline.start(FETCH.total_deadline_seconds),
        transport=fixture_transport(
            {
                "https://export.arxiv.org/api/query"
                f"?id_list={arxiv_id}&max_results=1": {
                    "fixture": f"adapters/arxiv/id-{arxiv_id}.xml"
                }
            }
        ),
    )


@pytest.mark.asyncio
async def test_add_fetches_a_paper_by_id_and_indexes_it(
    tmp_path: Path, fixture_transport: FixtureTransport
) -> None:
    """A paper submitted before every window is added and indexed by its ID."""
    # 2610.35144 was submitted on 2026-10-26; its abstract says
    # "speech-enhancement", which the gate matches.
    (tmp_path / "README.md").write_bytes(README)
    runner = RecordingRunner()

    exit_code = await add_arxiv_papers(
        tmp_path,
        config(SPEECH_ENHANCEMENT),
        ["2610.35144"],
        client(fixture_transport, "2610.35144"),
        runner,
    )

    assert exit_code == 0
    [paper] = read_inventory(tmp_path / "papers.csv")
    assert paper.identifier == "arxiv:2610.35144v1"
    assert "arxiv:2610.35144v1" in (tmp_path / "README.md").read_text("utf-8")
    assert "Folded FPGA Speech Enhancer" in (tmp_path / "index" / "2026.md").read_text(
        "utf-8"
    )
    assert runner.calls == [
        [
            "prettier",
            "--write",
            str(tmp_path / "README.md"),
            str(tmp_path / "index" / "2026.md"),
            str(tmp_path / "index" / "README.md"),
        ]
    ]


@pytest.mark.asyncio
async def test_add_reports_a_paper_the_gate_rejects_and_leaves_it_out(
    tmp_path: Path,
    fixture_transport: FixtureTransport,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A paper outside the topic is reported and nothing is written."""
    (tmp_path / "README.md").write_bytes(README)
    runner = RecordingRunner()

    exit_code = await add_arxiv_papers(
        tmp_path,
        config(TopicConfig(include_any=["dereverberation"])),
        ["2610.35144"],
        client(fixture_transport, "2610.35144"),
        runner,
    )

    assert exit_code == 1
    assert "rejected arxiv:2610.35144v1: missing included term" in (
        capsys.readouterr().err
    )
    assert not (tmp_path / "papers.csv").exists()
    assert (tmp_path / "README.md").read_bytes() == README
    assert runner.calls == []


@pytest.mark.asyncio
async def test_add_reports_an_id_arxiv_does_not_return(
    tmp_path: Path,
    fixture_transport: FixtureTransport,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An ID arXiv has no record for is reported, not silently skipped."""
    (tmp_path / "README.md").write_bytes(README)

    exit_code = await add_arxiv_papers(
        tmp_path,
        config(SPEECH_ENHANCEMENT),
        ["2610.99999"],
        client(fixture_transport, "2610.99999"),
        RecordingRunner(),
    )

    assert exit_code == 1
    assert "arxiv record not found: 2610.99999" in capsys.readouterr().err
    assert not (tmp_path / "papers.csv").exists()
