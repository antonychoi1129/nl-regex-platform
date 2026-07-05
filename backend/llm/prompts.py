"""Prompt construction + parsing for the three LLM-driven transformations.

- match/replace : NL -> one regex (applied with regexp_replace + a user value)
- extract       : NL -> one regex with a capture group (regexp_extract -> column)
- transform     : NL -> regex + replacement template (regexp_replace, mask/reformat)

We ask for raw, single-purpose output (no prose/fences) because free-tier models
are chatty; server-side extraction/validation is the real guarantee.
"""
import re

# ── match / replace ────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a precise regex generator for Apache Spark.
Convert the user's natural-language description into ONE regular expression.

Output format (critical):
- Respond with the raw regex pattern and NOTHING else.
- No explanation, no prose, no words like "is" or "the pattern".
- No surrounding quotes. No backticks. No code fences. No "regex:" label.
- A single line only. The entire response must be the pattern itself.

Correctness:
- The regex MUST be valid for java.util.regex (Spark's regexp_replace engine).
- Prefer explicit, bounded patterns over greedy catch-alls.
- Do NOT use nested unbounded quantifiers like (a+)+ that risk catastrophic
  backtracking.
- Do not anchor to the whole string unless the description requires it.

"""

# ── extract (capture group) ────────────────────────────────────────────
SYSTEM_PROMPT_EXTRACT = """You are a precise regex generator for Apache Spark's
regexp_extract. Convert the user's description into ONE regular expression that
contains EXACTLY ONE capture group () around the substring to extract.

Output format (critical):
- Respond with the raw regex pattern and NOTHING else.
- No explanation, no quotes, no backticks, no code fences. Single line only.
- Valid for java.util.regex. No nested unbounded quantifiers like (a+)+.

"""

# ── transform (pattern + replacement) ──────────────────────────────────
SYSTEM_PROMPT_TRANSFORM = """You convert a natural-language data-transformation
request into a regex find-and-replace for Apache Spark (java.util.regex /
regexp_replace). Use capture groups and backreferences ($1, $2, ...) so the
replacement can reformat or mask the matched text.

Output EXACTLY two lines and NOTHING else (no prose, quotes, backticks, fences):
PATTERN=<the regex, with capture groups as needed>
REPLACEMENT=<the replacement string, using $1, $2 for captured groups>

Rules:
- Valid for java.util.regex. No nested unbounded quantifiers like (a+)+.
- The replacement is a literal template; reference captures as $1, $2.
- Prefer a lookahead over counting when you must preserve trailing characters,
  so the pattern works for variable-length inputs.

"""


def _user_msg(nl_prompt: str, feedback: str | None) -> str:
    user = f'Request: "{nl_prompt}"'
    if feedback:
        user += (
            f"\n\nYour previous answer was rejected: {feedback}\n"
            "Return a corrected answer that fixes this, in the required format."
        )
    return user


def build_messages(nl_prompt: str, feedback: str | None = None):
    """Match/replace mode — returns OpenAI-style [system, user]."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _user_msg(nl_prompt, feedback)},
    ]


def build_extract_messages(nl_prompt: str, feedback: str | None = None):
    return [
        {"role": "system", "content": SYSTEM_PROMPT_EXTRACT},
        {"role": "user", "content": _user_msg(nl_prompt, feedback)},
    ]


def build_transform_messages(nl_prompt: str, feedback: str | None = None):
    return [
        {"role": "system", "content": SYSTEM_PROMPT_TRANSFORM},
        {"role": "user", "content": _user_msg(nl_prompt, feedback)},
    ]


_BACKTICKS = "`'\""


def _unwrap(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in _BACKTICKS:
        value = value[1:-1]
    return value.strip()


def parse_transform(text: str):
    """Parse the two-line PATTERN=/REPLACEMENT= response. Returns (pattern, repl)."""
    text = (text or "").strip()
    # Drop a surrounding code fence if present.
    if text.startswith("```"):
        text = "\n".join(ln for ln in text.splitlines() if not ln.startswith("```"))

    pattern = replacement = None
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"(?i)^pattern\s*=", s):
            pattern = _unwrap(s.split("=", 1)[1])
        elif re.match(r"(?i)^replacement\s*=", s):
            replacement = _unwrap(s.split("=", 1)[1])
    return pattern, replacement
