"""Google Gemini-backed generator (official `google-genai` SDK).

Uses Gemini Flash by default — Google's free-tier model. Thinking is disabled
because Gemini 2.5/3.x think by default and thinking tokens count against
max_output_tokens, which truncated short outputs mid-pattern.
"""
import logging

from django.conf import settings
from google import genai
from google.genai import errors, types

from tasks.exceptions import ProviderUnavailable, TransientError

from .base import RegexGenerator

logger = logging.getLogger(__name__)


class GeminiRegexGenerator(RegexGenerator):
    def __init__(self, model: str | None = None):
        self.model = model or settings.GEMINI_MODEL
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY or None)

    def complete(self, system: str, user: str) -> str:
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0,
                    max_output_tokens=512,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in (401, 403):
                raise ProviderUnavailable(f"Gemini auth failed ({code}): {exc}") from exc
            if code == 429 or (code and code >= 500):
                raise TransientError(f"Gemini rate-limited or upstream error {code}: {exc}") from exc
            raise

        return resp.text or ""
