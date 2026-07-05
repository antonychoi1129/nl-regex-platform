"""Anthropic-backed generator (official `anthropic` SDK).

Uses Claude Haiku 4.5 by default — the cheapest, fastest Claude model. No
`effort` parameter (it 400s on Haiku) and no thinking config is needed for a
small, well-specified call.
"""
import logging

import anthropic
from django.conf import settings

from tasks.exceptions import ProviderUnavailable, TransientError

from .base import RegexGenerator

logger = logging.getLogger(__name__)


class AnthropicRegexGenerator(RegexGenerator):
    def __init__(self, model: str | None = None):
        self.model = model or settings.ANTHROPIC_MODEL
        self.client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY or None)

    def complete(self, system: str, user: str) -> str:
        try:
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=512,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ProviderUnavailable(f"Anthropic auth failed: {exc}") from exc
        except (anthropic.RateLimitError, anthropic.APIConnectionError) as exc:
            raise TransientError(f"LLM rate-limited or unreachable: {exc}") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise TransientError(f"LLM upstream error {exc.status_code}: {exc}") from exc
            raise

        return next((b.text for b in resp.content if b.type == "text"), "")
