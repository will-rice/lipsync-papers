import re
import shutil
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, time
from pathlib import Path

from papers_pipeline.adapters.base import Adapter
from papers_pipeline.batching import (
    expected_figures,
    expected_markdown,
    infer_backlog,
    select_batch,
)
from papers_pipeline.config import PipelineConfig, load_config
from papers_pipeline.convert import (
    CommandRunner,
    InputMaterializer,
    convert_batch,
)
from papers_pipeline.errors import InfrastructureError, PipelineError
from papers_pipeline.fetch import FetchResult, fetch_all
from papers_pipeline.formatting import format_changed
from papers_pipeline.git import GitOperations
from papers_pipeline.http import Deadline, RequestClient
from papers_pipeline.indexing import (
    TITLE_INDEX_DIRECTORY,
    title_index_paths,
    write_index,
    write_title_index,
)
from papers_pipeline.inventory import read_inventory, write_inventory
from papers_pipeline.models import Paper, PipelineState
from papers_pipeline.normalize import deduplicate, normalize
from papers_pipeline.preflight import ToolLookup, validate_required_tools
from papers_pipeline.state import load_state, save_state
from papers_pipeline.summary import RunSummary, SourceCounts, write_actions_summary
from papers_pipeline.topics import TopicDecision, build_topic_gate


@dataclass(frozen=True)
class PipelinePaths:
    root: Path
    config: Path
    state: Path
    inventory: Path
    summary: Path | None


@dataclass(frozen=True)
class Dependencies:
    environ: Mapping[str, str]
    adapters: Mapping[str, Adapter]
    client_factory: Callable[[Deadline], RequestClient]
    runner: CommandRunner
    git: GitOperations
    now: Callable[[], datetime]
    monotonic: Callable[[], float]
    materializer: InputMaterializer | None = None
    tool_lookup: ToolLookup | None = None
    # Pushes the commits made so far; called after every batch when set.
    publish: Callable[[], bool] | None = None


@contextmanager
def report_infrastructure_failure(
    paths: PipelinePaths,
    summary: RunSummary,
) -> Generator[None]:
    try:
        yield
    except InfrastructureError as error:
        summary.events.append(f"infrastructure failure: {error}")
        write_actions_summary(paths.summary, summary)
        raise


@contextmanager
def _timed(
    summary: RunSummary,
    stage: str,
    monotonic: Callable[[], float],
) -> Generator[None]:
    started = monotonic()
    try:
        yield
    finally:
        elapsed = max(0.0, monotonic() - started)
        summary.timings[stage] = summary.timings.get(stage, 0.0) + elapsed


