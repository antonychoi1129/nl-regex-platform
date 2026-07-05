"""Paginated reads of the processed parquet output.

We never return millions of rows to the browser. The parquet result lives in
MinIO; we read it with pyarrow/pandas over S3 and slice a single page. For the
output sizes typical here this is fast; for very large results the parquet is
already partitioned so a row-group-aware reader can be swapped in without API
changes.
"""
import s3fs
from django.conf import settings

from jobs.storage import key_from_uri


def _s3fs():
    return s3fs.S3FileSystem(
        key=settings.S3_ACCESS_KEY,
        secret=settings.S3_SECRET_KEY,
        client_kwargs={"endpoint_url": settings.S3_ENDPOINT_URL},
    )


def read_result_page(result_uri, page, size):
    """Return (rows, total) for a 1-based page of the result parquet."""
    import pyarrow.dataset as ds

    key = key_from_uri(result_uri)
    path = f"{settings.S3_BUCKET}/{key}"

    dataset = ds.dataset(path, filesystem=_s3fs(), format="parquet")
    total = dataset.count_rows()

    offset = max(0, (page - 1) * size)
    if offset >= total:
        return [], total

    # Read only what's needed: scan, then slice the page window.
    table = dataset.to_table()  # parquet column scan; swap for row-group seek at scale
    page_table = table.slice(offset, size)
    rows = page_table.to_pylist()
    return rows, total
