"""Celery orchestration for a replacement job.

Flow: RUNNING -> generate+validate regex (cached) -> Spark transform with live
progress -> SUCCESS / FAILED. All heavy work is here, never in the web process.
"""
import logging

from celery import shared_task
from celery.exceptions import Ignore, SoftTimeLimitExceeded

from jobs.models import Job, JobStatus

from .exceptions import PermanentError, TransientError

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="tasks.run_replacement_job",
    autoretry_for=(TransientError,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=3,
)
def run_replacement_job(self, job_id):
    job = Job.objects.get(id=job_id)

    # Respect a cancellation that landed before the worker picked the task up.
    if job.status == JobStatus.CANCELLED:
        raise Ignore()

    job.mark_running()

    try:
        from llm.service import generate_regex, generate_transform
        from engine.transform import apply_replacement

        # 1) NL -> transformation spec (provider chain w/ fallback, cached,
        #    validated). What the LLM produces depends on the operation:
        #    - transform: a regex AND a replacement template (mask/reformat)
        #    - extract  : a regex with a capture group (-> new column)
        #    - replace  : a regex; the user supplies the replacement value
        provider = job.requested_provider or None
        model = job.requested_model or None

        if job.operation == "transform":
            regex, replacement, provider_used, model_used = generate_transform(
                job.nl_prompt, provider=provider, model=model
            )
            job.replacement_value = replacement
        elif job.operation == "extract":
            regex, provider_used, model_used = generate_regex(
                job.nl_prompt, provider=provider, model=model, mode="extract"
            )
            replacement = ""
        else:  # replace
            regex, provider_used, model_used = generate_regex(
                job.nl_prompt, provider=provider, model=model
            )
            replacement = job.replacement_value

        job.regex_pattern = regex
        job.provider = provider_used
        job.model = model_used
        job.save(
            update_fields=[
                "regex_pattern",
                "replacement_value",
                "provider",
                "model",
                "updated_at",
            ]
        )

        # 2) Distributed transform with progress callbacks.
        def on_progress(pct):
            job.set_progress(pct)
            self.update_state(state="PROGRESS", meta={"progress": int(pct)})

        result_path, row_count = apply_replacement(
            source_uri=job.source_file.storage_path,
            source_name=job.source_file.original_name,
            target_columns=job.target_columns,
            pattern=regex,
            replacement=replacement,
            job_id=str(job.id),
            on_progress=on_progress,
            operation=job.operation,
        )

        job.mark_success(result_path=result_path, row_count=row_count)
        return {"job_id": job_id, "rows": row_count, "result": result_path}

    except PermanentError as exc:
        logger.warning("Job %s failed permanently: %s", job_id, exc)
        job.mark_failed(exc)
        raise Ignore()

    except SoftTimeLimitExceeded:
        job.mark_failed("Job exceeded time limit.")
        raise Ignore()

    except TransientError:
        # Let autoretry handle it; mark failed only once retries are exhausted.
        if self.request.retries >= self.max_retries:
            job.mark_failed("Exhausted retries on a transient error.")
        raise

    except Exception as exc:  # noqa: BLE001 - last-resort guard
        logger.exception("Job %s failed unexpectedly", job_id)
        job.mark_failed(exc)
        raise Ignore()