async def run_nightly(
    paths: PipelinePaths,
    dependencies: Dependencies,
) -> RunSummary:
    config = load_config(paths.config, dependencies.environ)
    validate_required_tools(config, dependencies.tool_lookup or shutil.which)
    initial_state = load_state(paths.state)
    gate = build_topic_gate(config.topic)
    summary = RunSummary()
    run_started = dependencies.monotonic()

    with report_infrastructure_failure(paths, summary):
        dependencies.git.assert_clean(_managed_paths(paths))

        with _timed(summary, "fetch", dependencies.monotonic):
            fetched = await fetch_all(
                config,
                initial_state,
                dependencies.adapters,
                dependencies.client_factory,
                dependencies.now(),
            )

        with _timed(summary, "normalize_gate_deduplicate", dependencies.monotonic):
            normalized = [normalize(record) for record in fetched.records]
            accepted = [paper for paper in normalized if gate(paper).accepted]
            previous_inventory = read_inventory(paths.inventory)
            inventory = deduplicate(accepted, inventory=previous_inventory)
            _record_source_results(
                summary,
                fetched=fetched,
                accepted=accepted,
                config_gate=gate,
                dependencies=dependencies,
            )
            summary.inventory = len(inventory)

        state = fetched.state
        inventory_changed = inventory != previous_inventory
        state_changed = state != initial_state
        with _timed(summary, "persist_inventory", dependencies.monotonic):
            inventory_paths = [paths.inventory, paths.state]
            inventory_before = _snapshot_files(inventory_paths)
            try:
                if inventory_changed:
                    write_inventory(paths.inventory, inventory)
                if state_changed:
                    save_state(paths.state, state)
                if inventory_changed or state_changed:
                    dependencies.git.commit(
                        inventory_paths,
                        "chore: update paper inventory",
                    )
            except BaseException:
                _rollback_files(
                    inventory_before,
                    inventory_paths,
                    dependencies.git,
                )
                raise

        attempted: set[str] = set()
        # Papers the fast pass found to need docling; converted once no
        # untried paper is left, so PDFs, which convert one at a time, never hold
        # up papers that pandoc converts in seconds.
        needs_pdf: set[str] = set()
        batch_number = 0
        # Only batches that converted or failed a paper count toward the
        # budget: a batch of papers deferred by a rate-limited host, or set
        # aside for docling, costs nothing, and counting it would let such
        # papers starve every other pending paper. Each paper is tried at most
        # once per pass, so the loop still ends.
        working_batches = 0
        backlog = infer_backlog(inventory, paths.root)
        summary.generated = len(backlog.generated)
        summary.pending = len(backlog.pending)
        while (
            backlog.pending and working_batches < config.conversion.max_batches_per_run
        ):
            if (
                dependencies.monotonic() - run_started
                >= config.conversion.deadline_seconds
            ):
                summary.events.append(
                    f"conversion deadline reached after {batch_number} batches"
                )
                break
            untried = tuple(
                paper for paper in backlog.pending if paper.identifier not in attempted
            )
            batch = select_batch(
                untried
                or tuple(
                    paper for paper in backlog.pending if paper.identifier in needs_pdf
                ),
                config.conversion,
            )
            if not batch.papers:
                break

            batch_number += 1
            attempted.update(paper.identifier for paper in batch.papers)
            needs_pdf.difference_update(paper.identifier for paper in batch.papers)
            summary.attempted = len(attempted)
            state_before_batch = state
            index_path = paths.root / "README.md"
            title_paths = title_index_paths(paths.root, inventory)
            batch_paths = [
                index_path,
                *title_paths,
                paths.state,
                *(
                    path
                    for paper in batch.papers
                    for path in (
                        expected_markdown(paths.root, paper),
                        expected_markdown(paths.root, paper).with_suffix(".fixme.txt"),
                    )
                ),
            ]
            batch_before = _snapshot_files(batch_paths)
            # Pending papers have no figures yet, so rolling back a batch means
            # removing the figure directories it created.
            batch_figures = [
                expected_figures(paths.root, paper) for paper in batch.papers
            ]
            figures_before = {path for path in batch_figures if path.exists()}
            try:
                with _timed(summary, "conversion", dependencies.monotonic):
                    converted = await convert_batch(
                        batch,
                        paths.root,
                        state,
                        config.concurrency,
                        dependencies.runner,
                        dependencies.materializer,
                        dependencies.now(),
                        timeout_seconds=config.conversion.timeout_seconds,
                        # The deadline also bounds a running batch: one batch
                        # of slow PDFs could otherwise outlast the job timeout,
                        # which discards every unpushed batch commit.
                        time_budget_seconds=config.conversion.deadline_seconds
                        - (dependencies.monotonic() - run_started),
                        allow_pdf=not untried,
                    )
                needs_pdf.update(paper.identifier for paper in converted.needs_pdf)
                state = converted.state
                summary.succeeded += len(converted.succeeded)
                summary.failed += len(converted.failed)
                summary.deferred += len(converted.deferred)
                if len(converted.deferred) + len(converted.needs_pdf) < len(
                    batch.papers
                ):
                    working_batches += 1
                summary.promoted_to_fixme += len(converted.promoted)
                summary.fixme_paths.extend(str(path) for path in converted.promoted)
                summary.events.extend(
                    (
                        f"conversion failure: {item.paper.identifier}: "
                        f"{item.error or 'unknown error'}"
                    )
                    for item in converted.failed
                )
                summary.events.extend(
                    f"conversion deferred: {item.paper.identifier}: {item.error}"
                    for item in converted.deferred
                )
                summary.events.extend(
                    f"conversion deadline interrupted: {paper.identifier}"
                    for paper in converted.interrupted
                )

                index_before = _file_content(index_path)
                with _timed(summary, "index", dependencies.monotonic):
                    index = write_index(paths.root, inventory)
                    write_title_index(paths.root, inventory)
                changed_paths = [
                    item.output
                    for item in converted.succeeded
                    if item.output is not None
                ]
                if _file_content(index) != index_before:
                    changed_paths.append(index)
                changed_paths.extend(
                    path
                    for path in title_paths
                    if _file_content(path) != batch_before[path]
                )

                with _timed(summary, "format", dependencies.monotonic):
                    await format_changed(changed_paths, dependencies.runner)

                commit_paths = [
                    *changed_paths,
                    *converted.promoted,
                    *(
                        expected_figures(paths.root, item.paper)
                        for item in converted.succeeded
                    ),
                ]
                with _timed(summary, "persist_batch", dependencies.monotonic):
                    if state != state_before_batch:
                        save_state(paths.state, state)
                        commit_paths.append(paths.state)
                    if commit_paths:
                        dependencies.git.commit(
                            commit_paths,
                            f"chore: convert paper batch {batch_number}",
                        )
                        if (
                            dependencies.publish is not None
                            and not dependencies.publish()
                        ):
                            summary.events.append(
                                f"publish failed after batch {batch_number}; "
                                "a later push includes it"
                            )
            except BaseException:
                for path in batch_figures:
                    if path not in figures_before:
                        shutil.rmtree(path, ignore_errors=True)
                _rollback_files(
                    batch_before, [*batch_paths, *batch_figures], dependencies.git
                )
                raise
            backlog = infer_backlog(inventory, paths.root)
            summary.generated = len(backlog.generated)
            summary.pending = len(backlog.pending)

        if summary.pending:
            summary.events.append(
                f"continuation required: {summary.pending} papers remain pending"
            )

    write_actions_summary(paths.summary, summary)
    return summary


