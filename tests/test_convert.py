import asyncio
import base64
import http.server
import io
import itertools
import os
import struct
import subprocess
import sys
import threading
import time
import zlib
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

import pypandoc
import pytest
from PIL import Image, ImageDraw, ImageFont

from papers_pipeline import convert
from papers_pipeline.adapters.arxiv import ArxivAdapter
from papers_pipeline.adapters.base import FetchWindow
from papers_pipeline.batching import (
    Batch,
    expected_figures,
    expected_markdown,
    infer_backlog,
)
from papers_pipeline.config import AdapterConfig, ConcurrencyConfig
from papers_pipeline.convert import (
    CommandRunner,
    DownloadingMaterializer,
    convert_batch,
    has_real_body,
    is_cleaner_conversion,
    localize_inline_figures,
    localize_pdf_figures,
    requeue_outdated_conversions,
    write_figure,
)
from papers_pipeline.errors import (
    ConverterCrashError,
    InfrastructureError,
    PaperError,
    RateLimitedError,
)
from papers_pipeline.front_matter import with_front_matter
from papers_pipeline.http import RequestClient
from papers_pipeline.models import FailureAttempt, InputFormat, Paper, PipelineState
from papers_pipeline.remote import (
    HttpResponse,
    PinnedHttpConnector,
    RemoteDownloader,
)

NOW = datetime(2026, 9, 23, 2, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "conversion"
CONCURRENCY = ConcurrencyConfig(html=2, latex=1, pdf=1)


def paper(identifier: str, *, input_format: InputFormat) -> Paper:
    source = identifier.split(":", 1)[0]
    extension = {"html": "html", "latex": "tex", "pdf": "pdf"}[input_format]
    return Paper(
        identifier=identifier,
        title=f"{identifier} title",
        abstract=f"{identifier} abstract",
        authors=("A. Author",),
        published=datetime(2024, 1, 2, tzinfo=UTC),
        url=f"https://example.test/{identifier}",
        source=source,
        input_format=input_format,
        input_url=f"https://example.test/inputs/{identifier.replace(':', '-')}.{extension}",
        categories=("cs.CL",),
    )


def fixture_for(paper: Paper) -> Path:
    name = {"html": "sample.html", "latex": "sample.tex", "pdf": "sample.pdf"}[
        paper.input_format
    ]
    return FIXTURES / name


class FakeMaterializer:
    def __init__(
        self,
        *,
        fixtures: Mapping[str, Path],
        behaviors: Mapping[str, str] | None = None,
        downloads: Mapping[str, bytes] | None = None,
        remote: DownloadingMaterializer | None = None,
    ) -> None:
        self.fixtures = dict(fixtures)
        self.behaviors = dict(behaviors or {})
        self.downloads = dict(downloads or {})
        self.remote = remote
        self.materialized_urls: dict[Path, str] = {}

    async def download(self, url: str) -> bytes:
        if self.remote is not None:
            return await self.remote.download(url)
        if url not in self.downloads:
            raise PaperError(f"conversion input HTTP 404: {url}")
        return self.downloads[url]

    async def materialize(self, paper: Paper, root: Path) -> Path:
        behavior = self.behaviors.get(paper.input_url, "success")
        if behavior == "infra_error":
            raise InfrastructureError(
                f"conversion input request failed: {paper.input_url}"
            )
        if behavior == "disk_error":
            raise InfrastructureError(
                f"conversion input cache write failed: {paper.input_url}"
            )
        if behavior == "paper_error":
            raise PaperError(f"conversion input HTTP 404: {paper.input_url}")

        source = self.fixtures[paper.input_url]
        local_path = (
            root
            / "inputs"
            / f"{paper.identifier.replace(':', '-').replace('/', '-')}{source.suffix}"
        )
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(source.read_bytes())
        self.materialized_urls[local_path] = paper.input_url
        return local_path

    def lookup(self, local_path: Path) -> str:
        return self.materialized_urls[local_path]


class TrackingRunner(CommandRunner):
    def __init__(
        self,
        *,
        materializer: FakeMaterializer,
        behaviors: Mapping[str, str] | None = None,
        delay: float = 0.01,
        delays: Mapping[str, float] | None = None,
    ) -> None:
        self.materializer = materializer
        self.behaviors = dict(behaviors or {})
        self.delay = delay
        self.delays = dict(delays or {})
        self.timeouts: list[float] = []
        self.inputs: list[bytes] = []
        self.active = {"html": 0, "latex": 0, "pdf": 0}
        self.maximum_active = {"html": 0, "latex": 0, "pdf": 0}

    async def run(
        self, argv: Sequence[str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        self.timeouts.append(timeout)
        kind = _kind_for(argv)
        # docling takes its input after the "convert" subcommand.
        input_path = Path(argv[2] if argv[0] == "docling" else argv[1])
        assert input_path.is_absolute()
        assert "://" not in argv[1]
        original_url = self.materializer.lookup(input_path)
        self.inputs.append(input_path.read_bytes())
        behavior = self.behaviors.get(original_url, "success")
        self.active[kind] += 1
        self.maximum_active[kind] = max(self.maximum_active[kind], self.active[kind])
        try:
            await asyncio.sleep(self.delays.get(original_url, self.delay))
            if behavior == "paper_error":
                raise PaperError("converter exited 1")
            if behavior == "infra_error":
                raise InfrastructureError("missing conversion tool: pandoc")
            if behavior == "unexpected":
                raise RuntimeError("boom")
            if behavior != "no_output":
                _write_converter_output(argv, input_path)
            return subprocess.CompletedProcess(
                args=list(argv), returncode=0, stdout="", stderr=""
            )
        finally:
            self.active[kind] -= 1


@pytest.fixture
def state() -> PipelineState:
    return PipelineState()


@pytest.fixture
def materializer() -> FakeMaterializer:
    papers = (
        paper("arxiv:1", input_format="html"),
        paper("arxiv:2", input_format="html"),
        paper("arxiv:3", input_format="html"),
        paper("ss:2", input_format="pdf"),
        paper("ss:4", input_format="latex"),
        paper("ss:5", input_format="latex"),
        paper("arxiv:2401.00001", input_format="pdf"),
    )
    return FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in papers}
    )


@pytest.mark.asyncio
async def test_command_runner_returns_completed_process() -> None:
    result = await CommandRunner().run(
        [sys.executable, "-c", "print('ok')"],
        timeout=5,
    )

    assert result.stdout.strip() == "ok"
    assert result.returncode == 0


@pytest.mark.asyncio
async def test_command_runner_maps_missing_tool_to_infrastructure_error() -> None:
    with pytest.raises(
        InfrastructureError,
        match="missing conversion tool: __missing_pandoc__",
    ):
        await CommandRunner().run(["__missing_pandoc__", "input.html"], timeout=5)


@pytest.mark.asyncio
async def test_command_runner_timeout_terminates_child_and_preserves_output(
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "timeout.pid"
    output_file = tmp_path / "timeout.ready"
    child = _sleeping_child_script(pid_file, output_file)
    task = asyncio.create_task(
        CommandRunner().run([sys.executable, "-c", child], timeout=0.1)
    )
    # The task's first step spawns the child and has not yet armed the timeout.
    # Blocking the event loop holds the timeout back until the child is ready.
    await asyncio.sleep(0)
    _block_until_exists(output_file)

    # One document outrunning the converter fails that paper, not the run.
    with pytest.raises(PaperError, match="conversion timed out after 0s:") as exc_info:
        await task

    pid = int(pid_file.read_text(encoding="utf-8").strip())
    await _assert_process_gone(pid)
    timeout_error = exc_info.value.__cause__
    assert isinstance(timeout_error, subprocess.TimeoutExpired)
    assert isinstance(timeout_error.output, str)
    assert isinstance(timeout_error.stderr, str)
    assert timeout_error.output == "ready\n"
    assert timeout_error.stderr == "waiting\n"


@pytest.mark.asyncio
async def test_command_runner_fails_paper_that_exceeds_memory_limit(
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "memory.pid"
    # Writing every byte makes the pages resident, so they count toward RSS.
    child = (
        "from pathlib import Path; "
        "import os, time; "
        # Write then rename, so a reader never finds the file before the pid.
        f"Path({str(pid_file)!r} + '.tmp').write_text(str(os.getpid()), encoding='utf-8'); "
        f"os.replace({str(pid_file)!r} + '.tmp', {str(pid_file)!r}); "
        "data = b'x' * (512 * 1024 * 1024); "
        "time.sleep(30)"
    )

    # A document the converter cannot fit in memory fails that paper; left
    # alone it exhausts the runner, which then dies without recording anything.
    with pytest.raises(PaperError, match="exceeded the 256 MiB memory limit"):
        await CommandRunner(memory_limit_bytes=256 * 1024 * 1024).run(
            [sys.executable, "-c", child], timeout=20
        )

    await _assert_process_gone(int((await _wait_for_file(pid_file)).strip()))


@pytest.mark.asyncio
async def test_command_runner_cancellation_terminates_child(
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "cancel.pid"
    child = _sleeping_child_script(pid_file)
    task = asyncio.create_task(
        CommandRunner().run([sys.executable, "-c", child], timeout=5)
    )

    pid = int((await _wait_for_file(pid_file)).strip())
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    await _assert_process_gone(pid)


def _background_child_script(pid_file: Path, leader: str) -> str:
    """Shell that leaves a TERM-ignoring child holding the pipes, then runs leader."""
    return (
        "trap '' TERM; sleep 30 & "
        f"echo $! > {pid_file}.tmp; mv {pid_file}.tmp {pid_file}; {leader}"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("leader", "memory_limit", "timeout", "expected"),
    [
        ("sleep 30", 1024**3, 1.0, "timed out"),
        ("sleep 30", 1, 20.0, "memory limit"),
    ],
    ids=["timeout", "memory"],
)
async def test_command_runner_failure_kills_descendants_holding_pipes(
    tmp_path: Path, leader: str, memory_limit: int, timeout: float, expected: str
) -> None:
    pid_file = tmp_path / "descendant.pid"
    argv = ["sh", "-c", _background_child_script(pid_file, leader)]

    async with asyncio.timeout(15):
        with pytest.raises(PaperError, match=expected):
            await CommandRunner(memory_limit_bytes=memory_limit).run(argv, timeout)

    await _assert_process_gone(int((await _wait_for_file(pid_file)).strip()))


@pytest.mark.asyncio
async def test_command_runner_cancellation_kills_descendants_holding_pipes(
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "descendant.pid"
    argv = ["sh", "-c", _background_child_script(pid_file, "sleep 30")]
    task = asyncio.create_task(CommandRunner().run(argv, timeout=20))
    pid = int((await _wait_for_file(pid_file)).strip())

    task.cancel()
    async with asyncio.timeout(15):
        with pytest.raises(asyncio.CancelledError):
            await task

    await _assert_process_gone(pid)


@pytest.mark.asyncio
async def test_command_runner_success_does_not_wait_for_background_descendant(
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "descendant.pid"
    argv = ["sh", "-c", _background_child_script(pid_file, "echo done")]

    async with asyncio.timeout(15):
        result = await CommandRunner().run(argv, timeout=25)

    assert result.stdout == "done\n"
    await _assert_process_gone(int((await _wait_for_file(pid_file)).strip()))


@pytest.mark.asyncio
async def test_command_runner_isolates_recognized_corrupt_document_failure() -> None:
    with pytest.raises(PaperError, match="corrupt input document") as exc_info:
        await CommandRunner().run(
            [
                sys.executable,
                "-c",
                (
                    "import sys; "
                    "print('partial output'); "
                    "print('corrupt input document', file=sys.stderr); "
                    "raise SystemExit(1)"
                ),
            ],
            timeout=5,
        )

    process_error = exc_info.value.__cause__
    assert isinstance(process_error, subprocess.CalledProcessError)
    assert isinstance(process_error.output, str)
    assert isinstance(process_error.stderr, str)
    assert process_error.output == "partial output\n"
    assert process_error.stderr == "corrupt input document\n"


@pytest.mark.asyncio
@pytest.mark.parametrize("returncode", [-15, 137, 143])
async def test_command_runner_reports_termination_exits_as_crashes(
    returncode: int,
) -> None:
    if returncode < 0:
        script = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    else:
        script = f"raise SystemExit({returncode})"

    with pytest.raises(ConverterCrashError, match="converter crashed"):
        await CommandRunner().run([sys.executable, "-c", script], timeout=5)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("message", "stream"),
    [
        ("CUDA out of memory", "stdout"),
        ("No space left on device", "stderr"),
        ("failed to initialize model", "stderr"),
        ("error loading model weights", "stderr"),
        ("cache directory is not writable", "stderr"),
        ("PyTorch shared library could not be loaded", "stderr"),
        ("libcudnn.so: cannot open shared object file", "stderr"),
    ],
)
async def test_command_runner_leaves_environment_messages_to_the_probe(
    message: str,
    stream: str,
) -> None:
    destination = "" if stream == "stdout" else ", file=sys.stderr"
    script = f"import sys; print({message!r}{destination}); raise SystemExit(1)"

    with pytest.raises(ConverterCrashError, match="converter crashed"):
        await CommandRunner().run([sys.executable, "-c", script], timeout=5)


@pytest.mark.asyncio
async def test_command_runner_reports_unknown_exit_as_crash_with_bounded_output() -> (
    None
):
    script = "import sys; print('#' * 5000 + 'end', file=sys.stderr); sys.exit(1)"

    with pytest.raises(ConverterCrashError, match=r"end$") as exc_info:
        await CommandRunner().run([sys.executable, "-c", script], timeout=5)
    assert str(exc_info.value).count("#") == 1997


@pytest.mark.asyncio
async def test_command_runner_keeps_unrunnable_tool_exit_as_infrastructure() -> None:
    with pytest.raises(InfrastructureError) as exc_info:
        await CommandRunner().run(
            [sys.executable, "-c", "raise SystemExit(127)"], timeout=5
        )
    assert not isinstance(exc_info.value, ConverterCrashError)


@pytest.mark.asyncio
async def test_downloading_materializer_materializes_remote_input_to_local_file(
    tmp_path: Path,
) -> None:
    target = paper("arxiv:1", input_format="html")

    async def downloader(url: str, timeout: float) -> bytes:
        assert url == target.input_url
        assert timeout == 900
        return b"<html><body>offline</body></html>"

    result = await DownloadingMaterializer(downloader=downloader).materialize(
        target, tmp_path
    )

    assert result.read_text(encoding="utf-8") == "<html><body>offline</body></html>"
    assert result.is_absolute()
    assert result.parent == tmp_path / "inputs"


@pytest.mark.asyncio
async def test_arxiv_adapter_pdf_url_downloads_without_redirect(
    arxiv_client: RequestClient,
    arxiv_config: AdapterConfig,
) -> None:
    page = await ArxivAdapter().fetch(
        FetchWindow(
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 1, 8, tzinfo=UTC),
        ),
        None,
        arxiv_client,
        arxiv_config,
    )
    adapter_url = page.records[0].input_url

    successful = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)),
        connector=FakeConnector(HttpResponse(status_code=200, content=b"%PDF fixture")),
    )
    redirected = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)),
        connector=FakeConnector(HttpResponse(status_code=302, content=b"")),
    )

    assert await successful.download(adapter_url, 1) == b"%PDF fixture"
    with pytest.raises(PaperError, match="redirect without location"):
        await redirected.download(f"{adapter_url}.pdf", 1)


