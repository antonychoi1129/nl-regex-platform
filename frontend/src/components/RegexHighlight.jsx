/**
 * The signature element: a generated regex rendered as a syntax-highlighted
 * "specimen". Each token class — character class, quantifier, group, anchor,
 * escape — gets its own hue, so the machine pattern reads as the subject's own
 * material rather than a plain grey string.
 *
 * A pragmatic tokenizer (not a full java.util.regex parser) — enough to give
 * the pattern visual structure.
 */
function tokenize(src) {
  const tokens = [];
  let i = 0;
  const push = (cls, text) => tokens.push({ cls, text });

  while (i < src.length) {
    const ch = src[i];

    // Escape sequence: \d \. \b \w ...
    if (ch === "\\" && i + 1 < src.length) {
      push("rx-escape", src.slice(i, i + 2));
      i += 2;
      continue;
    }

    // Character class [...] — scan to the closing ], honouring \] escapes.
    if (ch === "[") {
      let j = i + 1;
      while (j < src.length && src[j] !== "]") {
        if (src[j] === "\\") j++;
        j++;
      }
      push("rx-class", src.slice(i, Math.min(j + 1, src.length)));
      i = j + 1;
      continue;
    }

    // Quantifier braces {n} {n,} {n,m}
    if (ch === "{") {
      let j = i + 1;
      while (j < src.length && src[j] !== "}") j++;
      push("rx-quant", src.slice(i, Math.min(j + 1, src.length)));
      i = j + 1;
      continue;
    }

    if ("+*?".includes(ch)) {
      push("rx-quant", ch);
      i++;
      continue;
    }

    if ("()|".includes(ch)) {
      push("rx-group", ch);
      i++;
      continue;
    }

    if ("^$".includes(ch)) {
      push("rx-anchor", ch);
      i++;
      continue;
    }

    push("rx-lit", ch);
    i++;
  }
  return tokens;
}

export function RegexHighlight({ pattern }) {
  if (!pattern) return null;
  return (
    <code className="rx">
      {tokenize(pattern).map((t, idx) => (
        <span key={idx} className={t.cls}>
          {t.text}
        </span>
      ))}
    </code>
  );
}

/** Replacement templates: colour the $1 / $2 backreferences. */
export function ReplacementHighlight({ value }) {
  if (value === "" || value == null) return <code className="rx rx-empty">(empty)</code>;
  const parts = String(value).split(/(\$\d+)/g);
  return (
    <code className="rx">
      {parts.map((p, idx) =>
        /^\$\d+$/.test(p) ? (
          <span key={idx} className="rx-group">
            {p}
          </span>
        ) : (
          <span key={idx} className="rx-lit">
            {p}
          </span>
        )
      )}
    </code>
  );
}
