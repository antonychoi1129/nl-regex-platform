import uuid

from django.db import models


class JobStatus(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    RUNNING = "RUNNING", "Running"
    SUCCESS = "SUCCESS", "Success"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"


class Operation(models.TextChoices):
    REPLACE = "replace", "Replace (find & replace)"
    TRANSFORM = "transform", "Transform (mask / reformat)"
    EXTRACT = "extract", "Extract to new column"


class UploadedFile(models.Model):
    """A raw upload persisted to shared object storage (MinIO).

    The web process only streams the bytes to S3 and records the pointer; it
    never loads the file into memory.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_name = models.CharField(max_length=512)
    storage_path = models.CharField(max_length=1024)  # s3a://bucket/key
    content_type = models.CharField(max_length=128, blank=True)
    columns = models.JSONField(default=list, blank=True)  # detected column names
    row_preview = models.JSONField(default=list, blank=True)  # first N rows
    size_bytes = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.original_name} ({self.id})"


class Job(models.Model):
    """A pattern-match-and-replace job, persisted with status and progress.

    Lifecycle: QUEUED -> RUNNING -> SUCCESS | FAILED | CANCELLED.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_file = models.ForeignKey(
        UploadedFile, on_delete=models.CASCADE, related_name="jobs"
    )

    # User intent
    operation = models.CharField(
        max_length=16, choices=Operation.choices, default=Operation.REPLACE
    )
    nl_prompt = models.TextField()
    # For REPLACE the user supplies this; for TRANSFORM the LLM generates it
    # (with backreferences); for EXTRACT it is unused.
    replacement_value = models.CharField(max_length=512, blank=True)
    target_columns = models.JSONField(default=list)

    # LLM routing. `requested_provider` blank => use the fallback chain.
    # `provider`/`model` record what actually produced the regex.
    requested_provider = models.CharField(max_length=64, blank=True)
    requested_model = models.CharField(max_length=128, blank=True)
    provider = models.CharField(max_length=64, blank=True)
    model = models.CharField(max_length=128, blank=True)

    # Derived / produced
    regex_pattern = models.TextField(blank=True)
    result_path = models.CharField(max_length=1024, blank=True)  # s3a://...parquet
    row_count = models.BigIntegerField(null=True, blank=True)

    # Bookkeeping
    status = models.CharField(
        max_length=16, choices=JobStatus.choices, default=JobStatus.QUEUED
    )
    progress = models.PositiveSmallIntegerField(default=0)  # 0-100
    error_message = models.TextField(blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Job {self.id} [{self.status}]"

    # ── State helpers (kept on the model so transitions live in one place) ──
    def mark_running(self):
        self.status = JobStatus.RUNNING
        self.save(update_fields=["status", "updated_at"])

    def mark_success(self, result_path, row_count):
        self.status = JobStatus.SUCCESS
        self.result_path = result_path
        self.row_count = row_count
        self.progress = 100
        self.save(
            update_fields=[
                "status",
                "result_path",
                "row_count",
                "progress",
                "updated_at",
            ]
        )

    def mark_failed(self, message):
        self.status = JobStatus.FAILED
        self.error_message = str(message)[:4000]
        self.save(update_fields=["status", "error_message", "updated_at"])

    def mark_cancelled(self):
        self.status = JobStatus.CANCELLED
        self.save(update_fields=["status", "updated_at"])

    def set_progress(self, pct):
        self.progress = max(0, min(100, int(pct)))
        self.save(update_fields=["progress", "updated_at"])
