"""Unit tests for regex validation + ReDoS guards (no Spark/LLM needed)."""
import pytest

from llm.validation import RegexValidationError, validate_regex


def test_accepts_valid_email_regex():
    pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,7}\b"
    assert validate_regex(pattern) == pattern


@pytest.mark.parametrize(
    "bad",
    [
        "",            # empty
        "[unclosed",   # invalid syntax
        "(a+)+",       # nested unbounded quantifier (ReDoS)
        "(a*)*",       # nested unbounded quantifier (ReDoS)
    ],
)
def test_rejects_bad_patterns(bad):
    with pytest.raises(RegexValidationError):
        validate_regex(bad)


def test_rejects_overlong_pattern():
    with pytest.raises(RegexValidationError):
        validate_regex("a" * 2000)
