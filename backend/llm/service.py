"""Public entry points: NL -> validated, cached transformation spec.

Three modes, all sharing one provider fallback chain:
- generate_regex(mode="match")   -> a regex for regexp_replace
- generate_regex(mode="extract") -> a regex with a capture group for regexp_extract
- generate_transform()           -> (pattern, replacement) for regexp_replace

Routing: a job may pin a provider; otherwise providers are tried in the
configured chain, falling through on transient/unavailable failures.

Each returns the resolved provider + model so the caller can record what ran.
"""
import json
import logging

from tasks.exceptions import PermanentError, ProviderUnavailable, TransientError

from . import cache
from .extract import extract_pattern
from .prompts import (
    build_extract_messages,
    build_messages,
    build_transform_messages,
    parse_transform,
)
from .registry import get_generator, resolve_chain
from .validation import RegexValidationError, validate_regex

logger = logging.getLogger(__name__)


def _run_chain(provider, attempt):
    """Try providers in order; `attempt(provider)` returns a result or raises.

    Falls through on TransientError / ProviderUnavailable; fails fast on other
    PermanentError (e.g. invalid regex — the same on every provider).
    """
    chain = resolve_chain(provider)
    last_transient = last_unavailable = None
    for name in chain:
        try:
            return attempt(name)
        except ProviderUnavailable as exc:
            logger.warning("Provider '%s' unavailable: %s; falling back.", name, exc)
            last_unavailable = exc
        except TransientError as exc:
            logger.warning("Provider '%s' transient failure: %s; falling back.", name, exc)
            last_transient = exc
    if last_transient:
        raise last_transient
    if last_unavailable:
        raise last_unavailable
    raise PermanentError(
        "No LLM provider configured. Set an API key (GEMINI_API_KEY, "
        "ANTHROPIC_API_KEY, or OPENROUTER_API_KEY)."
    )


def _messages_to_sys_user(messages):
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    user = next((m["content"] for m in messages if m["role"] == "user"), "")
    return system, user


def generate_regex(nl_prompt, provider=None, model=None, mode="match"):
    """NL -> validated regex. Returns (pattern, provider_used, model_used).

    mode="match"   : plain pattern (for regexp_replace)
    mode="extract" : pattern with one capture group (for regexp_extract)
    """
    builder = build_extract_messages if mode == "extract" else build_messages

    def attempt(name):
        gen = get_generator(name, model)
        resolved = getattr(gen, "model", model or "")

        cached = cache.get_cached(mode, nl_prompt, name, resolved)
        if cached:
            logger.info("Cache hit (%s %s/%s).", mode, name, resolved)
            return cached, name, resolved

        system, user = _messages_to_sys_user(builder(nl_prompt))
        candidate = extract_pattern(gen.complete(system, user))
        logger.info("LLM candidate (%s %s/%s): %r", mode, name, resolved, candidate)
        try:
            pattern = validate_regex(candidate)
        except RegexValidationError as first:
            system, user = _messages_to_sys_user(builder(nl_prompt, feedback=str(first)))
            pattern = validate_regex(extract_pattern(gen.complete(system, user)))

        cache.set_cached(mode, nl_prompt, name, resolved, pattern)
        return pattern, name, resolved

    return _run_chain(provider, attempt)


def generate_transform(nl_prompt, provider=None, model=None):
    """NL -> (pattern, replacement). Returns (pattern, replacement, provider, model)."""

    def attempt(name):
        gen = get_generator(name, model)
        resolved = getattr(gen, "model", model or "")

        cached = cache.get_cached("transform", nl_prompt, name, resolved)
        if cached:
            data = json.loads(cached)
            logger.info("Cache hit (transform %s/%s).", name, resolved)
            return data["pattern"], data["replacement"], name, resolved

        def call(feedback=None):
            system, user = _messages_to_sys_user(build_transform_messages(nl_prompt, feedback))
            return parse_transform(gen.complete(system, user))

        pattern, replacement = call()
        logger.info("Transform candidate (%s/%s): %r -> %r", name, resolved, pattern, replacement)
        if not pattern or replacement is None:
            pattern2, replacement2 = call(feedback="Output the two required lines PATTERN= and REPLACEMENT=.")
            pattern, replacement = pattern2, replacement2
        if not pattern or replacement is None:
            raise PermanentError("LLM did not return a PATTERN/REPLACEMENT pair.")

        try:
            pattern = validate_regex(pattern)
        except RegexValidationError as first:
            pattern, replacement = call(feedback=str(first))
            pattern = validate_regex(pattern or "")

        cache.set_cached(
            "transform", nl_prompt, name, resolved,
            json.dumps({"pattern": pattern, "replacement": replacement}),
        )
        return pattern, replacement, name, resolved

    return _run_chain(provider, attempt)
