import { useEffect, useState } from "react";
import { uploadFile, createJob, getProviders } from "../api/client";
import { parseNL } from "../utils/nlParser";

export default function UploadForm({ onJobCreated, onUploaded }) {
  const [file, setFile] = useState(null);
  const [uploaded, setUploaded] = useState(null);
  const [nlInput, setNlInput] = useState("");
  const [parsed, setParsed] = useState(null);
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    getProviders()
      .then((d) => setProviders(d.providers || []))
      .catch(() => setProviders([]));
  }, []);

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const meta = await uploadFile(file);
      setUploaded(meta);
      onUploaded?.({ name: meta.original_name, columns: meta.columns.length });
      setNlInput("");
      setParsed(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function handleNLChange(e) {
    const value = e.target.value;
    setNlInput(value);
    if (value.trim()) {
      const result = parseNL(value, uploaded?.columns || []);
      setParsed(result);
    } else {
      setParsed(null);
    }
  }


  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);

    try {
      if (!parsed?.success) {
        setError("Please fix the issues shown above.");
        setBusy(false);
        return;
      }

      const { job_id } = await createJob({
        file_id: uploaded.id,
        operation: parsed.operation,
        nl_prompt: parsed.prompt,
        replacement: parsed.operation === "replace" ? parsed.replacement : "",
        target_columns: parsed.columns,
        provider,
      });
      onJobCreated(job_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2 className="step">
        <span className="idx">01</span> Upload a CSV or Excel file
      </h2>
      <form onSubmit={handleUpload} className="row">
        <input
          type="file"
          accept=".csv,.xlsx,.xls"
          onChange={(e) => setFile(e.target.files[0])}
        />
        <button disabled={!file || busy}>{busy ? "Uploading…" : "Upload"}</button>
      </form>

      {uploaded && (
        <form onSubmit={handleSubmit} className="stack">
          <h2 className="step">
            <span className="idx">02</span> Describe what to do
          </h2>

          <textarea
            placeholder="Example: Find email addresses in Email column and replace with REDACTED"
            value={nlInput}
            onChange={handleNLChange}
            rows={3}
            style={{
              fontFamily: "inherit",
              fontSize: "inherit",
              padding: "11px 13px",
              border: "1px solid rgba(255, 255, 255, 0.12)",
              borderRadius: "18px",
              background: "rgba(255, 255, 255, 0.05)",
              color: "var(--text)",
              resize: "none",
            }}
          />

          {/* Quick examples */}
          <div style={{ marginTop: "10px" }}>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "8px" }}>
              Quick examples:
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              {[
                "Find email addresses in Email and replace with REDACTED",
                "Mask credit card numbers in Card keeping last 4",
                "Mask digits in Card and Phone keeping last 4",
                "Extract domain from Email",
              ].map((example) => (
                <button
                  key={example}
                  type="button"
                  className="chip suggestion"
                  onClick={() => {
                    setNlInput(example);
                    setParsed(parseNL(example, uploaded?.columns || []));
                  }}
                  style={{ fontSize: "0.85rem", textAlign: "left" }}
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          {/* Parse feedback */}
          {parsed && (
            <div
              style={{
                padding: "12px",
                borderRadius: "8px",
                border: `1px solid ${parsed.success ? "#57d6b4" : "#ff7e88"}`,
                background: parsed.success
                  ? "rgba(87, 214, 180, 0.08)"
                  : "rgba(255, 126, 136, 0.08)",
              }}
            >
              {parsed.success ? (
                <div style={{ color: "#57d6b4" }}>
                  <div style={{ marginBottom: "8px", fontWeight: 600 }}>
                    ✓ Ready to run
                  </div>
                  <div style={{ fontSize: "0.9rem", color: "var(--muted)" }}>
                    <div>
                      {parsed.columns.length > 1 ? "Columns" : "Column"}:{" "}
                      {parsed.columns.map((c, i) => (
                        <span key={c}>
                          {i > 0 && ", "}
                          <code>{c}</code>
                        </span>
                      ))}
                    </div>
                    <div>
                      Operation: <code>{parsed.operation}</code>
                    </div>
                    <div>
                      Pattern: <code>{parsed.prompt}</code>
                    </div>
                    {parsed.operation === "replace" && (
                      <div>
                        Replace with: <code>{parsed.replacement}</code>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div style={{ color: "#ff7e88" }}>
                  <div style={{ marginBottom: "8px", fontWeight: 600 }}>
                    ⚠ Issues found:
                  </div>
                  <ul style={{ margin: "0 0 8px 20px", color: "var(--muted)" }}>
                    {parsed.hints.map((hint, i) => (
                      <li key={i} style={{ fontSize: "0.85rem" }}>
                        {hint}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {providers.length > 0 && (
            <label className="stack" style={{ marginTop: "12px" }}>
              <span style={{ fontWeight: 500, color: "var(--muted)" }}>
                Language model
              </span>
              <select value={provider} onChange={(e) => setProvider(e.target.value)}>
                <option value="">Default Gemini</option>
                {providers.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
          )}

          <button
            style={{ marginTop: "12px", alignSelf: "flex-start" }}
            disabled={busy || !parsed?.success}
          >
            {busy ? "Starting…" : "Run transformation"}
          </button>
        </form>
      )}

      {error && <p className="error">{error}</p>}
    </div>
  );
}