@pytest.mark.asyncio
async def test_downloading_materializer_maps_disk_errors_to_infrastructure_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = paper("arxiv:1", input_format="html")

    async def downloader(url: str, timeout: float) -> bytes:
        return b"fixture"

    def broken_write(self: Path, data: bytes, *args: object, **kwargs: object) -> int:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", broken_write)

    with pytest.raises(
        InfrastructureError,
        match=f"conversion input cache write failed: {target.input_url}",
    ):
        await DownloadingMaterializer(downloader=downloader).materialize(
            target, tmp_path
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [400, 401, 403, 404, 410, 422])
async def test_permanent_download_http_errors_are_paper_errors(
    status_code: int,
) -> None:
    downloader = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)),
        connector=FakeConnector(HttpResponse(status_code=status_code, content=b"")),
    )

    with pytest.raises(PaperError, match=f"HTTP {status_code}"):
        await downloader.download("https://example.test/missing.pdf", 1)


@pytest.mark.asyncio
async def test_http_429_is_rate_limited() -> None:
    downloader = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)),
        connector=FakeConnector(HttpResponse(status_code=429, content=b"")),
    )

    with pytest.raises(RateLimitedError, match="HTTP 429"):
        await downloader.download("https://example.test/busy.pdf", 1)


@pytest.mark.asyncio
async def test_rate_limited_paper_is_deferred_without_a_strike(tmp_path: Path) -> None:
    limited = paper("doi:limited", input_format="html")
    successful = paper("doi:success", input_format="html")
    earlier = [FailureAttempt(occurred_at=NOW.replace(day=22), error="HTTP 404")]
    successful_materializer = FakeMaterializer(
        fixtures={successful.input_url: fixture_for(successful)}
    )

    class LimitedMaterializer:
        async def download(self, url: str) -> bytes:
            return await successful_materializer.download(url)

        async def materialize(self, paper: Paper, root: Path) -> Path:
            if paper == limited:
                raise RateLimitedError(
                    f"conversion input HTTP 429: {paper.input_url}",
                    url=paper.input_url,
                )
            return await successful_materializer.materialize(paper, root)

    result = await convert_batch(
        Batch(papers=(successful, limited), estimated_cost=2),
        tmp_path,
        PipelineState(failures={limited.identifier: earlier}),
        CONCURRENCY,
        TrackingRunner(materializer=successful_materializer),
        LimitedMaterializer(),
        NOW,
    )

    assert [item.paper for item in result.succeeded] == [successful]
    assert result.failed == ()
    assert [item.paper for item in result.deferred] == [limited]
    assert result.state.failures == {limited.identifier: earlier}
    assert infer_backlog([limited], tmp_path).pending == (limited,)


@pytest.mark.asyncio
async def test_papers_that_need_docling_wait_when_pdfs_are_not_allowed(
    tmp_path: Path,
) -> None:
    fast = paper("doi:fast", input_format="html")
    slow = paper("doi:slow", input_format="pdf")
    earlier = [FailureAttempt(occurred_at=NOW.replace(day=22), error="HTTP 404")]
    materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in (fast, slow)}
    )
    runner = TrackingRunner(materializer=materializer)

    result = await convert_batch(
        Batch(papers=(fast, slow), estimated_cost=11),
        tmp_path,
        PipelineState(failures={slow.identifier: earlier}),
        CONCURRENCY,
        runner,
        materializer,
        NOW,
        allow_pdf=False,
    )

    assert [item.paper for item in result.succeeded] == [fast]
    assert result.needs_pdf == (slow,)
    assert result.failed == ()
    # The PDF is neither downloaded nor converted, and its history is kept.
    assert runner.maximum_active["pdf"] == 0
    assert result.state.failures == {slow.identifier: earlier}
    assert infer_backlog([fast, slow], tmp_path).pending == (slow,)


@pytest.mark.asyncio
async def test_time_budget_interrupts_running_conversions_without_a_strike(
    tmp_path: Path,
) -> None:
    fast = paper("doi:fast", input_format="html")
    slow = paper("doi:slow", input_format="html")
    materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in (fast, slow)}
    )
    runner = TrackingRunner(materializer=materializer, delays={slow.input_url: 60})

    result = await convert_batch(
        Batch(papers=(fast, slow), estimated_cost=2),
        tmp_path,
        PipelineState(),
        CONCURRENCY,
        runner,
        materializer,
        NOW,
        time_budget_seconds=0.5,
    )

    assert [item.paper for item in result.succeeded] == [fast]
    assert result.interrupted == (slow,)
    assert result.failed == ()
    assert result.state.failures == {}
    assert runner.active["html"] == 0
    assert infer_backlog([fast, slow], tmp_path).pending == (slow,)


