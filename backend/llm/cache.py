"""Redis cache for LLM output.

Keyed by (kind, provider, model, natural-language prompt) so output produced by
one model/operation never serves a different one. `kind` separates the
transformation modes (regex / extract / transform). Identical prompts to the
same model+operation skip the LLM, as required by the brief.
"""
import hashlib

from django.core.cache import cache
from django.conf import settings


def _key(kind: str, nl_prompt: str, provider: str, model: str) -> str:
    basis = f"{kind}|{provider}|{model}|{nl_prompt.strip().lower()}"
    digest = hashlib.sha256(basis.encode("utf-8")).hexdigest()
    return f"llm:{digest}"


def get_cached(kind: str, nl_prompt: str, provider: str, model: str):
    return cache.get(_key(kind, nl_prompt, provider, model))


def set_cached(kind: str, nl_prompt: str, provider: str, model: str, value: str):
    cache.set(_key(kind, nl_prompt, provider, model), value, timeout=settings.LLM_CACHE_TTL_SECONDS)
