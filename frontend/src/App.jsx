import { useEffect, useState } from "react";
import UploadForm from "./components/UploadForm";
import JobProgress from "./components/JobProgress";
import ResultTable from "./components/ResultTable";
import { useJobPolling } from "./hooks/useJobPolling";

export default function App() {
  const [theme, setTheme] = useState("dark");
  const [jobId, setJobId] = useState(null);
  const [dataset, setDataset] = useState(null);
  const { job } = useJobPolling(jobId);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  function reset() {
    setJobId(null);
    setDataset(null);
  }

  return (
    <>
      <div className="blob blob-cyan" />
      <div className="blob blob-purple" />
      <div className="blob blob-pink" />

      <div className="container">
        <div className="topbar">
          <div className="brand">
            <span className="logo-symbol">◆</span>
          </div>

          <div className="topbar-actions">
            {dataset && (
              <div className="dataset-pill">
                <span className="dot" />
                <span className="name">{dataset.name}</span>
              </div>
            )}
            <button
              className="theme-toggle"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? "🌙" : "☀️"}
            </button>
          </div>
        </div>

        <div className="hero">
          <h1>
            Describe a pattern in plain English.
            <br />
            <em>Transform millions of rows.</em>
          </h1>
        </div>

        {!jobId && <UploadForm onJobCreated={setJobId} onUploaded={setDataset} />}

        {jobId && <JobProgress job={job} onReset={reset} />}

        {jobId && job && job.status === "SUCCESS" && <ResultTable jobId={jobId} />}
      </div>
    </>
  );
}
