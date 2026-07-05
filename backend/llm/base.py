"""Provider-agnostic interface for LLM-driven transformations.

Keeping this abstraction means the rest of the codebase never imports a
specific vendor SDK; swapping providers is a single env-var + factory change.

`complete()` is the low-level primitive (system + user -> raw text); higher
layers (llm/service.py) build the prompts and parse/validate the output, so the
same providers serve every transformation mode (replace / extract / transform).
"""
from abc import ABC, abstractmethod


class RegexGenerator(ABC):
    @abstractmethod
    def complete(self, system: str, user: str) -> str:
        """Send a system + user prompt to the model and return raw text.

        Implementations map provider auth/rate-limit errors to
        ProviderUnavailable / TransientError so the fallback chain works.
        """
        raise NotImplementedError

    def generate(self, nl_prompt: str, feedback: str | None = None) -> str:
        """Convenience: NL -> a single cleaned regex (match/replace mode)."""
        from .extract import extract_pattern
        from .prompts import build_messages

        messages = build_messages(nl_prompt, feedback)
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user = next((m["content"] for m in messages if m["role"] == "user"), "")
        return extract_pattern(self.complete(system, user))
