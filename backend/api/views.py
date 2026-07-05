"""API layer — thin HTTP handlers only.

These views validate input, persist intent, and enqueue work. No parsing,
regex generation, or data processing happens inline here; that all runs in
Celery (see tasks/).
"""
import uuid

from celery.result import AsyncResult
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from config.celery import app as celery_app
from jobs.models import Job, JobStatus, UploadedFile
from jobs.storage import stream_upload

from .preview import sniff_columns_and_preview
from .serializers import (
    JobCreateSerializer,
    JobSerializer,
    UploadedFileSerializer,
)
from tasks.tasks import run_replacement_job


class FileUploadView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return Response(
                {"detail": "No file provided under 'file'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        file_id = uuid.uuid4()
        ext = (upload.name.rsplit(".", 1)[-1] or "dat").lower()
        key = f"uploads/{file_id}.{ext}"

        # Peek columns/preview from the head of the stream, then rewind and
        # stream the whole file to MinIO without buffering it all in memory.
        columns, preview = sniff_columns_and_preview(upload)
        upload.seek(0)
        storage_path = stream_upload(upload, key, upload.content_type or "")

        record = UploadedFile.objects.create(
            id=file_id,
            original_name=upload.name,
            storage_path=storage_path,
            content_type=upload.content_type or "",
            columns=columns,
            row_preview=preview,
            size_bytes=upload.size or 0,
        )
        return Response(
            UploadedFileSerializer(record).data, status=status.HTTP_201_CREATED
        )


class ProvidersView(APIView):
    """Available LLM providers + the default, for the UI's provider picker."""

    def get(self, request):
        from django.conf import settings
        from llm.registry import available_providers

        return Response(
            {
                "providers": available_providers(),
                "default": settings.LLM_PROVIDER,
            }
        )


class JobCreateView(APIView):
    def post(self, request):
        serializer = JobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        job = Job.objects.create(
            source_file=data["uploaded"],
            operation=data["operation"],
            nl_prompt=data["nl_prompt"],
            replacement_value=data.get("replacement", ""),
            target_columns=data["target_columns"],
            requested_provider=data.get("provider", ""),
            requested_model=data.get("model", ""),
            status=JobStatus.QUEUED,
        )

        # Dispatch and return immediately — the endpoint never blocks on work.
        async_result = run_replacement_job.delay(str(job.id))
        job.celery_task_id = async_result.id
        job.save(update_fields=["celery_task_id", "updated_at"])

        return Response(
            {"job_id": str(job.id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )


class JobDetailView(APIView):
    def get(self, request, job_id):
        try:
            job = Job.objects.get(id=job_id)
        except Job.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(JobSerializer(job).data)


class JobCancelView(APIView):
    def post(self, request, job_id):
        try:
            job = Job.objects.get(id=job_id)
        except Job.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        if job.status in (JobStatus.SUCCESS, JobStatus.FAILED, JobStatus.CANCELLED):
            return Response(
                {"detail": f"Job already {job.status}."},
                status=status.HTTP_409_CONFLICT,
            )

        if job.celery_task_id:
            celery_app.control.revoke(job.celery_task_id, terminate=True, signal="SIGTERM")
        job.mark_cancelled()
        return Response(JobSerializer(job).data)


class JobResultView(APIView):
    """Paginated view of the processed parquet output.

    Reading is deferred to the result reader (Spark engine / pyarrow) so the
    browser only ever receives one page of rows at a time.
    """

    def get(self, request, job_id):
        try:
            job = Job.objects.get(id=job_id)
        except Job.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        if job.status != JobStatus.SUCCESS:
            return Response(
                {"detail": f"Result not ready (status={job.status})."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            page = int(request.query_params.get("page", 1))
            size = min(int(request.query_params.get("size", 50)), 500)
        except ValueError:
            return Response(
                {"detail": "page and size must be integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from engine.results import read_result_page

        rows, total = read_result_page(job.result_path, page, size)
        return Response(
            {
                "page": page,
                "size": size,
                "total": total,
                "rows": rows,
            }
        )