@pytest.mark.asyncio
async def test_materializer_stops_contacting_a_host_after_http_429(
    tmp_path: Path,
) -> None:
    requested: list[str] = []

    async def downloader(url: str, timeout: float) -> bytes:
        requested.append(url)
        if urlsplit(url).hostname == "busy.test":
            raise RateLimitedError(f"conversion input HTTP 429: {url}", url=url)
        return b"<html></html>"

    materializer = DownloadingMaterializer(downloader=downloader)
    for url in ("https://busy.test/1", "https://busy.test/2"):
        with pytest.raises(RateLimitedError):
            await materializer.download(url)
    await materializer.download("https://calm.test/1")

    assert requested == ["https://busy.test/1", "https://calm.test/1"]


@pytest.mark.asyncio
async def test_materializer_paces_listed_hosts() -> None:
    loop = asyncio.get_running_loop()
    started: dict[str, float] = {}

    async def downloader(url: str, timeout: float) -> bytes:
        started[url] = loop.time()
        return b"<html></html>"

    materializer = DownloadingMaterializer(
        downloader=downloader, min_interval_seconds={"slow.test": 0.2}
    )
    await asyncio.gather(
        *(
            materializer.download(url)
            for url in (
                "https://slow.test/1",
                "https://slow.test/2",
                "https://fast.test/1",
            )
        )
    )

    assert started["https://slow.test/2"] - started["https://slow.test/1"] >= 0.2
    assert started["https://fast.test/1"] - started["https://slow.test/1"] < 0.2


@pytest.mark.asyncio
async def test_materializer_retries_a_rate_limited_host_from_the_refused_hop() -> None:
    connector = FakeConnector(
        HttpResponse(status_code=302, content=b"", location="/paper.v1.pdf"),
        HttpResponse(status_code=429, content=b""),
        HttpResponse(status_code=429, content=b""),
        HttpResponse(status_code=200, content=b"%PDF-1.7"),
    )
    downloader = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)), connector=connector
    )
    materializer = DownloadingMaterializer(
        downloader=downloader.download,
        min_interval_seconds={"busy.test": 0.05},
        rate_limit_attempts={"busy.test": 3},
    )

    payload = await materializer.download("https://busy.test/paper.pdf")

    assert payload == b"%PDF-1.7"
    assert [call["target"] for call in connector.calls] == [
        "/paper.pdf",
        "/paper.v1.pdf",
        "/paper.v1.pdf",
        "/paper.v1.pdf",
    ]


@pytest.mark.asyncio
async def test_materializer_skips_a_host_after_its_rate_limit_attempts() -> None:
    loop = asyncio.get_running_loop()
    started: list[float] = []

    async def downloader(url: str, timeout: float) -> bytes:
        started.append(loop.time())
        raise RateLimitedError(f"conversion input HTTP 429: {url}", url=url)

    materializer = DownloadingMaterializer(
        downloader=downloader,
        min_interval_seconds={"busy.test": 0.05},
        rate_limit_attempts={"busy.test": 3},
    )
    with pytest.raises(RateLimitedError, match="HTTP 429"):
        await materializer.download("https://busy.test/1")
    with pytest.raises(RateLimitedError, match="rate-limited this run"):
        await materializer.download("https://busy.test/2")

    assert len(started) == 3
    assert all(
        later - earlier >= 0.05 for earlier, later in itertools.pairwise(started)
    )


class FakeResolver:
    def __init__(
        self,
        addresses: tuple[str, ...] = ("203.0.113.8",),
        error: OSError | None = None,
    ) -> None:
        self.addresses = addresses
        self.error = error
        self.calls: list[tuple[str, int]] = []

    async def resolve(self, host: str, port: int) -> tuple[str, ...]:
        self.calls.append((host, port))
        if self.error is not None:
            raise self.error
        return self.addresses


class FakeConnector:
    """Return responses in order, repeating the last one."""

    def __init__(
        self,
        *responses: HttpResponse,
        error: OSError | None = None,
    ) -> None:
        self.responses = responses or (HttpResponse(status_code=200, content=b"paper"),)
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def get(self, **kwargs: object) -> HttpResponse:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.responses[min(len(self.calls), len(self.responses)) - 1]


class _LoopbackConnector:
    """Run the real HTTP connector against a local server, whatever was resolved."""

    def __init__(self, port: int) -> None:
        self.port = port

    async def get(
        self,
        *,
        scheme: str,
        address: str,
        port: int,
        target: str,
        host_header: str,
        tls_server_name: str | None,
        timeout: float,
    ) -> HttpResponse:
        return await PinnedHttpConnector().get(
            scheme="http",
            address="127.0.0.1",
            port=self.port,
            target=target,
            host_header=host_header,
            tls_server_name=None,
            timeout=timeout,
        )


class _NonAsciiUrlHandler(http.server.BaseHTTPRequestHandler):
    requested: ClassVar[list[str]] = []

    def do_GET(self) -> None:
        self.requested.append(self.path)
        if self.path == "/redirect":
            self.send_response(302)
            # A raw UTF-8 Location, which http.client decodes as Latin-1.
            self.send_header("Location", "/caf%C3%A9/ü.pdf".encode().decode("latin-1"))
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", "4")
        self.end_headers()
        self.wfile.write(b"%PDF")

    def log_message(self, format: str, *args: object) -> None:
        """Keep request logs out of the test output."""


@pytest.mark.asyncio
async def test_remote_downloader_percent_encodes_non_ascii_urls() -> None:
    _NonAsciiUrlHandler.requested.clear()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _NonAsciiUrlHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        downloader = RemoteDownloader(
            resolver=FakeResolver(("93.184.216.34",)),
            connector=_LoopbackConnector(server.server_address[1]),
        )
        direct = await downloader.download(
            "https://public.example/caf%C3%A9/é.pdf?title=ñ&x=%20", 5
        )
        redirected = await downloader.download("https://public.example/redirect", 5)
        with pytest.raises(PaperError, match="network failure"):
            await downloader.download("https://例え.example/paper.pdf", 5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    assert direct == redirected == b"%PDF"
    assert _NonAsciiUrlHandler.requested == [
        "/caf%C3%A9/%C3%A9.pdf?title=%C3%B1&x=%20",
        "/redirect",
        "/caf%C3%A9/%C3%BC.pdf",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "ftp://public.example/paper.pdf",
        "https://user:password@public.example/paper.pdf",
        "https://localhost/paper.pdf",
        "https://api.localhost/paper.pdf",
        "http://127.0.0.1/paper.pdf",
        "http://10.0.0.1/paper.pdf",
        "http://[::1]/paper.pdf",
        "http://[fc00::1]/paper.pdf",
    ],
)
async def test_remote_downloader_rejects_unsafe_urls_before_connect(url: str) -> None:
    resolver = FakeResolver()
    connector = FakeConnector()

    with pytest.raises(PaperError):
        await RemoteDownloader(resolver=resolver, connector=connector).download(url, 1)

    assert resolver.calls == []
    assert connector.calls == []


@pytest.mark.asyncio
async def test_remote_downloader_rejects_private_or_mixed_dns_results() -> None:
    for addresses in [
        ("10.0.0.1",),
        ("203.0.113.8", "192.168.1.2"),
        ("2001:4860:4860::8888", "::1"),
    ]:
        connector = FakeConnector()
        with pytest.raises(PaperError, match="non-public address"):
            await RemoteDownloader(
                resolver=FakeResolver(addresses), connector=connector
            ).download("https://papers.example/paper.pdf", 1)
        assert connector.calls == []


@pytest.mark.asyncio
async def test_remote_downloader_pins_public_address_and_preserves_origin() -> None:
    resolver = FakeResolver(("2001:4860:4860::8888", "8.8.8.8"))
    connector = FakeConnector()

    payload = await RemoteDownloader(resolver=resolver, connector=connector).download(
        "https://papers.example:8443/path/paper.pdf?download=1", 12
    )

    assert payload == b"paper"
    assert connector.calls == [
        {
            "scheme": "https",
            "address": "8.8.8.8",
            "port": 8443,
            "target": "/path/paper.pdf?download=1",
            "host_header": "papers.example:8443",
            "tls_server_name": "papers.example",
            "timeout": 12,
        }
    ]


@pytest.mark.asyncio
async def test_remote_downloader_follows_redirects_revalidating_each_hop() -> None:
    resolver = FakeResolver(("8.8.8.8",))
    connector = FakeConnector(
        HttpResponse(302, b"", location="https://publisher.example/paper"),
        HttpResponse(301, b"", location="/paper.html"),
        HttpResponse(200, b"paper"),
    )

    payload = await RemoteDownloader(resolver=resolver, connector=connector).download(
        "https://doi.org/10.1000/FIXTURE", 1
    )

    assert payload == b"paper"
    assert resolver.calls == [
        ("doi.org", 443),
        ("publisher.example", 443),
        ("publisher.example", 443),
    ]
    assert [call["target"] for call in connector.calls] == [
        "/10.1000/FIXTURE",
        "/paper",
        "/paper.html",
    ]


@pytest.mark.asyncio
async def test_remote_downloader_rejects_redirect_to_private_address() -> None:
    connector = FakeConnector(
        HttpResponse(302, b"", location="http://10.0.0.1/paper.pdf")
    )

    with pytest.raises(PaperError, match="non-public address"):
        await RemoteDownloader(
            resolver=FakeResolver(("8.8.8.8",)), connector=connector
        ).download("https://doi.org/10.1000/FIXTURE", 1)

    assert len(connector.calls) == 1


@pytest.mark.asyncio
async def test_remote_downloader_bounds_redirect_chains() -> None:
    connector = FakeConnector(
        HttpResponse(302, b"", location="https://doi.org/10.1000/FIXTURE")
    )

    with pytest.raises(PaperError, match="exceeded 5 redirects"):
        await RemoteDownloader(
            resolver=FakeResolver(("8.8.8.8",)), connector=connector
        ).download("https://doi.org/10.1000/FIXTURE", 1)

    assert len(connector.calls) == 6


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.1.1",
        "224.0.0.1",
        "240.0.0.1",
        "0.0.0.0",
        "::1",
        "fc00::1",
        "fe80::1",
        "ff02::1",
        "100::1",
        "::",
    ],
)
async def test_remote_downloader_rejects_every_non_public_address_class(
    address: str,
) -> None:
    connector = FakeConnector()

    with pytest.raises(PaperError, match="non-public address"):
        await RemoteDownloader(
            resolver=FakeResolver((address,)),
            connector=connector,
        ).download("https://papers.example/paper.pdf", 1)

    assert connector.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [OSError("DNS failed"), OSError("socket failed")])
