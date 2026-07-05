"""Tests for pulling a bare regex out of chatty LLM responses."""
import pytest

from llm.extract import extract_pattern

EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,7}"


@pytest.mark.parametrize(
    "raw",
    [
        EMAIL,                                   # already clean
        f"`{EMAIL}`",                            # inline backticks
        f"`{EMAIL}` is the pattern for emails",  # the bug we hit
        f"```\n{EMAIL}\n```",                    # bare code fence
        f"```regex\n{EMAIL}\n```",               # language-tagged fence
        f'"{EMAIL}"',                            # double-quoted
        f"{EMAIL}\nThis matches email addresses.",  # trailing prose line
        f"a class like `[A-Za-z]` then the full pattern `{EMAIL}`",  # fragment-first
    ],
)
def test_extracts_clean_pattern(raw):
    assert extract_pattern(raw) == EMAIL


def test_empty():
    assert extract_pattern("") == ""
    assert extract_pattern(None) == ""
