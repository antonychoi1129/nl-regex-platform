/**
 * Parse natural language input into structured job parameters.
 * Returns { success, column, operation, prompt, replacement, error, hints }
 *
 * Success cases (80%):
 *   "Find emails in Email column and replace with REDACTED"
 *   "Mask credit cards in Card column"
 *   "Extract domain from Email"
 *
 * Fallback cases (20%):
 *   Column name typo → show dropdown
 *   Ambiguous keyword → show operation radio buttons
 *   Missing parts → show structured form with hints
 */

// Backend accepts: replace, transform, extract
// "mask"/"reformat" are user-facing synonyms for "transform"
const OPERATION_KEYWORDS = {
  replace: ["replace with", "replace"],
  transform: ["mask", "redact", "hide", "reformat", "standardize", "format", "transform"],
  extract: ["extract", "pull", "get"],
};

export function parseNL(input, csvColumns = []) {
  const text = (input || "").trim();

  if (!text) {
    return {
      success: false,
      error: "Input is empty",
      hints: ['Try: "Find email addresses in Email column and replace with REDACTED"'],
    };
  }

  // Detect operation first (before column, since keywords are more reliable)
  const operation = detectOperation(text);

  // Extract column name(s) — may be one or several
  const { columns, columnMatch } = extractColumns(text, csvColumns);

  // Extract prompt and replacement based on operation
  let prompt = "";
  let replacement = "";

  if (operation === "replace") {
    // Split on "replace with"
    const parts = text.split(/\breplace\s+with\s+/i);
    if (parts.length === 2) {
      prompt = parts[0].replace(/\b(?:in|from)\s+[\w\s]+$/i, "").trim();
      replacement = parts[1].trim();
    } else {
      prompt = text.replace(/\b(?:in|from)\s+[\w\s]+/i, "").trim();
    }
  } else if (operation === "transform" || operation === "extract") {
    // Pass the full instruction to the LLM. Stripping the column tail here
    // (e.g. "in Card keeping last 4") destroys the transform intent — the LLM
    // needs the whole sentence to generate the right pattern + replacement.
    // The column is applied separately by Spark, so noise like "in Card" is harmless.
    prompt = text.trim();
    replacement = "";
  }

  // Validation
  const errors = [];

  if (!columnMatch || columns.length === 0) {
    errors.push(`No matching column found. Available: ${csvColumns.join(", ")}.`);
  }

  if (!operation) {
    errors.push("Could not detect operation (Replace/Transform/Extract).");
  }

  if (!prompt || prompt.length < 3) {
    errors.push("Pattern description too vague. Please clarify what to find.");
  }

  if (operation === "replace" && !replacement) {
    errors.push("Replacement value missing. What should matches be replaced with?");
  }

  // If any errors, return fallback mode
  if (errors.length > 0) {
    return {
      success: false,
      columns: columnMatch ? columns : [],
      operation: operation || null,
      prompt: prompt || "",
      replacement: replacement || "",
      error: errors[0],
      hints: errors,
    };
  }

  // Success
  return {
    success: true,
    columns,
    operation,
    prompt,
    replacement,
    error: null,
    hints: [],
  };
}

function detectOperation(text) {
  const lower = text.toLowerCase();

  // Check "replace with" first (most specific)
  if (/replace\s+with|with\s+\w+/.test(lower)) return "replace";

  // Check operation keywords
  for (const [op, keywords] of Object.entries(OPERATION_KEYWORDS)) {
    for (const kw of keywords) {
      if (lower.includes(kw)) return op;
    }
  }

  return null;
}

function extractColumns(text, csvColumns = []) {
  const lower = text.toLowerCase();

  // Match every known CSV column that appears as a whole word in the text, so
  // "mask digits in Card and Phone" targets both. Longest names checked first
  // and their spans blanked out, so "Email Address" wins over a bare "Email".
  const found = [];
  let scan = ` ${lower} `;
  for (const col of [...csvColumns].sort((a, b) => b.length - a.length)) {
    const c = col.toLowerCase();
    // Word-boundary match against the (progressively blanked) scan string.
    const re = new RegExp(`(?<![\\w])${escapeRegex(c)}(?![\\w])`, "i");
    if (re.test(scan)) {
      found.push(col);
      scan = scan.replace(re, " ".repeat(c.length));
    }
  }

  // Preserve the order columns appear in the sentence for a natural summary.
  found.sort((a, b) => lower.indexOf(a.toLowerCase()) - lower.indexOf(b.toLowerCase()));

  return { columns: found, columnMatch: found.length > 0 };
}

function escapeRegex(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