async def test_remote_downloader_maps_resolution_and_socket_errors_to_paper_errors(
    failure: OSError,
) -> None:
    if "DNS" in str(failure):
        downloader = RemoteDownloader(
            resolver=FakeResolver(error=failure), connector=FakeConnector()
        )
    else:
        downloader = RemoteDownloader(
            resolver=FakeResolver(("8.8.8.8",)),
            connector=FakeConnector(error=failure),
        )

    with pytest.raises(PaperError):
        await downloader.download("https://papers.example/paper.pdf", 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [408, 500, 503])
async def test_unavailable_input_host_fails_only_its_paper(
    tmp_path: Path, status_code: int
) -> None:
    unavailable = paper("arxiv:unavailable", input_format="html")
    successful = paper("arxiv:success", input_format="html")
    remote = RemoteDownloader(
        resolver=FakeResolver(("8.8.8.8",)),
        connector=FakeConnector(HttpResponse(status_code=status_code, content=b"")),
    )
    successful_materializer = FakeMaterializer(
        fixtures={successful.input_url: fixture_for(successful)}
    )

    class MixedMaterializer:
        async def download(self, url: str) -> bytes:
            return await successful_materializer.download(url)

        async def materialize(self, paper: Paper, root: Path) -> Path:
            if paper == unavailable:
                await remote.download(paper.input_url, 1)
                raise AssertionError(f"HTTP {status_code} download returned")
            return await successful_materializer.materialize(paper, root)

    result = await convert_batch(
        Batch(papers=(successful, unavailable), estimated_cost=2),
        tmp_path,
        PipelineState(),
        CONCURRENCY,
        TrackingRunner(materializer=successful_materializer),
        MixedMaterializer(),
        NOW,
    )

    assert [item.paper for item in result.succeeded] == [successful]
    assert [item.paper for item in result.failed] == [unavailable]
    assert f"HTTP {status_code}" in (result.failed[0].error or "")


@pytest.mark.asyncio
async def test_invalid_per_paper_input_url_is_a_paper_error(tmp_path: Path) -> None:
    target = paper("arxiv:invalid", input_format="pdf").model_copy(
        update={"input_url": "ftp://example.test/paper.pdf"}
    )

    with pytest.raises(PaperError, match="unsupported conversion input URL"):
        await DownloadingMaterializer().materialize(target, tmp_path)


@pytest.mark.asyncio
async def test_permanent_download_failure_does_not_cancel_batch_peer(
    tmp_path: Path,
) -> None:
    missing = paper("arxiv:missing", input_format="html")
    valid = paper("arxiv:valid", input_format="html")
    batch = Batch(papers=(missing, valid), estimated_cost=2)
    fake_materializer = FakeMaterializer(
        fixtures={valid.input_url: fixture_for(valid)},
        behaviors={missing.input_url: "paper_error"},
    )

    result = await convert_batch(
        batch,
        tmp_path,
        PipelineState(),
        CONCURRENCY,
        TrackingRunner(materializer=fake_materializer),
        fake_materializer,
        NOW,
    )

    assert [item.paper.identifier for item in result.failed] == [missing.identifier]
    assert [item.paper.identifier for item in result.succeeded] == [valid.identifier]
    assert missing.identifier in result.state.failures


@pytest.mark.asyncio
async def test_third_permanent_download_failure_writes_fixme(tmp_path: Path) -> None:
    target = paper("arxiv:missing", input_format="html")
    attempts = [
        FailureAttempt(occurred_at=NOW.replace(day=21), error="HTTP 404"),
        FailureAttempt(occurred_at=NOW.replace(day=22), error="HTTP 404"),
    ]
    fake_materializer = FakeMaterializer(
        fixtures={},
        behaviors={target.input_url: "paper_error"},
    )

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        PipelineState(failures={target.identifier: attempts}),
        CONCURRENCY,
        TrackingRunner(materializer=fake_materializer),
        fake_materializer,
        NOW,
    )

    marker = expected_markdown(tmp_path, target).with_suffix(".fixme.txt")
    assert marker in result.promoted
    assert target.identifier not in result.state.failures


@pytest.mark.asyncio
async def test_html_and_latex_concurrency_are_bounded_independently(
    tmp_path: Path, state: PipelineState
) -> None:
    batch = Batch(
        papers=(
            paper("arxiv:1", input_format="html"),
            paper("arxiv:2", input_format="html"),
            paper("arxiv:3", input_format="html"),
            paper("ss:4", input_format="latex"),
            paper("ss:5", input_format="latex"),
        ),
        estimated_cost=5,
    )
    fake_materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in batch.papers}
    )
    runner = TrackingRunner(materializer=fake_materializer)

    await convert_batch(
        batch, tmp_path, state, CONCURRENCY, runner, fake_materializer, NOW
    )

    assert runner.maximum_active == {"html": 2, "latex": 1, "pdf": 0}
    assert runner.timeouts == [900] * 5


@pytest.mark.asyncio
async def test_convert_batch_uses_configured_timeout(
    tmp_path: Path, state: PipelineState
) -> None:
    target = paper("arxiv:1", input_format="html")
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )
    runner = TrackingRunner(materializer=fake_materializer)

    await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
        timeout_seconds=1800,
    )

    assert runner.timeouts == [1800]


@pytest.mark.asyncio
async def test_pdf_concurrency_never_exceeds_one(
    tmp_path: Path, state: PipelineState
) -> None:
    batch = Batch(
        papers=(
            paper("arxiv:1", input_format="pdf"),
            paper("arxiv:2", input_format="pdf"),
            paper("arxiv:3", input_format="pdf"),
        ),
        estimated_cost=3,
    )
    fake_materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in batch.papers}
    )
    runner = TrackingRunner(materializer=fake_materializer)

    await convert_batch(
        batch, tmp_path, state, CONCURRENCY, runner, fake_materializer, NOW
    )

    assert runner.maximum_active["pdf"] == 1


@pytest.mark.asyncio
async def test_pdf_runtime_config_must_equal_one(
    tmp_path: Path, state: PipelineState
) -> None:
    batch = Batch(papers=(paper("arxiv:1", input_format="pdf"),), estimated_cost=1)
    fake_materializer = FakeMaterializer(
        fixtures={batch.papers[0].input_url: fixture_for(batch.papers[0])}
    )
    runner = TrackingRunner(materializer=fake_materializer)

    with pytest.raises(InfrastructureError, match="PDF concurrency must equal 1"):
        await convert_batch(
            batch,
            tmp_path,
            state,
            ConcurrencyConfig.model_construct(html=1, latex=1, pdf=2),
            runner,
            fake_materializer,
            NOW,
        )


@pytest.mark.asyncio
async def test_paper_failure_does_not_cancel_successful_peer(
    tmp_path: Path, state: PipelineState
) -> None:
    batch = Batch(
        papers=(
            paper("arxiv:1", input_format="html"),
            paper("ss:2", input_format="pdf"),
        ),
        estimated_cost=2,
    )
    fake_materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in batch.papers}
    )
    runner = TrackingRunner(
        materializer=fake_materializer,
        behaviors={batch.papers[1].input_url: "paper_error"},
    )

    result = await convert_batch(
        batch,
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    assert [item.paper.identifier for item in result.succeeded] == ["arxiv:1"]
    assert [item.paper.identifier for item in result.failed] == ["ss:2"]
    assert result.promoted == ()
    assert expected_markdown(tmp_path, batch.papers[0]).exists()


@pytest.mark.asyncio
async def test_failures_accumulate_consecutively_until_success_clears_history(
    tmp_path: Path,
) -> None:
    target = paper("ss:2", input_format="pdf")
    batch = Batch(papers=(target,), estimated_cost=1)
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )
    first = await convert_batch(
        batch,
        tmp_path,
        PipelineState(),
        CONCURRENCY,
        TrackingRunner(
            materializer=fake_materializer,
            behaviors={target.input_url: "paper_error"},
        ),
        fake_materializer,
        NOW,
    )
    second = await convert_batch(
        batch,
        tmp_path,
        first.state,
        CONCURRENCY,
        TrackingRunner(
            materializer=fake_materializer,
            behaviors={target.input_url: "paper_error"},
        ),
        fake_materializer,
        NOW.replace(day=24),
    )
    third = await convert_batch(
        batch,
        tmp_path,
        second.state,
        CONCURRENCY,
        TrackingRunner(materializer=fake_materializer),
        fake_materializer,
        NOW.replace(day=25),
    )

    assert [attempt.error for attempt in first.state.failures[target.identifier]] == [
        "converter exited 1"
    ]
    assert [attempt.error for attempt in second.state.failures[target.identifier]] == [
        "converter exited 1",
        "converter exited 1",
    ]
    assert third.state.failures == {}


@pytest.mark.asyncio
async def test_third_failure_writes_fixme_atomically_and_clears_counter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = paper("arxiv:2401.00001", input_format="pdf")
    batch = Batch(papers=(target,), estimated_cost=1)
    prior_state = PipelineState(
        failures={
            target.identifier: [
                FailureAttempt(
                    occurred_at=NOW.replace(day=21), error="converter exited 1"
                ),
                FailureAttempt(
                    occurred_at=NOW.replace(day=22), error="converter exited 1"
                ),
            ]
        }
    )
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )
    marker = expected_markdown(tmp_path, target).with_suffix(".fixme.txt")
    observed_temp_paths: list[Path] = []
    original_replace = Path.replace

    def spy_replace(self: Path, target_path: Path) -> Path:
        observed_temp_paths.append(self)
        assert target_path == marker
        assert self.exists()
        assert self.read_text(encoding="utf-8") == (
            "paper: arxiv:2401.00001\n"
            "latest_error: converter exited 1\n"
            "attempt: 2026-09-21T02:00:00+00:00 converter exited 1\n"
            "attempt: 2026-09-22T02:00:00+00:00 converter exited 1\n"
            "attempt: 2026-09-23T02:00:00+00:00 converter exited 1\n"
        )
        return original_replace(self, target_path)

    monkeypatch.setattr(Path, "replace", spy_replace)

    result = await convert_batch(
        batch,
        tmp_path,
        prior_state,
        CONCURRENCY,
        TrackingRunner(
            materializer=fake_materializer,
            behaviors={target.input_url: "paper_error"},
        ),
        fake_materializer,
        NOW,
    )

    assert marker.read_text(encoding="utf-8").count("attempt:") == 3
    assert result.promoted == (marker,)
    assert result.state.failures == {}
    assert observed_temp_paths == [marker.with_name(f"{marker.name}.tmp")]


