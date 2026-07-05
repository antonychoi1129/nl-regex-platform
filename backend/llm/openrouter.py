"""OpenRouter-backed generator (OpenAI-compatible wire format)."""
import logging

from django.conf import settings
from openai import APIError, APITimeoutError, OpenAI, RateLimitError

from tasks.exceptions import ProviderUnavailable, TransientError

from .base import RegexGenerator

logger = logging.getLogger(__name__)


class OpenRouterRegexGenerator(RegexGenerator):
    def __init__(self, model: str | None = None):
        self.model = model or settings.OPENROUTER_MODEL
        self.client = OpenAI(
            base_url=settings.OPENROUTER_BASE_URL,
            api_key=settings.OPENROUTER_API_KEY,
        )

    def complete(self, system: str, user: str) -> str:
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0,
                max_tokens=512,
            )
        except (RateLimitError, APITimeoutError) as exc:
            raise TransientError(f"LLM rate-limited or timed out: {exc}") from exc
        except APIError as exc:
            status = getattr(exc, "status_code", None)
            if status in (401, 402, 403):
                raise ProviderUnavailable(f"OpenRouter auth/credit error {status}: {exc}") from exc
            if status is not None and status >= 500:
                raise TransientError(f"LLM upstream error {status}: {exc}") from exc
            raise

        return resp.choices[0].message.content or ""
