import asyncio
import base64
import binascii
import hashlib
import locale
import os
import re
import shutil
import signal
import subprocess
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import psutil
from PIL import Image

from papers_pipeline.batching import Batch, expected_figures, expected_markdown
from papers_pipeline.config import ConcurrencyConfig
from papers_pipeline.errors import (
    ConverterCrashError,
    InfrastructureError,
    PaperError,
    RateLimitedError,
    TransientError,
)
from papers_pipeline.front_matter import with_front_matter, without_front_matter
from papers_pipeline.models import FailureAttempt, Paper, PipelineState
from papers_pipeline.remote import RemoteDownloader

_DEFAULT_CONVERSION_TIMEOUT = 900.0
_PROCESS_SHUTDOWN_TIMEOUT = 2.0
# A standard GitHub runner has 16 GB of memory. A converter that outgrows it
# gets the runner shut down mid-batch, so the paper is never recorded as failed
# and every run retries it. Sampled every 0.1 s, docling's process tree peaked
# at 10.5 GiB on the PDF that did this and at 5.2 GiB on a 158-page paper.
# Capping the tree fails just the outlier, leaving room for the pipeline.
CONVERSION_MEMORY_LIMIT_BYTES = 8 * 1024**3
MEMORY_SAMPLE_SECONDS = 1.0
_DOCLING_TOOL = "docling"
# docling's default PDF parser writes U+FFFD for glyphs it cannot map, even
# where pdfium reads them, so garbled output is converted again with pdfium.
_PDFIUM_BACKEND_ARGS = ("--pdf-backend", "pypdfium2")
# Share of U+FFFD at which a paper counts as garbled. Of 29 affected files in
# nine corpora, one lost its prose (2.8%); the rest peak at 0.39%, mostly math
# symbols. pdfium splits words on some PDFs, so those keep docling's default.
GARBLED_CHARACTER_SHARE = 0.01
_PANDOC_TOOL = "pandoc"
# arXiv renders most papers to HTML with LaTeXML. Converting that article with
# pandoc takes under a second, while docling spends the better part of a minute
# on layout analysis and OCR per PDF.
# arXiv's own rendering first. ar5iv, which renders the latest version of older
# submissions with the same LaTeXML, has some papers arXiv lacks.
_ARXIV_HTML_URLS = (
    "https://arxiv.org/html/{arxiv_id}",
    "https://ar5iv.labs.arxiv.org/html/{versionless_id}",
)
# ar5iv serves a page even when its conversion failed; the ones it grades
# fatal are empty or truncated.
_AR5IV_FATAL = "ar5iv-severity-fatal"
# Hosts that block bursts of automated downloads, or are run by volunteers, get
# one request at a time, spaced by this many seconds.
HOST_MIN_INTERVAL_SECONDS = {"www.biorxiv.org": 10.0, "ar5iv.labs.arxiv.org": 1.0}
# Hosts that refuse most automated requests at any pace get this many paced
# attempts per paper before the host is skipped for the run. bioRxiv answered
# about one request in five with HTTP 429 at both 12 and 60 second spacing,
# and its PDF links redirect twice, so a paper needs about 15 attempts.
HOST_RATE_LIMIT_ATTEMPTS = {"www.biorxiv.org": 40}
_LATEXML_ARTICLE = re.compile(r'<article class="ltx_document.*?</article>', re.DOTALL)
_ARXIV_LUA_FILTER = Path(__file__).with_name("arxiv_html.lua")
# LaTeXML embeds SVG figures as objects, which pandoc drops.
_HTML_IMAGE = re.compile(
    r'<(?P<tag>img|object(?=[^>]*\stype="image/svg\+xml"))\b(?P<attributes>[^>]*)>'
)
# An SVG that only wraps one upright bitmap, as pdf2svg writes a rasterized plot.
_SVG_BITMAP = re.compile(
    rb"\s*(?:<\?xml[^>]*>\s*)?<svg[^>]*>\s*"
    rb'<g transform="matrix\([\d.]+,0,0,[\d.]+,0,0\)">\s*'
    rb'<image [^>]*href="data:image/[a-z]+;base64,([^"]*)"\s*/>\s*</g>\s*</svg>\s*'
)
_HTML_IMAGE_SOURCE = re.compile(r'\s(?:src|data)="([^"]*)"')
# Figures live next to each paper, so they survive changes to their source.
# Downscaled WebP keeps a corpus of thousands of papers small enough for git.
FIGURE_MAX_PIXELS = 1024
FIGURE_WEBP_QUALITY = 70
_DATA_IMAGE = re.compile(
    r"!\[([^\]]*)\]\(data:image/([\w.+-]+);base64,([A-Za-z0-9+/=]+)\)"
)
_DOCUMENT_FAILURE_PATTERNS = (
    re.compile(
        r"\b(?:corrupt(?:ed)?|damaged|malformed)\s+"
        r"(?:input\s+)?(?:document|pdf|file)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:failed|unable)\s+to\s+parse\s+"
        r"(?:input\s+|source\s+)?(?:document|pdf|file)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bunsupported\s+(?:input\s+|document\s+|file\s+)?"
        r"(?:format|type)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bnot\s+a\s+(?:valid\s+)?pdf\b", re.IGNORECASE),
)
# POSIX shell exits for a command that cannot run or does not exist.
_TOOL_UNAVAILABLE_EXITS = {126, 127}
# Crash output is saved in the state file and fixme markers.
_CRASH_OUTPUT_CHARS = 2000
# Known-good inputs that show whether a converter still works after a crash.
_PROBE_PDF = Path(__file__).with_name("conversion_probe.pdf")
_PROBE_HTML = "<p>Conversion probe</p>"
# Lines that carry no paper text: headings, and the note LaTeXML leaves for a
# paper that only includes a PDF ("See pages 1-last of [x.pdf](https://x.pdf)").
_NON_BODY_LINE = re.compile(
    r"^(?:#{1,6}(?:[ \t].*)?|See pages [^\n]*? of \[[^\]\n]*\.pdf\]\([^)\n]*\))"
    r"[ \t]*$",
    re.MULTILINE,
)
# Markup that carries no paper text: docling's placeholders, such as
# "<!-- image -->", and image links, whose alt text pandoc may wrap over lines.
_NON_BODY_MARKUP = re.compile(r"<!--.*?-->|!\[[^\]]*\]\([^)\n]*\)", re.DOTALL)
# One token: a run of letters untouched by U+FFFD, digits or underscores.
_WORD_TOKEN = re.compile(r"(?<![\w\ufffd])[^\W\d_]+(?![\w\ufffd])")
# Tokens this long are words a reader can use.
_WHOLE_WORD_LETTERS = 4
# Tokens this short are fragments. A backend that splits words ("m icrophone")
# raises their share of the text, while its word count can still go up.
_WORD_FRAGMENT_LETTERS = 2


