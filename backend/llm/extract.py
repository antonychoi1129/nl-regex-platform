"""Extract a bare regex from an LLM response.

Models (especially chatty ones) wrap the pattern in code fences, inline
backticks, or prose like "`<regex>` is the pattern" despite being told to
return only the regex. A contaminated pattern often still *compiles* — so it
passes validation but matches nothing. This extractor is the real safety net:
pull the pattern out before validation, regardless of how the model dressed it.
"""
import re

_FENCE = re.compile(r"```[a-zA-Z]*\s*(.*?)```", re.DOTALL)
_INLINE = re.compile(r"`([^`]+)`")


def extract_pattern(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return text

    # 1. ```fenced``` block -> its contents (models put the full regex here).
    m = _FENCE.search(text)
    if m:
        text = m.group(1).strip()
    else:
        # 2. `inline backticks` -> the LONGEST delimited span. Chatty models may
        #    show a fragment first ("a class like `[A-Za-z]`") and the full
        #    pattern later; the full regex is reliably the longest span.
        spans = _INLINE.findall(text)
        if spans:
            text = max(spans, key=len).strip()

    # 3. A regex is single-line; drop any trailing prose lines.
    if text:
        text = text.splitlines()[0].strip()

    # 4. Strip a single pair of surrounding quotes.
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]

    return text.strip()
