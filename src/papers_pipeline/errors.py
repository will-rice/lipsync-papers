"""Explicit error types for the papers pipeline."""


class PipelineError(RuntimeError):
    """Base class for explicit pipeline failures."""


class ConfigError(PipelineError):
    """Configuration cannot safely run."""


class InfrastructureError(PipelineError):
    """Shared infrastructure cannot safely continue."""


class SourceUnavailableError(InfrastructureError):
    """A paper source's API could not be used this run; other sources can."""


class ConverterCrashError(InfrastructureError):
    """A converter died without naming a cause.

    It aborts like any infrastructure failure unless convert_batch shows the
    converter still works, which makes the crash that one paper's failure.
    """


class PaperError(PipelineError):
    """One paper failed without invalidating unrelated work."""


class TransientError(PaperError):
    """A request failed in a way a later run may not repeat.

    A network failure or an HTTP 5xx says nothing about whether the resource
    exists, so it fails the paper for this run rather than dropping a figure.
    """


class RateLimitedError(PaperError):
    """A paper's host refused the request (HTTP 429); retry in a later run.

    Attributes:
        url: The URL that was refused, which may be a redirect hop rather than
            the paper's own link, so a retry can resume from it.
    """

    def __init__(self, message: str, *, url: str) -> None:
        super().__init__(message)
        self.url = url