@pytest.mark.asyncio
async def test_converter_must_materialize_output(
    tmp_path: Path, state: PipelineState
) -> None:
    target = paper("arxiv:1", input_format="html")
    batch = Batch(papers=(target,), estimated_cost=1)
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )

    with pytest.raises(
        InfrastructureError,
        match="converter reported success without output: arxiv:1",
    ):
        await convert_batch(
            batch,
            tmp_path,
            state,
            CONCURRENCY,
            TrackingRunner(
                materializer=fake_materializer,
                behaviors={target.input_url: "no_output"},
            ),
            fake_materializer,
            NOW,
        )


@pytest.mark.asyncio
async def test_docling_output_is_moved_from_its_output_directory(
    tmp_path: Path, state: PipelineState
) -> None:
    target = paper("ss:2", input_format="pdf")
    batch = Batch(papers=(target,), estimated_cost=1)
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )

    result = await convert_batch(
        batch,
        tmp_path,
        state,
        CONCURRENCY,
        TrackingRunner(materializer=fake_materializer),
        fake_materializer,
        NOW,
    )

    output = expected_markdown(tmp_path, target)
    assert result.succeeded[0].output == output
    assert output.read_text(encoding="utf-8") == with_front_matter(
        target, "# converted .pdf\n\nBody text.\n"
    )
    assert not any((tmp_path / ".convert-batch").glob("**/*.md"))


@pytest.mark.asyncio
async def test_infrastructure_failure_cleans_successful_outputs_and_leaves_backlog_pending(
    tmp_path: Path,
) -> None:
    successful = paper("arxiv:1", input_format="html")
    aborted = paper("ss:2", input_format="pdf")
    batch = Batch(papers=(successful, aborted), estimated_cost=2)
    state = PipelineState(
        failures={
            successful.identifier: [
                FailureAttempt(
                    occurred_at=NOW.replace(day=21), error="converter exited 1"
                ),
                FailureAttempt(
                    occurred_at=NOW.replace(day=22), error="converter exited 1"
                ),
            ]
        }
    )
    initial_state = state.model_copy(deep=True)
    fake_materializer = FakeMaterializer(
        fixtures={item.input_url: fixture_for(item) for item in batch.papers}
    )
    runner = TrackingRunner(
        materializer=fake_materializer,
        behaviors={aborted.input_url: "infra_error"},
        delays={successful.input_url: 0.0, aborted.input_url: 0.02},
    )

    with pytest.raises(InfrastructureError, match="missing conversion tool: pandoc"):
        await convert_batch(
            batch,
            tmp_path,
            state,
            CONCURRENCY,
            runner,
            fake_materializer,
            NOW,
        )

    assert not expected_markdown(tmp_path, successful).exists()
    assert (
        not expected_markdown(tmp_path, successful).with_suffix(".fixme.txt").exists()
    )
    assert infer_backlog(batch.papers, tmp_path).pending == batch.papers
    assert state == initial_state
    assert not (tmp_path / ".convert-batch").exists()


@pytest.mark.asyncio
async def test_unexpected_task_failure_is_wrapped_as_infrastructure_error(
    tmp_path: Path, state: PipelineState
) -> None:
    target = paper("arxiv:1", input_format="html")
    batch = Batch(papers=(target,), estimated_cost=1)
    fake_materializer = FakeMaterializer(
        fixtures={target.input_url: fixture_for(target)}
    )

    with pytest.raises(
        InfrastructureError,
        match="unexpected converter task failure",
    ):
        await convert_batch(
            batch,
            tmp_path,
            state,
            CONCURRENCY,
            TrackingRunner(
                materializer=fake_materializer,
                behaviors={target.input_url: "unexpected"},
            ),
            fake_materializer,
            NOW,
        )


_CRASH_CONVERTER = """
import os, signal, sys, time
from pathlib import Path

broken, tool, *args = sys.argv[1:]
if tool in broken.split(","):
    raise SystemExit(1)
source = args[1] if tool == "docling" else args[0]
if "crash" in Path(source).name and "garbled" not in Path(source).name:
    os.kill(os.getpid(), signal.SIGSEGV)
if "slow" in Path(source).name:
    time.sleep(60)
if "badhtml" in Path(source).name and source.endswith(".html"):
    os.kill(os.getpid(), signal.SIGSEGV)
if "corrupthtml" in Path(source).name and source.endswith(".html"):
    print("corrupt input document", file=sys.stderr)
    raise SystemExit(1)
if "oom" in Path(source).name:
    print("CUDA out of memory", file=sys.stderr)
    raise SystemExit(1)
if tool == "docling":
    output = Path(args[args.index("--output") + 1]) / f"{Path(source).stem}.md"
else:
    output = Path(next(a for a in args if a.startswith("--output=")).split("=", 1)[1])
body = "## Abstract\\n" if "stubhtml" in Path(source).name and source.endswith(".html") else "# converted\\n\\nBody text.\\n"
if "garbled" in Path(source).name and tool == "docling":
    if "--pdf-backend" not in args:
        body = "# converted\\n\\nBody \\ufffd\\ufffd text.\\n"
    elif "crash" in Path(source).name:
        os.kill(os.getpid(), signal.SIGSEGV)
    elif "empty" in Path(source).name:
        body = ""
    elif "truncated" in Path(source).name:
        body = "# converted\\n\\nBody\\n"
output.write_text(body, encoding="utf-8")
"""


