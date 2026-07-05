# Distributed NL-to-Regex Data Processing Platform

Upload a CSV/Excel file, describe a text pattern in **plain English**, and replace
matched values **at scale**. Natural language is converted to a regex by an LLM, and
the replacement is applied across millions of rows by a **Spark engine** — all
processed **asynchronously** so the API never blocks.

> Django · React · Celery · Redis · PySpark (local or standalone cluster) · MinIO · Gemini (pluggable LLM provider)

---

## The problem it solves

Data teams constantly need to **find and replace text patterns across large datasets** —
but two things make it painful:

1. **Writing correct regex is a specialist skill.** Redacting emails, masking credit
   cards while keeping the last four digits, or reformatting phone numbers each needs a
   carefully crafted (and easy-to-get-wrong) pattern.
2. **Doing it at scale needs real infrastructure.** A spreadsheet or a pandas script
   falls over on millions of rows and blocks whatever process runs it.

This platform removes both barriers:

- **Describe the intent in plain English** ("find email addresses in the Email column and
  replace with REDACTED") — an LLM generates and the system validates the regex, so no
  one has to write it.
- **The work runs on a distributed Spark engine**, so the same request scales from a few
  thousand rows to millions without changing anything.
- **Everything is asynchronous** — you get a job ID instantly, watch live progress, and
  page through results; the UI never freezes on a long-running job.

**Three transformation modes** cover the common jobs:

| Mode | Example instruction | What happens |
|---|---|---|
| **Replace** | "find email addresses … replace with REDACTED" | matches → your literal value |
| **Transform** | "mask credit card numbers keeping last 4" | LLM builds pattern **and** replacement (`****1234`) |
| **Extract** | "extract the domain from the email" | pulls a capture group into a new column |

---

## Demo

- **Live app:** http://209.38.84.4:5173
- **Demo video:** _TODO: embed (shows an async job running to completion)_

> The live instance runs Spark in **local mode** on a 4 GB VM. The architecture is identical to the full cluster —
> only the executor topology differs.

---

## Quick start

```bash
cp .env.example .env          # then set GEMINI_API_KEY (free: aistudio.google.com/apikey)
docker compose up --build     # web, worker, redis, postgres, minio, frontend (Spark local mode)
```

| Service | URL |
|---|---|
| Frontend (React) | http://localhost:5173 |
| API (Django) | http://localhost:8000/api |
| MinIO console | http://localhost:9001 (minioadmin / minioadmin) |
| Flower (Celery) | http://localhost:5555 |

**Local vs. cluster Spark.** By default the stack runs Spark **in-process**
(`SPARK_MASTER_URL=local[*]`) so it fits a small machine. To run the full standalone
**cluster** (needs ~8 GB RAM), enable the `cluster` profile — this starts
`spark-master` + `spark-worker` and exposes the Spark UI on `:8080`:

```bash
SPARK_MASTER_URL=spark://spark-master:7077 docker compose --profile cluster up --build
docker compose --profile cluster up --scale spark-worker=3   # scale executors
```

---

## Architecture

```mermaid
flowchart LR
    UI["React SPA"]

    subgraph web["Web tier · never blocks"]
        API["Django REST API"]
    end

    subgraph async["Async tier"]
        R[("Redis<br/>broker · cache · results")]
        W["Celery worker<br/>Spark driver"]
    end

    LLM["LLM provider<br/>Gemini · Anthropic · OpenRouter"]

    subgraph spark["Spark engine · local mode or standalone cluster"]
        SM["spark-master"]
        SW["spark-worker × N<br/>native regexp_replace"]
    end

    S3[("MinIO S3<br/>uploads + parquet results")]

    UI -- "upload / POST job" --> API
    UI -. "poll status + results" .-> API
    API -- "enqueue · returns job_id (202)" --> R
    R --> W
    W -- "NL → regex (cached)" --> LLM
    W -- "submit" --> SM
    SM --> SW
    SW -- "read CSV / write parquet" --> S3
    W -- "progress %" --> R
    API -. "read paged rows" .-> S3

    classDef store fill:#1f2937,stroke:#38bdf8,color:#e5e7eb;
    classDef svc fill:#111827,stroke:#a78bfa,color:#e5e7eb;
    class R,S3 store;
    class UI,API,W,LLM,SM,SW svc;
```

### Layered backend (separation of concerns)

| Package | Responsibility |
|---|---|
| `api/` | DRF views, serializers, URLs. HTTP only — no business logic. |
| `jobs/` | `Job`/`UploadedFile` models, state machine, S3 storage helper. |
| `tasks/` | Celery orchestration + retry/error taxonomy. |
| `llm/` | Provider-agnostic NL→regex: pluggable LLM clients (Gemini/Anthropic/OpenRouter), prompts, validation, cache. |
| `engine/` | Spark session, the `regexp_replace` transform, progress, paged result reads. |

### Request lifecycle

1. `POST /api/files` streams the upload straight to MinIO (never fully buffered in the
   web process) and returns detected columns + a small preview.
2. `POST /api/jobs` persists intent, dispatches a Celery task, and **returns a `job_id`
   immediately** (HTTP 202) — no blocking.
3. The worker (Spark driver) generates+validates the regex, then runs the distributed
   replacement, pushing progress to Redis throughout.
4. `GET /api/jobs/{id}` polls status/progress; `GET /api/jobs/{id}/result?page=&size=`
   serves the processed data one page at a time.

---

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/files` | Upload CSV/Excel → `{id, columns, row_preview}` |
| `POST` | `/api/jobs` | `{file_id, nl_prompt, replacement, target_columns}` → `{job_id}` (202) |
| `GET` | `/api/jobs/{id}` | status, progress, generated regex |
| `GET` | `/api/jobs/{id}/result?page=&size=` | paginated processed rows |
| `POST` | `/api/jobs/{id}/cancel` | revoke a running job |

---

## Asynchronous processing (Celery + Redis)

- **Redis roles**: broker (`/1`), result backend (`/2`), and cache (`/0`).
- **Progress**: a background poller reads Spark's `StatusTracker`
  (completed/total tasks) and maps it to 0–100, surfaced via the polling API.
- **Retries**: transient failures (LLM 429/5xx, cluster warm-up) auto-retry with
  exponential backoff; user/regex errors fail fast (no pointless retries).
- **Cancellation**: the job's Celery task id is revoked (`terminate=True`) and the job
  is marked `CANCELLED`.

---

## LLM integration (pluggable providers, Gemini by default)

- **Provider-agnostic** behind a `RegexGenerator` interface. Ships with three clients —
  **Google Gemini** (default, free tier), **Anthropic**, and **OpenRouter** — selected by
  `LLM_PROVIDER`. If a request pins no provider, an ordered `LLM_FALLBACK_CHAIN` tries the
  next one on a transient failure, so a single provider's rate limit doesn't fail the job.
- **Cached in Redis** keyed by `(operation, provider, model, prompt)` — identical requests
  never re-hit the LLM, and different models never return each other's cached output.
- **Validated before use**: compile check + a ReDoS guard (nested-quantifier heuristic
  and a timed backtracking probe). On validation failure the error is fed back to the
  model for a single repair attempt; still-invalid output fails the job cleanly.


---

## Distributed processing (PySpark)

- The replacement uses Spark's **native `regexp_replace`** column expression — a JVM
  operation that runs **per partition**. We deliberately avoid Python UDFs, which would
  serialise every row to a Python worker and destroy horizontal scaling.
- CSV is read directly by Spark (stays distributed). Excel is normalised to parquet on
  ingest (Spark has no native `.xlsx` reader; Excel is bounded at ~1M rows).
- Output is written as **parquet** to MinIO and served to the browser **paginated** —
  millions of rows are never shipped to the client.

### Partitioning / parallelism rationale

- Reading CSV from object storage, Spark splits the file into input partitions sized by
  `spark.sql.files.maxPartitionBytes` (default 128 MB), so partition count scales with
  file size and work spreads across all executors automatically.
- `regexp_replace` is a narrow, map-style transformation — **no shuffle**, embarrassingly
  parallel, and linear in rows. Throughput scales by adding `spark-worker` containers.
- Parquet output is columnar + splittable, making the subsequent paged reads cheap.

---

## Limitations

- **One operation per job.** A single run applies **one** operation with **one** generated
  pattern. You can target **multiple columns**, but not mix *different* operations in the
  same run — e.g. "mask the Card column **and** extract the domain from Email" is two
  distinct transforms and must be submitted as **two jobs**. This keeps the model, cache
  key, and Spark plan unambiguous (one pattern → one transform).
- **One pattern is applied to all target columns**, so multi-column runs only make sense
  when those columns hold the **same kind of data** (e.g. "mask digits in Card and Phone").
  Applying an email pattern to a phone column simply matches nothing — the operation is a
  no-op there, not an error.
- **NL parsing is keyword-based** (column names matched against the file's headers,
  operation inferred from verbs like *replace / mask / extract*). Unusual phrasing or a
  column not named in the sentence can fail to parse; the UI surfaces what it understood so
  you can adjust the wording.
- **LLM correctness is model-dependent.** The generated regex is validated (compiles, no
  ReDoS) but not *semantically* verified — a weak model can produce an off-by-one pattern
  (e.g. keeping the wrong number of trailing digits). A stronger model or a
  validate-against-sample feedback loop would harden this.

---

## Trade-offs & notes

- **Local mode by default, cluster on demand** — the default `local[*]` keeps the stack
  runnable on a small VM, while the `cluster` profile brings up a real standalone Spark
  cluster (master + N workers + shared MinIO storage) to demonstrate horizontal scaling.
  Same code path; only the executor topology changes.
- **Worker concurrency is low** — each Celery task drives a distributed Spark job;
  parallelism comes from the cluster, not from stacking drivers.
- **Excel via pandas staging** — a pragmatic bound given Spark lacks a native reader;
  CSV remains fully distributed end to end.
- **Result paging reads the full parquet then slices** — fine for typical output sizes;
  a row-group-aware reader can be dropped into `engine/results.py` for very large
  outputs without any API change.