def has_more_work(
    config: PipelineConfig,
    before: PipelineState,
    after: PipelineState,
    summary: RunSummary,
) -> bool:
    """Whether another run right away would make progress.

    Work remains while any backfill has not reached its start date or papers
    are pending. Another run is only worth it if this one moved: its backfill
    advanced or it converted papers. A run stalled by an unavailable source or
    a stuck backlog ends the chain; the schedule retries later.
    """
    progressed = after.backfill != before.backfill or summary.succeeded > 0
    return progressed and (summary.pending > 0 or _backfill_incomplete(config, after))


def remove_papers(root: Path, identifiers: Sequence[str]) -> list[Path]:
    """Remove papers from the inventory and delete everything stored for them.

    Each paper loses its row, markdown, figures, fixme marker and conversion
    failures, and so does a copy converted under its versionless arXiv
    identifier before its row learned the version, unless that identifier is
    itself a remaining row. The README index and the
    title index are regenerated as the nightly run does.

    Args:
        root: Repository root.
        identifiers: Inventory identifiers of the papers to remove.

    Returns:
        Index files whose content changed, to be formatted.

    Raises:
        PipelineError: An identifier is not in the inventory; nothing changes.
    """
    inventory_path = root / "papers.csv"
    inventory = read_inventory(inventory_path)
    state_path = root / ".papers-state.yml"
    state = load_state(state_path)
    unknown = sorted(set(identifiers) - {paper.identifier for paper in inventory})
    if unknown:
        raise PipelineError(f"not in papers.csv: {', '.join(unknown)}")
    removed = [paper for paper in inventory if paper.identifier in identifiers]
    remaining = [paper for paper in inventory if paper.identifier not in identifiers]

    readme = root / "README.md"
    title_paths = title_index_paths(root, remaining)
    before = _snapshot_files([readme, *title_paths])
    write_index(root, remaining)
    write_title_index(root, remaining)
    # A year left without papers keeps no title index file.
    for path in set(title_index_paths(root, inventory)) - set(title_paths):
        path.unlink(missing_ok=True)
    write_inventory(inventory_path, remaining)

    copies = [
        paper.model_copy(update={"identifier": re.sub(r"v\d+$", "", paper.identifier)})
        for paper in removed
        if paper.identifier.startswith("arxiv:")
    ]
    # A copy's identifier can still be a row of its own; its files stay.
    kept = {paper.identifier for paper in remaining}
    protected = {
        path
        for paper in remaining
        for path in (
            expected_markdown(root, paper),
            expected_markdown(root, paper).with_suffix(".fixme.txt"),
            expected_figures(root, paper),
        )
    }
    for paper in [*removed, *copies]:
        markdown = expected_markdown(root, paper)
        for path in (markdown, markdown.with_suffix(".fixme.txt")):
            if path not in protected:
                path.unlink(missing_ok=True)
        figures = expected_figures(root, paper)
        if figures not in protected and figures.exists():
            shutil.rmtree(figures)

    deleted = {paper.identifier for paper in [*removed, *copies]} - kept
    failures = {
        identifier: attempts
        for identifier, attempts in state.failures.items()
        if identifier not in deleted
    }
    if failures != state.failures:
        save_state(state_path, state.model_copy(update={"failures": failures}))

    return [path for path, content in before.items() if _file_content(path) != content]


