"""Provider registry — the single place that maps a provider name to a
RegexGenerator. Adding a provider is one entry here; nothing else changes.

Generators are imported lazily so a missing optional dependency (e.g. `openai`
for OpenRouter) never breaks the default path.
"""
from django.conf import settings

from tasks.exceptions import PermanentError


def _gemini(model=None):
    from .gemini_client import GeminiRegexGenerator

    return GeminiRegexGenerator(model=model)


def _anthropic(model=None):
    from .anthropic_client import AnthropicRegexGenerator

    return AnthropicRegexGenerator(model=model)


def _openrouter(model=None):
    from .openrouter import OpenRouterRegexGenerator

    return OpenRouterRegexGenerator(model=model)


_PROVIDERS = {
    "gemini": _gemini,
    # "anthropic": _anthropic,
    # "openrouter": _openrouter,
}

# A provider is "configured" only if its API key is set. Unconfigured providers
# are skipped by the fallback chain so a missing key never fails a job that has
# another working provider available.
_KEY_SETTING = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def is_configured(provider: str) -> bool:
    return bool(getattr(settings, _KEY_SETTING.get(provider, ""), ""))


def available_providers():
    """Providers that have an API key configured (what the UI should offer)."""
    return sorted(p for p in _PROVIDERS if is_configured(p))


def get_generator(provider=None, model=None):
    """Return a RegexGenerator for `provider` (defaults to settings.LLM_PROVIDER)."""
    name = (provider or settings.LLM_PROVIDER or "anthropic").lower()
    factory = _PROVIDERS.get(name)
    if factory is None:
        raise PermanentError(
            f"Unknown LLM provider '{name}'. Available: {available_providers()}"
        )
    return factory(model)


def resolve_chain(provider=None):
    """Ordered providers to try.

    If a job pins a provider, try only that one. Otherwise use the configured
    fallback chain — de-duplicated, and filtered to providers that actually
    have an API key set (so a key-less provider never blocks the chain).
    """
    if provider:
        return [provider.lower()]
    chain = [p.strip().lower() for p in settings.LLM_FALLBACK_CHAIN if p.strip()]
    seen, ordered = set(), []
    for name in chain:
        if name in _PROVIDERS and name not in seen and is_configured(name):
            seen.add(name)
            ordered.append(name)
    return ordered or [settings.LLM_PROVIDER]
