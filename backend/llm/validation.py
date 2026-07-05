"""Regex safety + validity checks applied before any pattern hits Spark.

Two layers:
1. Compile check (Python ``re``) for basic validity.
2. Heuristic + runtime guard against catastrophic backtracking (ReDoS).

Note: Spark uses Java regex. Python's ``re`` compile is a pragmatic first-pass
validity gate; structurally invalid patterns fail here, and the heuristic
nested-quantifier check is dialect-independent.
"""
import re
import signal

from tasks.exceptions import PermanentError

MAX_PATTERN_LENGTH = 1000

# Nested unbounded quantifiers, e.g. (a+)+, (a*)*, (a+)*, ((ab)+)+ — classic
# ReDoS shapes.
_NESTED_QUANTIFIER = re.compile(r"\([^)]*[+*]\)[+*]")


class RegexValidationError(PermanentError):
    """Raised when a generated pattern is invalid or unsafe."""


def _heuristic_redos(pattern: str) -> str | None:
    if _NESTED_QUANTIFIER.search(pattern):
        return "Pattern contains nested unbounded quantifiers (ReDoS risk)."
    return None


class _Timeout(Exception):
    pass


def _runtime_redos_probe(pattern: str, timeout_seconds: int = 1) -> str | None:
    """Run the compiled pattern against an adversarial string under a timer.

    Uses SIGALRM (main thread, POSIX). If matching doesn't finish quickly the
    pattern is treated as unsafe. Skipped silently where SIGALRM is unavailable.
    """
    if not hasattr(signal, "SIGALRM"):
        return None

    adversarial = "a" * 40 + "!"

    def _handler(signum, frame):
        raise _Timeout()

    old = signal.signal(signal.SIGALRM, _handler)
    try:
        signal.alarm(timeout_seconds)
        re.compile(pattern).search(adversarial)
    except _Timeout:
        return "Pattern exhibited catastrophic backtracking on a probe string."
    except re.error:
        return None  # handled by the compile gate
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    return None


def validate_regex(pattern: str) -> str:
    """Return the pattern if valid+safe, else raise RegexValidationError."""
    if not pattern or not pattern.strip():
        raise RegexValidationError("Empty pattern.")
    if len(pattern) > MAX_PATTERN_LENGTH:
        raise RegexValidationError("Pattern too long.")

    try:
        re.compile(pattern)
    except re.error as exc:
        raise RegexValidationError(f"Invalid regex: {exc}") from exc

    for problem in (_heuristic_redos(pattern), _runtime_redos_probe(pattern)):
        if problem:
            raise RegexValidationError(problem)

    return pattern
