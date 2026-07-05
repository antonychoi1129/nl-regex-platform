import { useEffect, useState } from "react";
import { getResult } from "../api/client";

const PAGE_SIZE = 50;

export default function ResultTable({ jobId }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getResult(jobId, page, PAGE_SIZE)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [jobId, page]);

  if (error) return <p className="error">{error}</p>;
  if (loading && !data) return <p className="muted">Reading results…</p>;
  if (!data) return null;
  if (data.total === 0) return <p className="muted">No rows in result.</p>;

  const columns = data.rows.length ? Object.keys(data.rows[0]) : [];
  const totalPages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  const start = (page - 1) * PAGE_SIZE;

  const pageNumbers = [];
  for (let p = Math.max(1, page - 2); p <= Math.min(totalPages, page + 2); p++) {
    pageNumbers.push(p);
  }

  return (
    <div className="card result-card">
      <div className="result-head">
        <h2>Processed data</h2>
        <span className="result-meta">
          <b>{data.total.toLocaleString()}</b> rows
        </span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c} data-derived={c.endsWith("_extracted") ? "true" : undefined}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, i) => (
              <tr key={i}>
                {columns.map((c) => (
                  <td key={c}>{String(row[c] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pager">
        <span className="result-meta">
          Showing {(start + 1).toLocaleString()}–
          {Math.min(start + PAGE_SIZE, data.total).toLocaleString()} of{" "}
          {data.total.toLocaleString()}
        </span>
        <div className="pager-controls">
          <button
            className="page-btn"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            aria-label="Previous page"
          >
            ←
          </button>
          {pageNumbers[0] > 1 && <span className="muted">…</span>}
          {pageNumbers.map((p) => (
            <button
              key={p}
              className={`page-btn${p === page ? " active" : ""}`}
              onClick={() => setPage(p)}
            >
              {p}
            </button>
          ))}
          {pageNumbers[pageNumbers.length - 1] < totalPages && (
            <span className="muted">…</span>
          )}
          <button
            className="page-btn"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            aria-label="Next page"
          >
            →
          </button>
        </div>
      </div>
    </div>
  );
}
