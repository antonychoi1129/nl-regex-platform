"""Thin wrapper around MinIO/S3 for streaming uploads and reading result pages.

All services (web, worker, Spark) share this bucket so executors can read the
source and write results without touching the driver's local disk.
"""
import io

import boto3
from botocore.client import Config
from django.conf import settings


def get_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket():
    client = get_s3_client()
    existing = {b["Name"] for b in client.list_buckets().get("Buckets", [])}
    if settings.S3_BUCKET not in existing:
        client.create_bucket(Bucket=settings.S3_BUCKET)


def stream_upload(fileobj, key, content_type=""):
    """Stream a Django uploaded file straight to S3 (no full in-memory load)."""
    ensure_bucket()
    client = get_s3_client()
    extra = {"ContentType": content_type} if content_type else {}
    client.upload_fileobj(fileobj, settings.S3_BUCKET, key, ExtraArgs=extra)
    return s3a_uri(key)


def download_bytes(key):
    client = get_s3_client()
    buf = io.BytesIO()
    client.download_fileobj(settings.S3_BUCKET, key, buf)
    buf.seek(0)
    return buf


def s3a_uri(key):
    """Spark addresses MinIO via the s3a:// scheme."""
    return f"s3a://{settings.S3_BUCKET}/{key}"


def key_from_uri(uri):
    prefix = f"s3a://{settings.S3_BUCKET}/"
    return uri[len(prefix):] if uri.startswith(prefix) else uri