class CrashingConverterRunner(CommandRunner):
    """Run each conversion as a real child process that can really crash."""

    def __init__(self, script: Path, broken: Sequence[str] = ()) -> None:
        super().__init__()
        script.write_text(_CRASH_CONVERTER, encoding="utf-8")
        self.prefix = [sys.executable, str(script), ",".join(broken)]

    async def run(
        self, argv: Sequence[str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        return await super().run([*self.prefix, *argv], timeout)


async def _convert_with_crashes(
    root: Path,
    papers: Sequence[Paper],
    state: PipelineState | None = None,
    broken: Sequence[str] = (),
    time_budget_seconds: float | None = None,
) -> convert.ConversionResult:
    workspace = root / "work"
    workspace.mkdir(exist_ok=True)
    return await convert_batch(
        Batch(papers=tuple(papers), estimated_cost=len(papers)),
        workspace,
        state or PipelineState(),
        CONCURRENCY,
        CrashingConverterRunner(root / "converter.py", broken),
        FakeMaterializer(
            fixtures={item.input_url: fixture_for(item) for item in papers}
        ),
        NOW,
        time_budget_seconds=time_budget_seconds,
    )


@pytest.mark.asyncio
async def test_crash_strikes_the_paper_and_keeps_its_successful_peer(
    tmp_path: Path,
) -> None:
    crash = paper("doi:crash", input_format="html")
    peer = paper("doi:peer", input_format="html")

    result = await _convert_with_crashes(tmp_path, [crash, peer])

    assert [item.paper for item in result.succeeded] == [peer]
    assert [item.paper for item in result.failed] == [crash]
    assert "converter crashed" in result.state.failures[crash.identifier][0].error
    assert expected_markdown(tmp_path / "work", peer).exists()


@pytest.mark.asyncio
async def test_third_crash_writes_fixme_so_the_queue_moves_on(tmp_path: Path) -> None:
    crash = paper("doi:crash", input_format="html")
    peer = paper("doi:peer", input_format="html")
    state = PipelineState(
        failures={
            crash.identifier: [
                FailureAttempt(occurred_at=NOW.replace(day=day), error="crash")
                for day in (21, 22)
            ]
        }
    )

    result = await _convert_with_crashes(tmp_path, [crash, peer], state)

    marker = expected_markdown(tmp_path / "work", crash).with_suffix(".fixme.txt")
    assert result.promoted == (marker,)
    assert result.state.failures == {}
    assert infer_backlog([crash, peer], tmp_path / "work").pending == ()


@pytest.mark.asyncio
@pytest.mark.parametrize("poison", ["crash", "oom"])
async def test_all_crash_batch_strikes_papers_when_the_probe_passes(
    tmp_path: Path, poison: str
) -> None:
    papers = [
        paper(f"doi:{poison}-1", input_format="html"),
        paper(f"doi:{poison}-2", input_format="html"),
    ]

    result = await _convert_with_crashes(tmp_path, papers)

    assert {item.paper for item in result.failed} == set(papers)
    assert set(result.state.failures) == {item.identifier for item in papers}


@pytest.mark.asyncio
@pytest.mark.parametrize("poison", ["crash", "oom"])
async def test_all_crash_batch_aborts_without_strikes_when_the_probe_fails(
    tmp_path: Path, poison: str
) -> None:
    papers = [
        paper(f"doi:{poison}-1", input_format="html"),
        paper(f"doi:{poison}-2", input_format="html"),
    ]

    with pytest.raises(InfrastructureError, match="known-good document"):
        await _convert_with_crashes(tmp_path, papers, broken=["pandoc"])

    assert infer_backlog(papers, tmp_path / "work").pending == tuple(papers)


@pytest.mark.asyncio
async def test_lone_out_of_memory_output_strikes_the_paper(tmp_path: Path) -> None:
    poison = paper("doi:oom", input_format="html")

    result = await _convert_with_crashes(tmp_path, [poison])

    assert [item.paper for item in result.failed] == [poison]


@pytest.mark.asyncio
@pytest.mark.parametrize("input_format", ["html", "pdf"])
async def test_lone_crash_strikes_the_paper_when_the_converter_passes_a_probe(
    tmp_path: Path, input_format: InputFormat
) -> None:
    crash = paper("doi:crash", input_format=input_format)

    result = await _convert_with_crashes(tmp_path, [crash])

    assert [item.paper for item in result.failed] == [crash]
    assert len(result.state.failures[crash.identifier]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("input_format", "tool"), [("html", "pandoc"), ("pdf", "docling")]
)
async def test_lone_crash_in_a_broken_environment_aborts_without_a_strike(
    tmp_path: Path, input_format: InputFormat, tool: str
) -> None:
    crash = paper("doi:crash", input_format=input_format)

    with pytest.raises(InfrastructureError, match="known-good document"):
        await _convert_with_crashes(tmp_path, [crash], broken=[tool])

    assert infer_backlog([crash], tmp_path / "work").pending == (crash,)


@pytest.mark.asyncio
async def test_success_with_one_converter_does_not_excuse_another_that_is_broken(
    tmp_path: Path,
) -> None:
    healthy = paper("doi:html", input_format="html")
    broken = paper("doi:pdf", input_format="pdf")

    with pytest.raises(InfrastructureError, match="docling failed on a known-good"):
        await _convert_with_crashes(tmp_path, [healthy, broken], broken=["docling"])

    assert infer_backlog([healthy, broken], tmp_path / "work").pending == (
        healthy,
        broken,
    )


@pytest.mark.asyncio
async def test_crash_with_no_time_left_to_probe_stays_pending_without_a_strike(
    tmp_path: Path,
) -> None:
    crash = paper("doi:crash", input_format="html")
    slow = paper("doi:slow", input_format="html")

    result = await _convert_with_crashes(
        tmp_path, [crash, slow], time_budget_seconds=1.0
    )

    assert set(result.interrupted) == {crash, slow}
    assert result.failed == ()
    assert result.promoted == ()
    assert result.state.failures == {}


@pytest.mark.conversion
@pytest.mark.asyncio
async def test_real_converters_pass_the_crash_probe(tmp_path: Path) -> None:
    class CrashOnPoison(CommandRunner):
        async def run(
            self, argv: Sequence[str], timeout: float
        ) -> subprocess.CompletedProcess[str]:
            if any("crash" in Path(arg).name for arg in argv):
                argv = [sys.executable, "-c", "raise SystemExit(1)"]
            return await super().run(argv, timeout)

    for input_format in ("html", "pdf"):
        crash = paper(f"doi:crash-{input_format}", input_format=input_format)
        fixture = FIXTURES / ("text.pdf" if input_format == "pdf" else "sample.html")

        result = await convert_batch(
            Batch(papers=(crash,), estimated_cost=1),
            tmp_path,
            PipelineState(),
            CONCURRENCY,
            CrashOnPoison(),
            FakeMaterializer(fixtures={crash.input_url: fixture}),
            NOW,
        )

        assert [item.paper for item in result.failed] == [crash]


def _kind_for(argv: Sequence[str]) -> str:
    if argv[0] == "docling":
        return "pdf"
    if Path(urlsplit(argv[1]).path).suffix == ".html":
        return "html"
    return "latex"


def _write_converter_output(argv: Sequence[str], input_path: Path) -> None:
    if argv[0] == "docling":
        output = Path(argv[argv.index("--output") + 1]) / f"{input_path.stem}.md"
    else:
        output = Path(
            next(
                arg.removeprefix("--output=")
                for arg in argv
                if arg.startswith("--output=")
            )
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        f"# converted {input_path.suffix}\n\nBody text.\n",
        encoding="utf-8",
    )


def _sleeping_child_script(pid_file: Path, ready_file: Path | None = None) -> str:
    """Child that records its pid, writes to both pipes, then sleeps.

    Args:
        pid_file: Receives the child's pid.
        ready_file: Created once both pipes hold the child's output.
    """
    signal_ready = "" if ready_file is None else f"Path({str(ready_file)!r}).touch(); "
    return (
        "from pathlib import Path; "
        "import os, sys, time; "
        # Write then rename, so a reader never finds the file before the pid.
        f"Path({str(pid_file)!r} + '.tmp').write_text(str(os.getpid()), encoding='utf-8'); "
        f"os.replace({str(pid_file)!r} + '.tmp', {str(pid_file)!r}); "
        "print('ready', flush=True); "
        "print('waiting', file=sys.stderr, flush=True); "
        f"{signal_ready}"
        "time.sleep(30)"
    )


def _block_until_exists(path: Path) -> None:
    """Wait for a file without letting the event loop run anything else."""
    deadline = time.monotonic() + 60
    while not path.exists():
        assert time.monotonic() < deadline
        time.sleep(0.01)


async def _wait_for_file(path: Path, *, timeout: float = 5.0) -> str:
    async with asyncio.timeout(timeout):
        while not path.exists():
            await asyncio.sleep(0.01)
    return path.read_text(encoding="utf-8")


async def _assert_process_gone(pid: int, *, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while _is_process_alive(pid):
            await asyncio.sleep(0.01)


def _is_process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def arxiv_paper() -> Paper:
    return paper("arxiv:2401.12345", input_format="pdf").model_copy(
        update={"arxiv_id": "2401.12345"}
    )


ARXIV_HTML_URL = "https://arxiv.org/html/2401.12345"
AR5IV_HTML_URL = "https://ar5iv.labs.arxiv.org/html/2401.12345"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("html", "expected_kind"),
    [
        ("arxiv.html", "html"),
        (None, "pdf"),  # arXiv has no HTML (404)
        ("not-latexml.html", "pdf"),  # a page that is not a LaTeXML document
    ],
)
async def test_arxiv_papers_convert_from_arxiv_html_before_their_input(
    tmp_path: Path, state: PipelineState, html: str | None, expected_kind: str
) -> None:
    target = arxiv_paper()
    fixtures = {target.input_url: fixture_for(target)}
    behaviors = {AR5IV_HTML_URL: "paper_error"}
    if html is not None:
        fixtures[ARXIV_HTML_URL] = FIXTURES / html
    else:
        behaviors[ARXIV_HTML_URL] = "paper_error"
    fake_materializer = FakeMaterializer(fixtures=fixtures, behaviors=behaviors)
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    assert result.succeeded[0].paper == target
    assert runner.maximum_active[expected_kind] == 1
    assert len(runner.inputs) == 1
    if expected_kind == "html":
        # Only the LaTeXML article reaches pandoc, not arXiv's page chrome.
        assert runner.inputs[0].startswith(b'<article class="ltx_document')
        assert b"Report GitHub Issue" not in runner.inputs[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ar5iv", "expected_kind"),
    [
        ("ar5iv.html", "html"),
        ("ar5iv-fatal.html", "pdf"),  # ar5iv marks empty or truncated pages fatal
    ],
)
async def test_arxiv_papers_without_arxiv_html_convert_from_ar5iv(
    tmp_path: Path, state: PipelineState, ar5iv: str, expected_kind: str
) -> None:
    # arXiv stores a version, ar5iv only the latest: its URL has no "v2".
    target = arxiv_paper().model_copy(update={"arxiv_id": "2401.12345v2"})
    fake_materializer = FakeMaterializer(
        fixtures={
            target.input_url: fixture_for(target),
            AR5IV_HTML_URL: FIXTURES / ar5iv,
        },
        behaviors={f"{ARXIV_HTML_URL}v2": "paper_error"},
    )
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    assert result.succeeded[0].paper == target
    assert runner.maximum_active[expected_kind] == 1
    assert len(runner.inputs) == 1
    if expected_kind == "html":
        assert b"Offline ar5iv HTML." in runner.inputs[0]


@pytest.mark.asyncio
async def test_rate_limited_arxiv_html_defers_the_paper_instead_of_falling_back(
    tmp_path: Path, state: PipelineState
) -> None:
    target = arxiv_paper()

    class LimitedMaterializer:
        async def download(self, url: str) -> bytes:
            raise AssertionError(url)

        async def materialize(self, paper: Paper, root: Path) -> Path:
            assert paper.input_url == ARXIV_HTML_URL
            raise RateLimitedError(
                f"conversion input HTTP 429: {paper.input_url}",
                url=paper.input_url,
            )

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        CommandRunner(),
        LimitedMaterializer(),
        NOW,
    )

    assert [item.paper for item in result.deferred] == [target]
    assert result.failed == ()


async def _convert_arxiv_html_failure(
    root: Path, identifier: str, broken: Sequence[str] = ()
) -> tuple[Paper, convert.ConversionResult]:
    """Convert an arXiv paper whose HTML fails in pandoc and whose PDF works."""
    target = arxiv_paper().model_copy(update={"identifier": identifier})
    workspace = root / "work"
    workspace.mkdir()
    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        workspace,
        PipelineState(),
        CONCURRENCY,
        CrashingConverterRunner(root / "converter.py", broken),
        FakeMaterializer(
            fixtures={
                target.input_url: fixture_for(target),
                ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html",
            },
            behaviors={AR5IV_HTML_URL: "paper_error"},
            downloads={"https://arxiv.org/html/2401.12345/x1.png": png(8, 8)},
        ),
        NOW,
    )
    return target, result


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["badhtml", "corrupthtml", "stubhtml"])
async def test_arxiv_html_conversion_failure_falls_through_to_the_pdf(
    tmp_path: Path, failure: str
) -> None:
    target, result = await _convert_arxiv_html_failure(tmp_path, f"arxiv:{failure}")

    assert [item.paper for item in result.succeeded] == [target]
    assert result.failed == ()
    assert result.state.failures == {}
    # Figures saved for the abandoned HTML rendering do not outlive it.
    assert not expected_figures(tmp_path / "work", target).exists()


@pytest.mark.asyncio
async def test_broken_pandoc_aborts_even_when_the_pdf_converts(
    tmp_path: Path,
) -> None:
    with pytest.raises(InfrastructureError, match="pandoc failed on a known-good"):
        await _convert_arxiv_html_failure(tmp_path, "arxiv:badhtml", broken=["pandoc"])

    assert not list((tmp_path / "work").glob("papers/*.md"))


