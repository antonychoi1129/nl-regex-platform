const BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000/api";

async function handle(res) {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch (_) {
      /* non-JSON error body */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function getProviders() {
  return handle(await fetch(`${BASE}/providers`));
}

export async function uploadFile(file) {
  const form = new FormData();
  form.append("file", file);
  return handle(await fetch(`${BASE}/files`, { method: "POST", body: form }));
}

export async function createJob(payload) {
  return handle(
    await fetch(`${BASE}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function getJob(jobId) {
  if (!jobId) throw new Error("No job ID");
  return handle(await fetch(`${BASE}/jobs/${jobId}`));
}

export async function cancelJob(jobId) {
  return handle(await fetch(`${BASE}/jobs/${jobId}/cancel`, { method: "POST" }));
}

export async function getResult(jobId, page, size) {
  if (!jobId) throw new Error("No job ID");
  return handle(
    await fetch(`${BASE}/jobs/${jobId}/result?page=${page}&size=${size}`)
  );
}
