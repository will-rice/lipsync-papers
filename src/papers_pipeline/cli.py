"""Command-line entrypoint for the papers pipeline."""

import argparse
import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Sequence

from papers_pipeline.adapters import build_adapters
from papers_pipeline.adapters.arxiv import ArxivAdapter
from papers_pipeline.config import PipelineConfig, load_config
from papers_pipeline.convert import (
    CommandRunner,
    DownloadingMaterializer,
    requeue_outdated_conversions,
)
from papers_pipeline.errors import ConfigError, InfrastructureError, PipelineError
from papers_pipeline.formatting import format_changed, shard_paths
from papers_pipeline.front_matter import write_front_matter
from papers_pipeline.indexing import title_index_paths, write_index, write_title_index
from papers_pipeline.inventory import read_inventory, write_inventory
from papers_pipeline.git import GitRepository
from papers_pipeline.http import Deadline, RequestClient
from papers_pipeline.normalize import deduplicate, normalize
from papers_pipeline.pipeline import (
    Dependencies,
    PipelinePaths,
    has_more_work,
    remove_papers,
    run_nightly,
)
from papers_pipeline.state import load_state
from papers_pipeline.preflight import ToolLookup, validate_required_tools
from papers_pipeline.topics import build_topic_gate


def app(
    argv: Sequence[str] | None = None,
    *,
    tool_lookup: ToolLookup = shutil.which,
) -> int:
    """Run the pipeline CLI."""

    parser = argparse.ArgumentParser(prog="papers-pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate")
    validate.add_argument("--config", type=Path, default=Path("papers.yml"))
    validate.add_argument("--config-only", action="store_true")
    nightly = subparsers.add_parser("nightly")
    nightly.add_argument("--config", type=Path, default=Path("papers.yml"))
    nightly.add_argument("--publish", action="store_true")
    format_corpus = subparsers.add_parser("format-corpus")
    format_corpus.add_argument("--shard-index", type=int, required=True)
    format_corpus.add_argument("--shard-count", type=int, required=True)
    subparsers.add_parser("front-matter")
    subparsers.add_parser("requeue-outdated")
    add = subparsers.add_parser("add")
    add.add_argument("arxiv_ids", nargs="+")
    add.add_argument("--config", type=Path, default=Path("papers.yml"))
    remove = subparsers.add_parser("remove")
    remove.add_argument("identifiers", nargs="+")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "validate":
        try:
            config = load_config(args.config, os.environ)
        except ConfigError as error:
            print(f"error: fix {args.config}: {error}", file=sys.stderr)
            return 2
        try:
            if not args.config_only:
                validate_required_tools(config, tool_lookup)
        except InfrastructureError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        print(f"valid: {args.config}")
    elif args.command == "nightly":
        try:
            config = load_config(args.config, os.environ)
        except ConfigError as error:
            print(f"error: fix {args.config}: {error}", file=sys.stderr)
            return 2
        root = args.config.resolve().parent
        summary_path = (
            Path(os.environ["GITHUB_STEP_SUMMARY"])
            if "GITHUB_STEP_SUMMARY" in os.environ
            else None
        )
        dependencies = Dependencies(
            environ=os.environ,
            adapters=build_adapters(config, os.environ),
            client_factory=lambda deadline: RequestClient(config.fetch, deadline),
            materializer=DownloadingMaterializer(),
            runner=CommandRunner(),
            git=GitRepository(root),
            now=lambda: datetime.now(timezone.utc),
            monotonic=time.monotonic,
            tool_lookup=tool_lookup,
            publish=GitRepository(root).publish if args.publish else None,
        )
        state_path = root / ".papers-state.yml"
        state_before = load_state(state_path)
        summary = asyncio.run(
            run_nightly(
                PipelinePaths(
                    root=root,
                    config=args.config,
                    state=state_path,
                    inventory=root / "papers.csv",
                    summary=summary_path,
                ),
                dependencies,
            )
        )
        # The nightly workflow dispatches the next run while this is true.
        if "GITHUB_OUTPUT" in os.environ:
            more_work = has_more_work(
                config, state_before, load_state(state_path), summary
            )
            with Path(os.environ["GITHUB_OUTPUT"]).open(
                "a", encoding="utf-8"
            ) as output:
                output.write(f"more_work={str(more_work).lower()}\n")
        # The step summary is visible only on the run's page, so log it too.
        print(summary.to_markdown())
        if summary.stalled_sources:
            print(
                "error: unreachable for over a lookback period: "
                f"{', '.join(summary.stalled_sources)}",
                file=sys.stderr,
            )
            return 1
    elif args.command == "format-corpus":
        root = Path.cwd()
        selected = shard_paths(
            sorted((root / "papers").glob("*.md")),
            args.shard_index,
            args.shard_count,
        )
        asyncio.run(format_changed(selected, CommandRunner()))
    elif args.command == "front-matter":
        root = Path.cwd()
        changed = write_front_matter(root, read_inventory(root / "papers.csv"))
        asyncio.run(format_changed(changed, CommandRunner()))
        print(f"front matter updated: {len(changed)} papers")
    elif args.command == "requeue-outdated":
        root = Path.cwd()
        removed = requeue_outdated_conversions(
            root, read_inventory(root / "papers.csv")
        )
        print(f"requeued for conversion: {len(removed)} papers")
    elif args.command == "add":
        try:
            config = load_config(args.config, os.environ)
        except ConfigError as error:
            print(f"error: fix {args.config}: {error}", file=sys.stderr)
            return 2
        return asyncio.run(
            add_arxiv_papers(
                args.config.resolve().parent,
                config,
                args.arxiv_ids,
                RequestClient(
                    config.fetch, Deadline.start(config.fetch.total_deadline_seconds)
                ),
                CommandRunner(),
            )
        )
    elif args.command == "remove":
        try:
            changed = remove_papers(Path.cwd(), args.identifiers)
        except PipelineError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        asyncio.run(format_changed(changed, CommandRunner()))
        print(f"removed: {len(set(args.identifiers))} papers")
    return 0


async def add_arxiv_papers(
    root: Path,
    config: PipelineConfig,
    arxiv_ids: Sequence[str],
    client: RequestClient,
    runner: CommandRunner,
) -> int:
    """Add arXiv papers by ID through the topic gate, as a nightly run adds them.

    Returns 1 when any ID was not found or the gate rejected its paper, else 0.
    """
    async with client:
        records, errors = await ArxivAdapter().fetch_ids(arxiv_ids, client)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    gate = build_topic_gate(config.topic)
    papers = [normalize(record) for record in records]
    accepted = []
    for paper in papers:
        decision = gate(paper)
        if decision.accepted:
            accepted.append(paper)
        else:
            print(f"rejected {paper.identifier}: {decision.reason}", file=sys.stderr)
    inventory_path = root / "papers.csv"
    previous_inventory = read_inventory(inventory_path)
    inventory = deduplicate(accepted, inventory=previous_inventory)
    if inventory != previous_inventory:
        write_inventory(inventory_path, inventory)
        write_index(root, inventory)
        write_title_index(root, inventory)
        await format_changed(
            [root / "README.md", *title_index_paths(root, inventory)], runner
        )
    print(
        f"papers.csv: {len(previous_inventory)} -> {len(inventory)} papers"
        f" ({len(accepted)} accepted)"
    )
    return 1 if errors or len(accepted) < len(papers) else 0


if __name__ == "__main__":
    raise SystemExit(app())