@pytest.mark.conversion
@pytest.mark.asyncio
async def test_real_converters_turn_a_pdf_and_arxiv_html_into_markdown(
    tmp_path: Path, state: PipelineState
) -> None:
    # No fakes: docling and pandoc run for real, from the locked environment
    # the nightly uses, so a broken converter install fails here first.
    from_pdf = paper("doi:pdf", input_format="pdf")
    from_html = arxiv_paper()
    real_materializer = FakeMaterializer(
        fixtures={
            from_pdf.input_url: FIXTURES / "text.pdf",
            ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html",
        },
        downloads={
            "https://arxiv.org/html/2401.12345/x1.png": png(64, 32),
            "https://arxiv.org/html/2401.12345/x2.svg": b"<svg/>",
        },
    )

    result = await convert_batch(
        Batch(papers=(from_pdf, from_html), estimated_cost=2),
        tmp_path,
        state,
        CONCURRENCY,
        CommandRunner(),
        real_materializer,
        NOW,
    )

    assert result.failed == ()
    pdf_markdown = expected_markdown(tmp_path, from_pdf).read_text(encoding="utf-8")
    assert "Conversion Smoke Test" in pdf_markdown
    html_markdown = expected_markdown(tmp_path, from_html).read_text(encoding="utf-8")
    assert "a=b+c \\tag{1}" in html_markdown
    assert (
        f"{expected_figures(tmp_path, from_html).name}/figure-1.webp" in html_markdown
    )
    assert f"{expected_figures(tmp_path, from_html).name}/figure-3.svg" in html_markdown


@pytest.mark.conversion
@pytest.mark.asyncio
async def test_real_docling_reads_a_scanned_pdf(
    tmp_path: Path, state: PipelineState
) -> None:
    # A page that is only a bitmap has no text layer, so this needs OCR, whose
    # models load on first use: the other conversions pass even if they cannot.
    scan = tmp_path / "scan.pdf"
    page = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(page).text(
        (120, 200),
        "This page is only a bitmap image.",
        fill="black",
        font=ImageFont.load_default(size=48),
    )
    page.save(scan, resolution=150)
    scanned = paper("doi:scan", input_format="pdf")

    result = await convert_batch(
        Batch(papers=(scanned,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        CommandRunner(),
        FakeMaterializer(fixtures={scanned.input_url: scan}),
        NOW,
    )

    assert result.failed == ()
    markdown = expected_markdown(tmp_path, scanned).read_text(encoding="utf-8")
    assert "only a bitmap image" in markdown


def png(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "PNG")
    return buffer.getvalue()


def _png_with_chunks(*chunks: tuple[bytes, bytes]) -> bytes:
    """Build a PNG from raw chunks with valid checksums."""
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data))
        for kind, data in chunks
    )


@pytest.mark.asyncio
async def test_arxiv_html_figures_are_stored_next_to_the_paper_as_webp(
    tmp_path: Path, state: PipelineState
) -> None:
    target = arxiv_paper()
    fake_materializer = FakeMaterializer(
        fixtures={ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html"},
        downloads={"https://arxiv.org/html/2401.12345/x1.png": png(2560, 1280)},
    )
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    figures = expected_figures(tmp_path, target)
    assert result.succeeded[0].paper == target
    assert sorted(path.name for path in figures.iterdir()) == ["figure-1.webp"]
    with Image.open(figures / "figure-1.webp") as figure:
        assert (figure.format, figure.size) == ("WEBP", (1024, 512))
    # pandoc reads the local figure; the undownloadable one is dropped.
    assert f'src="{figures.name}/figure-1.webp"'.encode() in runner.inputs[0]
    assert b"missing.png" not in runner.inputs[0]


@pytest.mark.asyncio
async def test_arxiv_html_svg_object_figures_are_stored_next_to_the_paper(
    tmp_path: Path, state: PipelineState
) -> None:
    # LaTeXML embeds SVG figures as <object>, which pandoc drops; every figure
    # of ar5iv's rendering of arXiv 2603.25750 is one.
    target = arxiv_paper()
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    fake_materializer = FakeMaterializer(
        fixtures={ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html"},
        downloads={"https://arxiv.org/html/2401.12345/x2.svg": svg},
    )
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    figures = expected_figures(tmp_path, target)
    assert result.succeeded[0].paper == target
    assert (figures / "figure-3.svg").read_bytes() == svg
    image = f'<img type="image/svg+xml" src="{figures.name}/figure-3.svg"'
    assert image.encode() in runner.inputs[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("valid", [True, False], ids=["bitmap", "malformed"])
async def test_arxiv_svg_wrapping_a_bitmap_is_stored_as_the_bitmap(
    tmp_path: Path, state: PipelineState, valid: bool
) -> None:
    # The markup of arXiv 2503.11118v1's data.svg. Its line-wrapped base64
    # matched GitHub's secret patterns, which blocked the push of the whole run.
    target = arxiv_paper()
    png = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(png, "PNG")
    encoded = base64.encodebytes(png.getvalue()) if valid else b"QUJDR"
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" '
        b'xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
        b'width="1002.24pt" height="712.8pt" viewBox="0 0 1002.24 712.8">\n'
        b'<g transform="matrix(.24,0,0,.23999998,0,0)">\n'
        b'<image id="image_0" width="4176" height="2970" '
        b'xlink:href="data:image/png;base64,\n' + encoded + b'"/>\n</g>\n</svg>\n'
    )
    fake_materializer = FakeMaterializer(
        fixtures={ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html"},
        downloads={"https://arxiv.org/html/2401.12345/x2.svg": svg},
    )
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    figures = expected_figures(tmp_path, target)
    assert result.succeeded[0].paper == target
    assert not list(figures.glob("*.svg"))
    assert (figures / "figure-3.webp").exists() == valid
    assert (f"{figures.name}/figure-3.webp".encode() in runner.inputs[0]) == valid


def test_arxiv_lua_filter_writes_equations_as_display_math(tmp_path: Path) -> None:
    html = FIXTURES / "arxiv_figures.html"
    markdown = subprocess.run(
        [
            pypandoc.get_pandoc_path(),
            str(html),
            "--from=html",
            "--to=gfm-raw_html",
            f"--lua-filter={Path(convert.__file__).with_name('arxiv_html.lua')}",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout

    assert "``` math\na=b+c \\tag{1}\n```" in markdown
    assert "|" not in markdown
    # In-page anchors and arXiv's breadcrumb titles are gone.
    assert "See Figure 1." in markdown
    assert "‣" not in markdown
    assert "Refer to caption" not in markdown
    assert "data:" not in markdown


def test_arxiv_lua_filter_writes_table_cell_math_inline() -> None:
    markdown = subprocess.run(
        [
            pypandoc.get_pandoc_path(),
            str(FIXTURES / "arxiv_table_math.html"),
            "--from=html",
            "--to=gfm-raw_html",
            f"--lua-filter={Path(convert.__file__).with_name('arxiv_html.lua')}",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout

    # A math fence cannot sit in a one-line pipe table cell: its closing
    # fence would carry the rest of the row and the text after it would
    # render as math.
    assert "| A       | $`2`$                            |" in markdown
    assert "```" not in markdown
    assert "After the table." in markdown
    # Pandoc writes "[TABLE]" for a table whose cells span lines, dropping
    # its text, so each cell's lines are joined into one.
    assert "| B large | Okay, let us start. Then answer. |" in markdown
    assert "[TABLE]" not in markdown


@pytest.mark.parametrize(
    "payload",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",  # not a raster image
        png(64, 64)[:-40],  # truncated download
        _png_with_chunks((b"IHDR", b"\x00" * 5)),  # Pillow raises ValueError
        _png_with_chunks(  # Pillow raises SyntaxError
            (b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)),
            (b"IDAT", zlib.compress(b"\x00" * 200)[:6]),
            (b"\x00\x01\x02\x03", b""),
        ),
    ],
    ids=["svg", "truncated", "value-error", "syntax-error"],
)
def test_undecodable_figures_are_skipped(tmp_path: Path, payload: bytes) -> None:
    target = tmp_path / "paper.figures" / "figure-1.webp"

    assert not write_figure(payload, target)
    assert not target.exists()


def test_failed_figure_write_stops_the_run(tmp_path: Path) -> None:
    blocked = tmp_path / "paper.figures"
    blocked.write_text("a file where the directory belongs", encoding="utf-8")

    with pytest.raises(OSError):
        write_figure(png(8, 8), blocked / "figure-1.webp")


def test_inline_data_figures_are_written_next_to_the_paper(tmp_path: Path) -> None:
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    markdown = tmp_path / "paper.md"
    markdown.write_text(
        f"![logo](data:image/svg+xml;base64,{base64.b64encode(svg).decode()})\n"
        f"![](data:image/png;base64,{base64.b64encode(png(8, 8)).decode()})\n"
        "![](data:image/png;base64,AAAA)\n",
        encoding="utf-8",
    )
    figures = tmp_path / "paper.figures"

    localize_inline_figures(markdown, figures)

    assert markdown.read_text(encoding="utf-8") == (
        "![logo](paper.figures/inline-1.svg)\n![](paper.figures/inline-2.webp)\n\n"
    )
    assert (figures / "inline-1.svg").read_bytes() == svg


def test_docling_figures_move_next_to_the_paper_and_are_relinked(
    tmp_path: Path,
) -> None:
    # Docling's layout: images in "<name>_artifacts", linked by absolute path.
    output = tmp_path / "docling" / "paper.md"
    artifacts = output.with_name("paper_artifacts")
    artifacts.mkdir(parents=True)
    (artifacts / "image_000000_aa.png").write_bytes(png(40, 20))
    (artifacts / "image_000001_bb.png").write_bytes(b"not an image")
    output.write_text(
        f"![Image]({artifacts}/image_000000_aa.png)\n\ntext\n\n"
        f"![Image]({artifacts}/image_000001_bb.png)\n",
        encoding="utf-8",
    )
    figures = tmp_path / "paper.figures"

    localize_pdf_figures(output, figures)

    assert output.read_text(encoding="utf-8") == (
        "![Image](paper.figures/figure-1.webp)\n\ntext\n\n\n"
    )
    assert sorted(path.name for path in figures.iterdir()) == ["figure-1.webp"]


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("", False),
        ("---\nidentifier: a\ntitle: Real title\n---\n\n", False),
        ("---\nidentifier: a\n---\n\n## Abstract\n", False),
        ("See pages 1-last of [double.pdf](https://double.pdf)\n", False),
        ("## Paper\n\nSee pages - of [gan.pdf](https://gan.pdf)\n", False),
        ("## Abstract\n\nA two sentence note. It is short.\n", True),
        ("See pages 3 of the appendix for the proof.\n", True),
        ("See pages 1-2 of [a.pdf](https://a.pdf)\n\nReal text.\n", True),
        ("<!-- image -->\n", False),
        ("## Abstract\n\n<!-- formula-not-decoded -->\n", False),
        ("## Results\n\n![Refer to\ncaption](a.figures/figure-1.webp)\n", False),
        ("##\nReal body line\n", True),
        ("<!-- image -->\n\nFigure 1: A caption.\n", True),
    ],
)
def test_has_real_body(markdown: str, expected: bool) -> None:
    assert has_real_body(markdown) is expected


@pytest.mark.asyncio
async def test_output_with_no_body_fails_the_paper(tmp_path: Path) -> None:
    stub = paper("doi:stubhtml", input_format="html")

    result = await _convert_with_crashes(tmp_path, [stub])

    assert [item.paper for item in result.failed] == [stub]
    assert "no body text" in result.state.failures[stub.identifier][0].error
    assert not expected_markdown(tmp_path / "work", stub).exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("identifier", "kept"),
    [
        ("doi:garbled", "Body text."),
        ("doi:garbled-crash", "Body \ufffd\ufffd text."),
        ("doi:garbled-empty", "Body \ufffd\ufffd text."),
        ("doi:garbled-truncated", "Body \ufffd\ufffd text."),
    ],
)
async def test_garbled_pdf_output_is_converted_again_with_pdfium(
    tmp_path: Path, identifier: str, kept: str
) -> None:
    target = paper(identifier, input_format="pdf")

    result = await _convert_with_crashes(tmp_path, [target])

    assert [item.paper for item in result.succeeded] == [target]
    assert kept in expected_markdown(tmp_path / "work", target).read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("retry", "first", "expected"),
    [
        ("Clean speech model text.", "Clean sp\ufffd\ufffdch model text.", True),
        ("", "Clean sp\ufffd\ufffdch model text.", False),
        ("<!-- image -->", "Clean sp\ufffd\ufffdch model text.", False),
        ("Clean", "Clean sp\ufffd\ufffdch model text.", False),
        (
            "Clean m icrophone sp eech model text.",
            "Clean micr\ufffdphone model text speech.",
            False,
        ),
        ("s ignal p rocessing m odel", "de\ufffdne speci\ufffdc", False),
        (
            "Clean model text s ignal p rocessing m odel",
            "Clean model text de\ufffdne speci\ufffdc",
            False,
        ),
    ],
)
def test_is_cleaner_conversion(retry: str, first: str, expected: bool) -> None:
    assert is_cleaner_conversion(retry, first) is expected


def test_requeue_outdated_conversions_leaves_stubs_and_garbled_papers(
    tmp_path: Path,
) -> None:
    stub = paper("arxiv:1", input_format="html")
    garbled = paper("arxiv:2", input_format="pdf")
    for item, body in [(stub, "## Abstract\n"), (garbled, "text " * 10 + "\ufffd")]:
        expected_markdown(tmp_path, item).parent.mkdir(parents=True, exist_ok=True)
        expected_markdown(tmp_path, item).write_text(body, encoding="utf-8")

    assert requeue_outdated_conversions(tmp_path, [stub, garbled]) == []
    assert expected_markdown(tmp_path, stub).exists()
    assert expected_markdown(tmp_path, garbled).exists()


def test_requeue_outdated_conversions_removes_only_outdated_papers(
    tmp_path: Path,
) -> None:
    table_math = paper("arxiv:1", input_format="html")
    remote_image = paper("arxiv:2", input_format="html")
    current = paper("arxiv:3", input_format="html")
    pending = paper("arxiv:4", input_format="html")
    for item, body in [
        (table_math, "| a |\n\n````math\nx\n``` | (1) |\n"),
        (remote_image, "![Refer to caption](2401.12345/x1.png)\n"),
        (current, f"![a]({expected_figures(tmp_path, current).name}/figure-1.webp)\n"),
    ]:
        expected_markdown(tmp_path, item).parent.mkdir(parents=True, exist_ok=True)
        expected_markdown(tmp_path, item).write_text(body, encoding="utf-8")
    expected_figures(tmp_path, table_math).mkdir()

    removed = requeue_outdated_conversions(
        tmp_path, [table_math, remote_image, current, pending]
    )

    assert removed == [
        expected_markdown(tmp_path, table_math),
        expected_markdown(tmp_path, remote_image),
    ]
    assert not expected_figures(tmp_path, table_math).exists()
    assert expected_markdown(tmp_path, current).exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("input_format", "url", "suffix"),
    [
        ("pdf", "https://arxiv.org/pdf/1511.06841", ".pdf"),
        ("html", "https://arxiv.org/html/1511.06841", ".html"),
        ("latex", "https://example.test/paper", ".tex"),
    ],
)
async def test_materialized_inputs_are_named_by_format_not_url(
    tmp_path: Path, input_format: InputFormat, url: str, suffix: str
) -> None:
    # arXiv IDs contain a dot, so the URL "suffix" would be ".06841".
    target = paper("arxiv:1511.06841", input_format=input_format).model_copy(
        update={"input_url": url}
    )

    async def downloader(_url: str, _timeout: float) -> bytes:
        return b"%PDF-1.7 input"

    result = await DownloadingMaterializer(downloader=downloader).materialize(
        target, tmp_path
    )

    assert result.suffix == suffix