def _backfill_incomplete(config: PipelineConfig, state: PipelineState) -> bool:
    for adapter in config.adapters:
        if not adapter.enabled or adapter.backfill_start is None:
            continue
        progress = state.backfill.get(adapter.name)
        limit = datetime.combine(adapter.backfill_start, time.min, tzinfo=UTC)
        if (
            progress is None
            or progress.continuation is not None
            or progress.covered_from > limit
        ):
            return True
    return False


def _record_source_results(
    summary: RunSummary,
    *,
    fetched: FetchResult,
    accepted: list[Paper],
    config_gate: Callable[[Paper], TopicDecision],
    dependencies: Dependencies,
) -> None:
    source_counts: list[SourceCounts] = []
    selected_new = deduplicate(accepted)
    retained_keys = {(paper.identifier, paper.source) for paper in selected_new}
    for item in fetched.stats:
        adapter = dependencies.adapters[item.source]
        source_records = [
            record
            for record in fetched.records
            if record.source in adapter.record_sources
        ]
        source_normalized = [normalize(record) for record in source_records]
        source_accepted = [
            paper for paper in source_normalized if config_gate(paper).accepted
        ]
        retained = sum(
            (paper.identifier, paper.source) in retained_keys
            for paper in source_accepted
        )
        source_counts.append(
            SourceCounts(
                source=item.source,
                fetched=item.fetched,
                accepted=len(source_accepted),
                deduplicated=len(source_accepted) - retained,
                rejected=item.rejected + len(source_normalized) - len(source_accepted),
                capped=item.capped,
                complete=item.complete,
            )
        )
        if item.rejected:
            summary.events.append(
                f"{item.source}: {item.rejected} permanent record failures"
            )
    summary.sources = tuple(source_counts)
    summary.events.extend(fetched.events)
    summary.stalled_sources = fetched.stalled


def _file_content(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _managed_paths(paths: PipelinePaths) -> list[Path]:
    return [
        paths.inventory,
        paths.state,
        paths.root / "README.md",
        paths.root / TITLE_INDEX_DIRECTORY,
        paths.root / "papers",
    ]


def _snapshot_files(paths: Sequence[Path]) -> dict[Path, bytes | None]:
    return {path: _file_content(path) for path in paths}


def _rollback_files(
    before: Mapping[Path, bytes | None],
    transaction_paths: Sequence[Path],
    git: GitOperations,
) -> None:
    rollback_error: OSError | None = None
    for path, content in before.items():
        try:
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_name(f"{path.name}.rollback")
                temporary.write_bytes(content)
                temporary.replace(path)
        except OSError as error:
            rollback_error = rollback_error or error
    git.clear_staging(transaction_paths)
    if rollback_error is not None:
        raise InfrastructureError("pipeline file rollback failed") from rollback_error
