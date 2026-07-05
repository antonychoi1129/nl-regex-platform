"""Provider routing + fallback-chain tests (no real LLM calls)."""
from unittest import mock

import pytest
from django.test import override_settings

from llm import service
from llm.registry import resolve_chain
from tasks.exceptions import PermanentError, ProviderUnavailable, TransientError


@override_settings(
    LLM_FALLBACK_CHAIN=["anthropic", "openrouter"],
    LLM_PROVIDER="anthropic",
    ANTHROPIC_API_KEY="x",
    OPENROUTER_API_KEY="x",
)
def test_resolve_chain_default():
    assert resolve_chain() == ["anthropic", "openrouter"]


@override_settings(
    LLM_FALLBACK_CHAIN=["anthropic", "openrouter"],
    ANTHROPIC_API_KEY="x",
    OPENROUTER_API_KEY="",  # no key -> skipped
)
def test_resolve_chain_skips_unconfigured():
    assert resolve_chain() == ["anthropic"]


def test_resolve_chain_pinned():
    assert resolve_chain("openrouter") == ["openrouter"]


# ── _run_chain semantics ───────────────────────────────────────────────
@override_settings(LLM_FALLBACK_CHAIN=["a", "b"], ANTHROPIC_API_KEY="x")
def test_run_chain_falls_through_transient(monkeypatch):
    monkeypatch.setattr(service, "resolve_chain", lambda p: ["a", "b"])
    calls = []

    def attempt(name):
        calls.append(name)
        if name == "a":
            raise TransientError("rate limited")
        return ("ok", name, "m")

    assert service._run_chain(None, attempt) == ("ok", "b", "m")
    assert calls == ["a", "b"]


def test_run_chain_falls_through_auth(monkeypatch):
    monkeypatch.setattr(service, "resolve_chain", lambda p: ["a", "b"])

    def attempt(name):
        if name == "a":
            raise ProviderUnavailable("invalid key")
        return ("ok", name, "m")

    assert service._run_chain(None, attempt)[1] == "b"


def test_run_chain_all_transient_raises_transient(monkeypatch):
    monkeypatch.setattr(service, "resolve_chain", lambda p: ["a", "b"])
    with pytest.raises(TransientError):
        service._run_chain(None, lambda n: (_ for _ in ()).throw(TransientError("down")))


def test_run_chain_all_unavailable_raises_permanent(monkeypatch):
    monkeypatch.setattr(service, "resolve_chain", lambda p: ["a", "b"])
    with pytest.raises(PermanentError):
        service._run_chain(None, lambda n: (_ for _ in ()).throw(ProviderUnavailable("401")))


# ── end-to-end generate_regex with a mocked generator ──────────────────
@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    LLM_FALLBACK_CHAIN=["gemini"],
    GEMINI_API_KEY="x",
)
def test_generate_regex_validates_and_returns(monkeypatch):
    fake = mock.Mock()
    fake.model = "gemini-x"
    fake.complete.return_value = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,7}"
    monkeypatch.setattr(service, "get_generator", lambda p, m: fake)

    pattern, provider, model = service.generate_regex("find emails")
    assert "@" in pattern and provider == "gemini" and model == "gemini-x"


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    LLM_FALLBACK_CHAIN=["gemini"],
    GEMINI_API_KEY="x",
)
def test_generate_transform_parses_pattern_and_replacement(monkeypatch):
    fake = mock.Mock()
    fake.model = "gemini-x"
    fake.complete.return_value = "PATTERN=\\d(?=\\d{4})\nREPLACEMENT=*"
    monkeypatch.setattr(service, "get_generator", lambda p, m: fake)

    pattern, replacement, provider, model = service.generate_transform("mask card")
    assert pattern == r"\d(?=\d{4})"
    assert replacement == "*"