@pytest.mark.asyncio
async def test_malformed_input_url_fails_only_that_paper(tmp_path: Path) -> None:
    bad = paper("doi:bad", input_format="html").model_copy(
        update={"input_url": "https://[malformed/paper.html"}
    )

    async def downloader(url: str, _timeout: float) -> bytes:
        raise AssertionError(url)

    result = await convert_batch(
        Batch(papers=(bad,), estimated_cost=1),
        tmp_path,
        PipelineState(),
        CONCURRENCY,
        CommandRunner(),
        DownloadingMaterializer(downloader=downloader),
        NOW,
    )

    assert [item.paper for item in result.failed] == [bad]
    assert "invalid conversion input URL" in (
        result.state.failures[bad.identifier][0].error
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url", ["https://[malformed/paper.pdf", "https://example.org\uff0f@host/x"]
)
async def test_remote_downloader_maps_malformed_urls_to_paper_errors(url: str) -> None:
    connector = FakeConnector()

    with pytest.raises(PaperError, match="invalid conversion input URL"):
        await RemoteDownloader(resolver=FakeResolver(), connector=connector).download(
            url, 1
        )

    assert connector.calls == []


@pytest.mark.asyncio
async def test_remote_downloader_maps_malformed_redirect_to_paper_error() -> None:
    connector = FakeConnector(
        HttpResponse(302, b"", location="https://[malformed/x"),
    )

    with pytest.raises(PaperError, match="invalid conversion input redirect"):
        await RemoteDownloader(
            resolver=FakeResolver(("93.184.216.34",)), connector=connector
        ).download("https://example.org/start", 1)


class _FigureStatusHandler(http.server.BaseHTTPRequestHandler):
    status: ClassVar[int] = 200

    def do_GET(self) -> None:
        if self.status != 200:
            self.send_error(self.status)
            return
        payload = png(8, 8)
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        """Keep request logs out of the test output."""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "converted"), [(200, True), (404, True), (503, False)]
)
async def test_figure_server_errors_fail_the_paper_for_a_later_retry(
    tmp_path: Path, state: PipelineState, status: int, converted: bool
) -> None:
    # A 404 figure will never download, so it is dropped; a 503 may work in a
    # later run, so the paper fails with a strike instead of losing a figure.
    _FigureStatusHandler.status = status
    target = arxiv_paper()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FigureStatusHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        fake_materializer = FakeMaterializer(
            fixtures={ARXIV_HTML_URL: FIXTURES / "arxiv_figures.html"},
            remote=DownloadingMaterializer(
                downloader=RemoteDownloader(
                    resolver=FakeResolver(("93.184.216.34",)),
                    connector=_LoopbackConnector(server.server_address[1]),
                ).download
            ),
        )
        result = await convert_batch(
            Batch(papers=(target,), estimated_cost=1),
            tmp_path,
            state,
            CONCURRENCY,
            TrackingRunner(materializer=fake_materializer),
            fake_materializer,
            NOW,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    assert [item.paper for item in result.succeeded] == ([target] if converted else [])
    assert [item.error for item in result.failed] == (
        [] if converted else [f"conversion input HTTP 503: {ARXIV_HTML_URL}/x1.png"]
    )


@pytest.mark.asyncio
async def test_malformed_figure_url_drops_only_that_figure(
    tmp_path: Path, state: PipelineState
) -> None:
    target = arxiv_paper()
    html = tmp_path / "bad-figure.html"
    html.write_text(
        '<article class="ltx_document"><p>Body text.</p>'
        '<img src="https://[malformed/x.png"/>'
        '<img src="x1.png"/></article>',
        encoding="utf-8",
    )
    fake_materializer = FakeMaterializer(
        fixtures={ARXIV_HTML_URL: html},
        downloads={"https://arxiv.org/html/x1.png": png(8, 8)},
    )
    runner = TrackingRunner(materializer=fake_materializer)

    result = await convert_batch(
        Batch(papers=(target,), estimated_cost=1),
        tmp_path,
        state,
        CONCURRENCY,
        runner,
        fake_materializer,
        NOW,
    )

    assert result.succeeded[0].paper == target
    assert b"malformed" not in runner.inputs[0]
    assert b"figure-2.webp" in runner.inputs[0]


@pytest.mark.asyncio
async def test_pdf_inputs_that_are_not_pdfs_fail_the_paper(tmp_path: Path) -> None:
    # e.g. an "open-access PDF" link that resolves to a publisher landing page.
    target = paper("doi:10.1000/landing", input_format="pdf")

    async def downloader(_url: str, _timeout: float) -> bytes:
        return b"<!doctype html><html><body>Publisher page</body></html>"

    with pytest.raises(PaperError, match="conversion input is not a PDF"):
        await DownloadingMaterializer(downloader=downloader).materialize(
            target, tmp_path
        )
