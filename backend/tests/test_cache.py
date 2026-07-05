"""Cache-keying tests using Django's locmem cache (no Redis needed)."""
from django.test import override_settings

from llm import cache


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
)
def test_roundtrip_and_normalisation():
    cache.set_cached("match", "Find Emails", "gemini", "gemini-2.0-flash", r"\S+@\S+")
    # Same prompt, different case/whitespace, same kind/provider/model -> hit.
    assert (
        cache.get_cached("match", "  find emails ", "gemini", "gemini-2.0-flash")
        == r"\S+@\S+"
    )
    # Different prompt, kind, provider, or model -> miss.
    assert cache.get_cached("match", "other", "gemini", "gemini-2.0-flash") is None
    assert cache.get_cached("extract", "Find Emails", "gemini", "gemini-2.0-flash") is None
    assert cache.get_cached("match", "Find Emails", "anthropic", "gemini-2.0-flash") is None