class CommandRunner:
    def __init__(self, memory_limit_bytes: int = CONVERSION_MEMORY_LIMIT_BYTES) -> None:
        self.memory_limit_bytes = memory_limit_bytes

    async def run(
        self, argv: Sequence[str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
        except FileNotFoundError as error:
            raise InfrastructureError(f"missing conversion tool: {argv[0]}") from error

        stdout_task = asyncio.create_task(_read_stream(process.stdout))
        stderr_task = asyncio.create_task(_read_stream(process.stderr))

        try:
            exceeded_memory = await asyncio.wait_for(
                _wait_within_memory(process, self.memory_limit_bytes),
                timeout=timeout,
            )
        except TimeoutError:
            stdout, stderr = await _terminate_process(
                process,
                stdout_task=stdout_task,
                stderr_task=stderr_task,
            )
            # A document the converter cannot finish in time fails that paper;
            # failures count per paper, so the batch and the run continue.
            raise PaperError(
                f"conversion timed out after {timeout:.0f}s: {argv[0]}"
            ) from subprocess.TimeoutExpired(
                cmd=list(argv),
                timeout=timeout,
                output=stdout,
                stderr=stderr,
            )
        except asyncio.CancelledError:
            await asyncio.shield(
                _terminate_process(
                    process,
                    stdout_task=stdout_task,
                    stderr_task=stderr_task,
                )
            )
            raise

        if exceeded_memory:
            await _terminate_process(
                process,
                stdout_task=stdout_task,
                stderr_task=stderr_task,
            )
            raise PaperError(
                f"conversion exceeded the {self.memory_limit_bytes // 1024**2} MiB"
                f" memory limit: {argv[0]}"
            )

        stdout, stderr = await asyncio.shield(
            _terminate_process(
                process,
                stdout_task=stdout_task,
                stderr_task=stderr_task,
            )
        )
        assert process.returncode is not None
        completed = subprocess.CompletedProcess(
            args=list(argv),
            returncode=process.returncode,
            stdout=stdout,
            stderr=stderr,
        )

        if completed.returncode != 0:
            output = "\n".join(
                part.strip()
                for part in (completed.stderr, completed.stdout)
                if part.strip()
            )
            message = output or f"{argv[0]} failed with exit {completed.returncode}"
            process_error = subprocess.CalledProcessError(
                returncode=completed.returncode,
                cmd=completed.args,
                output=completed.stdout,
                stderr=completed.stderr,
            )
            if _is_document_failure(completed.returncode, output):
                raise PaperError(message) from process_error
            if completed.returncode in _TOOL_UNAVAILABLE_EXITS:
                raise InfrastructureError(
                    f"conversion infrastructure failure: {message}"
                ) from process_error
            raise ConverterCrashError(
                f"converter crashed: {argv[0]} exited {completed.returncode}: "
                f"{output[-_CRASH_OUTPUT_CHARS:]}"
            ) from process_error
        return completed


async def _wait_within_memory(
    process: asyncio.subprocess.Process, limit_bytes: int
) -> bool:
    """Wait for a process to exit while its process tree stays within a limit.

    Args:
        process: Running converter.
        limit_bytes: Largest resident memory the process and its children may
            use together.

    Returns:
        True if the tree exceeded the limit before the process exited.
    """
    exited = asyncio.ensure_future(process.wait())
    try:
        while True:
            done, _ = await asyncio.wait({exited}, timeout=MEMORY_SAMPLE_SECONDS)
            # process.wait() also waits for the pipes, which a descendant can hold.
            if done or process.returncode is not None:
                return False
            try:
                root = psutil.Process(process.pid)
                tree = [root, *root.children(recursive=True)]
            except psutil.NoSuchProcess:
                # The process exited between the wait and the sample.
                continue
            resident = 0
            for member in tree:
                try:
                    resident += member.memory_info().rss
                except psutil.NoSuchProcess:
                    # A child exited after it was listed; it holds no memory.
                    continue
            if resident > limit_bytes:
                return True
    finally:
        exited.cancel()


async def _read_stream(stream: asyncio.StreamReader | None) -> bytes:
    if stream is None:
        return b""
    return await stream.read()


async def _terminate_process(
    process: asyncio.subprocess.Process,
    *,
    stdout_task: asyncio.Task[bytes],
    stderr_task: asyncio.Task[bytes],
) -> tuple[str, str]:
    if process.returncode is None:
        _signal_group(process, signal.SIGTERM)
        try:
            await asyncio.wait_for(process.wait(), timeout=_PROCESS_SHUTDOWN_TIMEOUT)
        except TimeoutError:
            pass

    # The leader may be gone while descendants still hold the output pipes.
    _signal_group(process, signal.SIGKILL)
    streams = (stdout_task, stderr_task)
    _, unfinished = await asyncio.wait(streams, timeout=_PROCESS_SHUTDOWN_TIMEOUT)
    for task in unfinished:
        task.cancel()
    await asyncio.gather(*unfinished, return_exceptions=True)
    stdout, stderr = (b"" if task in unfinished else task.result() for task in streams)
    return _decode_output(stdout), _decode_output(stderr)


def _signal_group(process: asyncio.subprocess.Process, signum: signal.Signals) -> None:
    """Signal the converter's process group, which its session leader created."""
    try:
        os.killpg(process.pid, signum)
    # macOS reports EPERM for a group whose only members are zombies.
    except (ProcessLookupError, PermissionError):
        pass


def _decode_output(data: bytes) -> str:
    return data.decode(locale.getpreferredencoding(False), errors="replace")


def _is_document_failure(returncode: int, output: str) -> bool:
    if returncode < 0 or returncode in {137, 143}:
        return False
    return any(pattern.search(output) for pattern in _DOCUMENT_FAILURE_PATTERNS)


class DownloadingMaterializer:
    """Download conversion inputs, staying gentle with rate-limiting hosts.

    One instance serves a whole run. Hosts in HOST_MIN_INTERVAL_SECONDS are
    paced. A host answering HTTP 429 is retried from the refused URL (often a
    redirect hop) up to its HOST_RATE_LIMIT_ATTEMPTS, once by default; after
    that it is not contacted again this run, and papers on it are deferred to
    a later run.
    """

    def __init__(
        self,
        downloader: Callable[[str, float], Awaitable[bytes]] | None = None,
        *,
        min_interval_seconds: Mapping[str, float] = HOST_MIN_INTERVAL_SECONDS,
        rate_limit_attempts: Mapping[str, int] = HOST_RATE_LIMIT_ATTEMPTS,
    ) -> None:
        self._downloader = downloader or _download_bytes
        self._min_interval_seconds = min_interval_seconds
        self._rate_limit_attempts = rate_limit_attempts
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}
        self._rate_limited: set[str] = set()

    async def materialize(self, paper: Paper, root: Path) -> Path:
        # The downloader validates the URL scheme, host and resolved addresses.
        # Name by format, not URL: an arXiv ID such as 1511.06841 would
        # otherwise yield the suffix ".06841" and hide the format from tools.
        suffix = _default_suffix(paper)
        target = (
            root / "inputs" / f"{_materialized_name(paper, paper.input_url)}{suffix}"
        )
        payload = await self.download(paper.input_url)
        # Links labelled PDF sometimes serve an HTML landing page; the PDF
        # header must appear within the first 1024 bytes.
        if paper.input_format == "pdf" and b"%PDF-" not in payload[:1024]:
            raise PaperError(f"conversion input is not a PDF: {paper.input_url}")
        # root is the per-batch workspace, which is removed after the batch.
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        except OSError as error:
            raise InfrastructureError(
                f"conversion input cache write failed: {paper.input_url}"
            ) from error
        return target

    async def download(self, url: str) -> bytes:
        try:
            host = urlsplit(url).hostname or ""
        except ValueError as error:
            raise PaperError(f"invalid conversion input URL: {url}") from error
        interval = self._min_interval_seconds.get(host, 0.0)
        attempts = self._rate_limit_attempts.get(host, 1)
        async with self._host_locks.setdefault(host, asyncio.Lock()):
            if host in self._rate_limited:
                raise RateLimitedError(
                    f"conversion input host rate-limited this run: {url}", url=url
                )
            loop = asyncio.get_running_loop()
            requested = url
            for attempt in range(1, attempts + 1):
                wait = self._last_request.get(host, -interval) + interval - loop.time()
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    return await self._downloader(
                        requested, _DEFAULT_CONVERSION_TIMEOUT
                    )
                except RateLimitedError as error:
                    if attempt == attempts:
                        self._rate_limited.add(host)
                        raise
                    # Resume at the refused hop: restarting the redirect chain
                    # would need every hop to get through again.
                    requested = error.url
                finally:
                    self._last_request[host] = loop.time()
        raise AssertionError("unreachable: the last attempt returns or raises")


class InputMaterializer(Protocol):
    async def materialize(self, paper: Paper, root: Path) -> Path: ...

    async def download(self, url: str) -> bytes: ...


@dataclass(frozen=True)
class PaperConversion:
    paper: Paper
    output: Path | None
    error: str | None


@dataclass(frozen=True)
class ConversionResult:
    succeeded: tuple[PaperConversion, ...]
    failed: tuple[PaperConversion, ...]
    deferred: tuple[PaperConversion, ...]
    interrupted: tuple[Paper, ...]
    needs_pdf: tuple[Paper, ...]
    promoted: tuple[Path, ...]
    state: PipelineState


@dataclass(frozen=True)
class _PreparedConversion:
    paper: Paper
    staged_output: Path | None
    error: str | None
    tool: str
    deferred: bool = False
    needs_pdf: bool = False
    crashed: bool = False


def command_for(paper: Paper, input_path: Path, output: Path) -> list[str]:
    if paper.input_format in {"html", "latex"}:
        return [
            _PANDOC_TOOL,
            str(input_path),
            f"--from={paper.input_format}",
            "--to=gfm-raw_html",
            f"--output={output}",
        ]
    # OCR stays on (docling's default) so scanned PDFs convert too. Formula
    # recognition stays off: it takes over a minute per equation on a CPU.
    return [
        _DOCLING_TOOL,
        "convert",
        str(input_path),
        "--to",
        "md",
        "--image-export-mode",
        "referenced",
        "--output",
        str(output),
    ]


async def convert_batch(
    batch: Batch,
    root: Path,
    state: PipelineState,
    concurrency: ConcurrencyConfig,
    runner: CommandRunner,
    materializer: InputMaterializer | None,
    now: datetime,
    timeout_seconds: float = _DEFAULT_CONVERSION_TIMEOUT,
    time_budget_seconds: float | None = None,
    allow_pdf: bool = True,
) -> ConversionResult:
    """Convert one batch, stopping unfinished conversions at the time budget.

    Conversions still running when time_budget_seconds elapses are cancelled
    and reported as interrupted: they record no failure and stay pending.
    With allow_pdf false only pandoc runs, and papers that need docling are
    reported as needs_pdf and stay pending, so PDF conversions, which run one
    at a time, never hold up papers that convert in seconds.
    """
    if concurrency.pdf != 1:
        raise InfrastructureError("PDF concurrency must equal 1")

    materializer = materializer or DownloadingMaterializer()
    workspace = _batch_workspace(root)
    semaphores = {
        "html": asyncio.Semaphore(concurrency.html),
        "latex": asyncio.Semaphore(concurrency.latex),
        "pdf": asyncio.Semaphore(1),
    }

    async def convert_arxiv_html(paper: Paper, staged_output: Path) -> bool:
        """Convert from a LaTeXML rendering of the paper; False when none exists.

        A rate-limited host defers the paper: waiting for its HTML, which
        carries the paper's own LaTeX, beats converting the PDF now.
        """
        assert paper.arxiv_id is not None
        for url in _ARXIV_HTML_URLS:
            shutil.rmtree(staged_output.with_suffix(".figures"), ignore_errors=True)
            html_paper = paper.model_copy(
                update={
                    "input_format": "html",
                    "input_url": url.format(
                        arxiv_id=paper.arxiv_id,
                        versionless_id=re.sub(r"v\d+$", "", paper.arxiv_id),
                    ),
                }
            )
            try:
                input_path = await materializer.materialize(html_paper, workspace)
            except RateLimitedError:
                raise
            except PaperError:
                continue
            page = input_path.read_text(encoding="utf-8", errors="replace")
            article = _LATEXML_ARTICLE.search(page)
            if article is None or _AR5IV_FATAL in page:
                continue
            # Drop the page chrome so only the paper reaches the markdown.
            input_path.write_text(
                await localize_html_figures(
                    article.group(0),
                    html_paper.input_url,
                    staged_output.with_suffix(".figures"),
                ),
                encoding="utf-8",
            )
            # A rendering pandoc cannot convert is no rendering: the PDF may
            # still work. A crash is remembered so the converter gets probed.
            try:
                async with semaphores["html"]:
                    await runner.run(
                        [
                            *command_for(html_paper, input_path, staged_output),
                            f"--lua-filter={_ARXIV_LUA_FILTER}",
                        ],
                        timeout=timeout_seconds,
                    )
            except ConverterCrashError:
                crashed_tools.setdefault(_PANDOC_TOOL, paper)
                return False
            except PaperError:
                return False
            localize_inline_figures(
                staged_output, staged_output.with_suffix(".figures")
            )
            markdown = await asyncio.to_thread(
                staged_output.read_text, encoding="utf-8"
            )
            if not has_real_body(markdown):
                continue
            return True
        return False

    async def localize_html_figures(html: str, page_url: str, figures: Path) -> str:
        """Save each image as a local figure and point the HTML at it.

        SVG objects are kept as is and become images pandoc reads, except that
        one wrapping a single bitmap is stored as that bitmap: its base64 is
        larger, and GitHub rejects pushes when it resembles a token. Images the
        server refuses or that cannot be decoded are dropped rather than linked
        remotely; their captions remain. A network failure or HTTP 5xx fails
        the paper, so a later run retries it instead of storing it without the
        figure.
        """
        local: dict[str, str | None] = {}
        for image in _HTML_IMAGE.finditer(html):
            source = _HTML_IMAGE_SOURCE.search(image["attributes"])
            if source is None or source.group(1) in local:
                continue
            target = figures / f"figure-{len(local) + 1}.webp"
            try:
                figure_url = urljoin(page_url, source.group(1))
            except ValueError:
                local[source.group(1)] = None
                continue
            try:
                payload = await materializer.download(figure_url)
            except (RateLimitedError, TransientError):
                raise
            except PaperError:
                local[source.group(1)] = None
                continue
            bitmap = _SVG_BITMAP.fullmatch(payload)
            if bitmap is not None:
                try:
                    payload = base64.b64decode(bitmap.group(1))
                except binascii.Error:
                    local[source.group(1)] = None
                    continue
            elif image["tag"] == "object":
                target = target.with_suffix(".svg")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                local[source.group(1)] = f"{figures.name}/{target.name}"
                continue
            local[source.group(1)] = (
                f"{figures.name}/{target.name}"
                if write_figure(payload, target)
                else None
            )

        def replace(match: re.Match[str]) -> str:
            source = _HTML_IMAGE_SOURCE.search(match["attributes"])
            path = local.get(source.group(1)) if source else None
            if path is None:
                return ""
            attributes = _HTML_IMAGE_SOURCE.sub(
                f' src="{path}"', match["attributes"], count=1
            )
            return f"<img{attributes}>"

        return _HTML_IMAGE.sub(replace, html)

    async def convert_one(paper: Paper) -> _PreparedConversion:
        # arXiv papers try pandoc on arXiv's HTML before their own input.
        tool = _PANDOC_TOOL
        try:
            staged_output = _staged_output_path(workspace, paper)
            if paper.arxiv_id is not None:
                if await convert_arxiv_html(paper, staged_output):
                    return _PreparedConversion(
                        paper=paper, staged_output=staged_output, error=None, tool=tool
                    )
                # What a failed rendering left must not reach the next converter.
                staged_output.unlink(missing_ok=True)
                shutil.rmtree(staged_output.with_suffix(".figures"), ignore_errors=True)
            tool = _DOCLING_TOOL if paper.input_format == "pdf" else _PANDOC_TOOL
            if paper.input_format == "pdf" and not allow_pdf:
                return _PreparedConversion(
                    paper=paper,
                    staged_output=None,
                    error=None,
                    tool=tool,
                    needs_pdf=True,
                )
            input_path = await materializer.materialize(paper, workspace)
            async with semaphores[paper.input_format]:
                if paper.input_format in {"html", "latex"}:
                    await runner.run(
                        command_for(paper, input_path, staged_output),
                        timeout=timeout_seconds,
                    )
                else:
                    pdf_output_dir = _pdf_output_dir(workspace, paper)
                    await runner.run(
                        command_for(paper, input_path, pdf_output_dir),
                        timeout=timeout_seconds,
                    )
                    produced_markdown = pdf_output_dir / f"{input_path.stem}.md"
                    if not produced_markdown.exists():
                        raise InfrastructureError(
                            f"converter reported success without output: {paper.identifier}"
                        )
                    first_text = produced_markdown.read_text(encoding="utf-8")
                    if is_garbled(first_text):
                        pdfium_dir = pdf_output_dir / "pdfium"
                        pdfium_dir.mkdir()
                        pdfium_markdown = pdfium_dir / produced_markdown.name
                        # The first output stands if this attempt fails.
                        try:
                            await runner.run(
                                [
                                    *command_for(paper, input_path, pdfium_dir),
                                    *_PDFIUM_BACKEND_ARGS,
                                ],
                                timeout=timeout_seconds,
                            )
                        except (ConverterCrashError, PaperError):
                            pass
                        else:
                            if pdfium_markdown.exists() and is_cleaner_conversion(
                                pdfium_markdown.read_text(encoding="utf-8"), first_text
                            ):
                                produced_markdown = pdfium_markdown
                    localize_pdf_figures(
                        produced_markdown, staged_output.with_suffix(".figures")
                    )
                    _atomic_move(produced_markdown, staged_output)

            if not staged_output.exists():
                raise InfrastructureError(
                    f"converter reported success without output: {paper.identifier}"
                )
            if not has_real_body(staged_output.read_text(encoding="utf-8")):
                raise PaperError(f"conversion has no body text: {paper.identifier}")
            return _PreparedConversion(
                paper=paper, staged_output=staged_output, error=None, tool=tool
            )
        except ConverterCrashError as error:
            crashed_tools.setdefault(tool, paper)
            return _PreparedConversion(
                paper=paper,
                staged_output=None,
                error=str(error),
                tool=tool,
                crashed=True,
            )
        except RateLimitedError as error:
            return _PreparedConversion(
                paper=paper,
                staged_output=None,
                error=str(error),
                tool=tool,
                deferred=True,
            )
        except PaperError as error:
            return _PreparedConversion(
                paper=paper, staged_output=None, error=str(error), tool=tool
            )

    async def converter_works(tool: str, paper: Paper) -> bool:
        """Run a converter on a known-good input after a crash.

        Args:
            tool: Converter that crashed.
            paper: Crashed paper, whose metadata builds the command.

        Returns:
            True if the converter works; False if the time budget ran out
            first, which shows nothing either way.

        Raises:
            InfrastructureError: The converter fails on the known-good input.
        """
        timeout = (
            timeout_seconds
            if stop_at is None
            else min(timeout_seconds, stop_at - loop.time())
        )
        if timeout <= 0:
            return False
        probe = workspace / "probe" / tool
        probe.mkdir(parents=True)
        if tool == _DOCLING_TOOL:
            input_format = "pdf"
            input_path = _PROBE_PDF
            output = probe
            produced = probe / f"{_PROBE_PDF.stem}.md"
        else:
            input_format = "html"
            input_path = probe / "probe.html"
            input_path.write_text(_PROBE_HTML, encoding="utf-8")
            output = produced = probe / "probe.md"
        command = command_for(
            paper.model_copy(update={"input_format": input_format}), input_path, output
        )
        try:
            await runner.run(command, timeout=timeout)
        except (ConverterCrashError, PaperError) as error:
            if stop_at is not None and loop.time() >= stop_at:
                return False
            raise InfrastructureError(
                f"{tool} failed on a known-good document: {error}"
            ) from error
        if not produced.exists():
            raise InfrastructureError(
                f"{tool} produced no output for a known-good document"
            )
        return True

    crashed_tools: dict[str, Paper] = {}
    tasks = {asyncio.create_task(convert_one(paper)): paper for paper in batch.papers}
    results: list[_PreparedConversion] = []
    interrupted: list[Paper] = []
    loop = asyncio.get_running_loop()
    stop_at = None if time_budget_seconds is None else loop.time() + time_budget_seconds

    try:
        pending = set(tasks)
        while pending:
            done, pending = await asyncio.wait(
                pending,
                timeout=None if stop_at is None else max(0.0, stop_at - loop.time()),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not done:
                interrupted.extend(tasks[task] for task in pending)
                await _cancel_pending(pending)
                break
            for task in done:
                try:
                    results.append(task.result())
                except InfrastructureError:
                    await _cancel_pending(pending)
                    raise
                except BaseException as error:
                    await _cancel_pending(pending)
                    raise InfrastructureError(
                        "unexpected converter task failure"
                    ) from error

        # A success proves only its own converter: pandoc working says nothing
        # about docling. Any other converter that crashed must pass a probe, so
        # a broken install cannot strike papers, however many crashed.
        proven = {r.tool for r in results if r.staged_output is not None}
        for tool in sorted(crashed_tools.keys() - proven):
            if not await converter_works(tool, crashed_tools[tool]):
                tool_crashes = [r for r in results if r.crashed and r.tool == tool]
                interrupted.extend(result.paper for result in tool_crashes)
                results = [result for result in results if result not in tool_crashes]

        succeeded = _promote_successes(results, root)
        failures = {
            identifier: list(attempts)
            for identifier, attempts in state.failures.items()
        }
        failed: list[PaperConversion] = []
        deferred: list[PaperConversion] = []
        promoted: list[Path] = []

        for result in results:
            if result.needs_pdf:
                continue
            if result.error is None:
                failures.pop(result.paper.identifier, None)
                continue
            # A rate limit says nothing about the paper: leave it pending
            # without a strike so a later run retries it.
            if result.deferred:
                deferred.append(
                    PaperConversion(paper=result.paper, output=None, error=result.error)
                )
                continue

            failed.append(
                PaperConversion(paper=result.paper, output=None, error=result.error)
            )
            attempts = [
                *failures.get(result.paper.identifier, []),
                FailureAttempt(occurred_at=now, error=result.error),
            ][-3:]
            if len(attempts) < 3:
                failures[result.paper.identifier] = attempts
                continue

            marker = expected_markdown(root, result.paper).with_suffix(".fixme.txt")
            write_fixme(
                marker,
                identifier=result.paper.identifier,
                latest_error=result.error,
                attempts=attempts,
            )
            promoted.append(marker)
            failures.pop(result.paper.identifier, None)

        return ConversionResult(
            succeeded=succeeded,
            failed=tuple(failed),
            deferred=tuple(deferred),
            interrupted=tuple(interrupted),
            needs_pdf=tuple(result.paper for result in results if result.needs_pdf),
            promoted=tuple(promoted),
            state=state.model_copy(update={"failures": failures}),
        )
    finally:
        _cleanup_workspace(workspace)


async def _download_bytes(url: str, timeout: float) -> bytes:
    return await RemoteDownloader().download(url, timeout)


def _materialized_name(paper: Paper, input_url: str) -> str:
    digest = hashlib.sha256(input_url.encode("utf-8")).hexdigest()[:12]
    slug = "".join(
        character if character.isalnum() else "-"
        for character in paper.identifier.casefold()
    ).strip("-")
    trimmed = "-".join(part for part in slug.split("-") if part)[:48] or "paper"
    return f"{trimmed}--{digest}"


def _default_suffix(paper: Paper) -> str:
    return {"html": ".html", "latex": ".tex", "pdf": ".pdf"}[paper.input_format]


def _batch_workspace(root: Path) -> Path:
    workspace = root / ".convert-batch" / uuid4().hex[:12]
    workspace.mkdir(parents=True, exist_ok=False)
    return workspace


def _staged_output_path(workspace: Path, paper: Paper) -> Path:
    path = workspace / "outputs" / expected_markdown(workspace, paper).name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _pdf_output_dir(workspace: Path, paper: Paper) -> Path:
    path = workspace / "docling" / expected_markdown(workspace, paper).stem
    path.mkdir(parents=True, exist_ok=True)
    return path


# Signs of a conversion made before figures were stored locally and arXiv
# equation tables were rewritten: a math fence wrapped in a table, or an image
# linked outside the paper's figures directory.
_OUTDATED_CONVERSION = (
    re.compile(r"````math"),
    re.compile(r"!\[[^\]]*\]\((?![^)\s]*\.figures/)[^)]*\)"),
)


def has_real_body(markdown: str) -> bool:
    """Whether converted markdown holds any text beyond headings and PDF stubs.

    Length is deliberately not a criterion: short papers are legitimate.

    Args:
        markdown: Converted paper, with or without front matter.

    Returns:
        False for empty output, headings alone (such as a lone "## Abstract"),
        image links or docling placeholders alone, or a LaTeXML article that
        only wraps a PDF include.
    """
    return re.search(r"\w", _body_text(markdown)) is not None


def _body_text(markdown: str) -> str:
    """Return converted markdown without front matter, markup and headings."""
    return _NON_BODY_LINE.sub(
        "", _NON_BODY_MARKUP.sub("", without_front_matter(markdown))
    )


def is_cleaner_conversion(retry: str, first: str) -> bool:
    """Whether a retry is the same paper with less damage than the first output.

    Fewer U+FFFD alone proves nothing, since empty output has none. The retry
    must also keep at least as many whole words, which rejects truncation, and
    no larger a share of word fragments, which rejects split words. On stored
    papers this keeps pdfium for arxiv-2603-25750 (recovered words) and rejects
    it for arxiv-2010-01703v2 (split words).

    Args:
        retry: Markdown from the second conversion.
        first: Markdown from the first conversion.

    Returns:
        True if the retry should replace the first output.
    """
    retry_body, first_body = _body_text(retry), _body_text(first)
    retry_words, retry_fragments = _token_counts(retry_body)
    first_words, first_fragments = _token_counts(first_body)
    return (
        has_real_body(retry)
        and retry_body.count("\ufffd") < first_body.count("\ufffd")
        # With no whole word in the first output there is no fragment share to
        # compare against, so the retry cannot be shown to be cleaner.
        and first_words > 0
        and retry_words >= first_words
        # Cross-multiplied shares, so neither word count is a divisor.
        and retry_fragments * first_words <= first_fragments * retry_words
    )


def _token_counts(body: str) -> tuple[int, int]:
    """Count whole words and word fragments from one tokenization."""
    lengths = [len(token) for token in _WORD_TOKEN.findall(body)]
    return (
        sum(length >= _WHOLE_WORD_LETTERS for length in lengths),
        sum(length <= _WORD_FRAGMENT_LETTERS for length in lengths),
    )


def is_garbled(markdown: str) -> bool:
    """Whether converted markdown has lost a visible share of its characters.

    Args:
        markdown: Converted paper, with or without front matter.

    Returns:
        True if U+FFFD makes up at least GARBLED_CHARACTER_SHARE of the body.
    """
    body = without_front_matter(markdown)
    return bool(body) and body.count("\ufffd") / len(body) >= GARBLED_CHARACTER_SHARE


def requeue_outdated_conversions(root: Path, papers: Sequence[Paper]) -> list[Path]:
    """Delete outdated conversions so the next nightly run redoes them.

    Args:
        root: Repository root.
        papers: Inventory papers.

    Returns:
        Markdown files removed; their figure directories are removed too.
    """
    removed: list[Path] = []
    for paper in papers:
        markdown = expected_markdown(root, paper)
        if not markdown.exists():
            continue
        text = markdown.read_text(encoding="utf-8")
        if any(pattern.search(text) for pattern in _OUTDATED_CONVERSION):
            markdown.unlink()
            shutil.rmtree(expected_figures(root, paper), ignore_errors=True)
            removed.append(markdown)
    return removed


def write_figure(payload: bytes, path: Path) -> bool:
    """Save an image as downscaled WebP; False when it cannot be decoded.

    Decoding is forced up front so an unsupported, truncated or oversized
    image drops only that figure, while failing to write the WebP still
    stops the run.
    """
    try:
        image = Image.open(BytesIO(payload))
        image.load()
    # UnidentifiedImageError and truncation are both OSErrors. Corrupt headers
    # raise the others: ValueError and SyntaxError from PNG, OverflowError from
    # JPEG 2000.
    except (
        OSError,
        ValueError,
        SyntaxError,
        OverflowError,
        Image.DecompressionBombError,
    ):
        return False
    with image:
        image.thumbnail((FIGURE_MAX_PIXELS, FIGURE_MAX_PIXELS))
        path.parent.mkdir(parents=True, exist_ok=True)
        image.convert("RGBA" if "A" in image.getbands() else "RGB").save(
            path, "WEBP", quality=FIGURE_WEBP_QUALITY
        )
    return True


def localize_inline_figures(markdown: Path, figures: Path) -> None:
    """Write images embedded as data URIs to figures and relink the markdown.

    arXiv inlines some pictures (TikZ drawings, logos) as SVG, which pandoc
    writes as data URIs that GitHub does not display. SVG is kept as is,
    raster images are recompressed, and undecodable ones are dropped.
    """
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        try:
            payload = base64.b64decode(match.group(3), validate=True)
        except binascii.Error:
            return ""
        if match.group(2) == "svg+xml":
            target = figures / f"inline-{count}.svg"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        else:
            target = figures / f"inline-{count}.webp"
            if not write_figure(payload, target):
                return ""
        return f"![{match.group(1)}]({figures.name}/{target.name})"

    text = markdown.read_text(encoding="utf-8")
    markdown.write_text(_DATA_IMAGE.sub(replace, text), encoding="utf-8")


def localize_pdf_figures(markdown: Path, figures: Path) -> None:
    """Move docling's exported images into figures and relink the markdown.

    Docling writes images to "<name>_artifacts" beside the markdown and links
    them by absolute path. Images that cannot be decoded are dropped along
    with their links.
    """
    text = markdown.read_text(encoding="utf-8")
    artifacts = markdown.with_name(f"{markdown.stem}_artifacts")
    for index, image in enumerate(sorted(artifacts.glob("*")), start=1):
        target = figures / f"figure-{index}.webp"
        link = re.compile(rf"(!\[[^\]]*\]\()[^)]*{re.escape(image.name)}\)")
        if write_figure(image.read_bytes(), target):
            text = link.sub(rf"\g<1>{figures.name}/{target.name})", text)
        else:
            text = link.sub("", text)
    markdown.write_text(text, encoding="utf-8")


def _promote_successes(
    results: Sequence[_PreparedConversion], root: Path
) -> tuple[PaperConversion, ...]:
    succeeded: list[PaperConversion] = []
    for result in results:
        if result.error is not None or result.staged_output is None:
            continue
        output = expected_markdown(root, result.paper)
        result.staged_output.write_text(
            with_front_matter(
                result.paper, result.staged_output.read_text(encoding="utf-8")
            ),
            encoding="utf-8",
        )
        _atomic_move(result.staged_output, output)
        # A conversion replaces the paper's figures, including stale ones.
        figures = expected_figures(root, result.paper)
        shutil.rmtree(figures, ignore_errors=True)
        staged_figures = result.staged_output.with_suffix(".figures")
        if staged_figures.exists():
            staged_figures.replace(figures)
        succeeded.append(PaperConversion(paper=result.paper, output=output, error=None))
    return tuple(succeeded)


def write_fixme(
    path: Path,
    *,
    identifier: str,
    latest_error: str,
    attempts: list[FailureAttempt],
) -> None:
    """Write the marker that blocks a paper from conversion until removed."""
    _atomic_write_text(
        path,
        "\n".join(
            [
                f"paper: {identifier}",
                f"latest_error: {latest_error}",
                *(
                    f"attempt: {attempt.occurred_at.isoformat()} {attempt.error}"
                    for attempt in attempts
                ),
            ]
        )
        + "\n",
    )


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _atomic_move(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    source.replace(destination)


async def _cancel_pending(tasks: set[asyncio.Task[_PreparedConversion]]) -> None:
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


def _cleanup_workspace(workspace: Path) -> None:
    shutil.rmtree(workspace, ignore_errors=True)
    try:
        workspace.parent.rmdir()
    except OSError:
        pass
