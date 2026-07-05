"""Error taxonomy that drives retry behaviour.

TransientError -> retried with backoff (rate limits, cluster warm-up).
PermanentError -> failed immediately (invalid/unsafe regex, bad user input).
"""


class TransientError(Exception):
    """Recoverable; worth retrying (e.g. LLM 429/529, Spark master not ready)."""


class PermanentError(Exception):
    """Non-recoverable; fail the job without retry (e.g. unsafe regex)."""


class ProviderUnavailable(PermanentError):
    """A provider can't be used (bad/missing key, 401/403).

    Within the fallback chain this means "skip to the next provider"; if every
    provider is unavailable it surfaces as a PermanentError (no pointless
    Celery retries on an auth problem that won't fix itself).
    """
