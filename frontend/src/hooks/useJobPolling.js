import { useEffect, useRef, useState } from "react";
import { getJob } from "../api/client";

const TERMINAL = ["SUCCESS", "FAILED", "CANCELLED"];

/**
 * Polls a job until it reaches a terminal state. Interval backs off mildly so a
 * long-running job doesn't hammer the API. Returns {job, error}.
 */
export function useJobPolling(jobId) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);
  const timer = useRef(null);

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      setError(null);
      return undefined;
    }
    let cancelled = false;
    let delay = 1500;

    async function tick() {
      try {
        const data = await getJob(jobId);
        if (cancelled) return;
        setJob(data);
        if (TERMINAL.includes(data.status)) return; // stop polling
        delay = Math.min(delay + 250, 4000);
        timer.current = setTimeout(tick, delay);
      } catch (e) {
        if (cancelled) return;
        // Don't retry on 404 — job was likely reset
        if (e.message && e.message.includes("404")) return;
        setError(e.message);
        timer.current = setTimeout(tick, 4000); // keep trying through blips
      }
    }
    tick();

    return () => {
      cancelled = true;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [jobId]);

  return { job, error };
}
