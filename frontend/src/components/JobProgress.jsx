import { cancelJob } from "../api/client";
import { RegexHighlight, ReplacementHighlight } from "./RegexHighlight";

export default function JobProgress({ job, onReset }) {
  if (!job) return null;
  const {
    id,
    status,
    progress,
    regex_pattern,
    provider,
    model,
    operation,
    target_columns,
    replacement_value,
    error_message,
  } = job;
  const running = status === "QUEUED" || status === "RUNNING";
  const op = operation || "replace";

  return (
    <div className="card">
      <div className="status-head">
        <h2>Job status</h2>
        {/* <span className="jobid">{id}</span> */}
      </div>

      <span className={`badge badge-${status.toLowerCase()}`}>{status}</span>

      <div className="progress">
        <div
          className={`progress-bar${running ? " indeterminate" : ""}`}
          style={{ width: `${progress}%` }}
        />
      </div>
      <span className="pct">{progress}%</span>

      {regex_pattern && (
        <div className="specimen">
          <div className="specimen-label">
            <span>◆</span> pattern · generated from your description
          </div>
          <div className="specimen-body">
            <RegexHighlight pattern={regex_pattern} />
          </div>
        </div>
      )}

      {target_columns && target_columns.length > 0 && (
        <div className="opline">
          <span className="tag">{op}</span>
          <span>on</span>
          <span className="tag">{target_columns.join(", ")}</span>
          {op !== "extract" && (
            <>
              <span className="arrow">→</span>
              <ReplacementHighlight value={replacement_value} />
            </>
          )}
          {op === "extract" && <span className="arrow">→ new column</span>}
        </div>
      )}

      {provider && (
        <div className="provline">
          via <b>{provider}</b>
          {model ? ` · ${model}` : ""}
        </div>
      )}

      {status === "FAILED" && error_message && (
        <p className="error" style={{ marginTop: 12 }}>
          {error_message}
        </p>
      )}

      <div className="status-actions">
        {running && (
          <button className="danger" onClick={() => cancelJob(id)}>
            Cancel job
          </button>
        )}
        <button className="ghost" onClick={onReset}>
          Start over
        </button>
      </div>
    </div>
  );
}
