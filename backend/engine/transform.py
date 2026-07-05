"""Core distributed pattern-match-and-replace.

Applies the LLM-generated regex with Spark's native ``regexp_replace`` — a JVM
column expression that runs across partitions. We deliberately avoid Python
UDFs: a UDF would serialise every row to the Python worker and destroy the
horizontal-scaling property the brief asks for.

Excel inputs are normalised to parquet on ingest (Spark has no native .xlsx
reader); CSV is read directly by Spark.
"""
import logging

import pandas as pd
from pyspark.sql.functions import col, regexp_extract, regexp_replace

from jobs.storage import download_bytes, key_from_uri, s3a_uri
from .listener import track_progress
from .session import build_spark

logger = logging.getLogger(__name__)


def _result_key(job_id: str) -> str:
    return f"results/{job_id}.parquet"


def _load_dataframe(spark, source_uri, source_name):
    """Read the upload into a Spark DataFrame.

    CSV: read natively by Spark (stays distributed, never hits the driver).
    Excel: convert to parquet via pandas first (bounded — Excel caps ~1M rows).
    """
    name = (source_name or "").lower()
    if name.endswith((".xlsx", ".xls")):
        key = key_from_uri(source_uri)
        buf = download_bytes(key)
        pdf = pd.read_excel(buf)
        staged_key = key.rsplit(".", 1)[0] + ".staged.parquet"
        # Round-trip through parquet in S3 so Spark reads it distributed.
        from io import BytesIO

        out = BytesIO()
        pdf.to_parquet(out, index=False)
        out.seek(0)
        from jobs.storage import get_s3_client
        from django.conf import settings

        get_s3_client().put_object(
            Bucket=settings.S3_BUCKET, Key=staged_key, Body=out.getvalue()
        )
        return spark.read.parquet(s3a_uri(staged_key))

    return (
        spark.read.option("header", True)
        .option("inferSchema", True)
        .option("multiLine", True)
        .option("escape", '"')
        .csv(source_uri)
    )


def apply_replacement(
    source_uri,
    source_name,
    target_columns,
    pattern,
    replacement,
    job_id,
    on_progress=None,
    operation="replace",
):
    """Apply an LLM-driven transformation and write parquet.

    operation:
      replace / transform : regexp_replace in place on each target column.
                            (transform supplies an LLM-generated replacement
                            with backreferences, e.g. masking/reformatting.)
      extract             : regexp_extract (capture group 1) into a new
                            "<column>_extracted" column, leaving the original.

    Returns (result_uri, row_count).
    """
    on_progress = on_progress or (lambda _pct: None)

    spark = build_spark(app_name=f"nl-regex-{job_id}")
    try:
        df = _load_dataframe(spark, source_uri, source_name)

        logger.info(
            "transform: op=%s df_columns=%s target_columns=%s pattern=%r replacement=%r",
            operation,
            df.columns,
            target_columns,
            pattern,
            replacement,
        )

        missing = [c for c in target_columns if c not in df.columns]
        if missing:
            from tasks.exceptions import PermanentError

            raise PermanentError(f"Target columns missing from file: {missing}")

        # Sample the target column BEFORE replacement (cheap, 3 rows).
        try:
            before = [r[target_columns[0]] for r in df.select(target_columns[0]).take(3)]
            logger.info("transform: sample BEFORE %s=%s", target_columns[0], before)
        except Exception:
            logger.debug("could not sample before", exc_info=True)

        # Native, partition-parallel transformation on each target column.
        sample_col = target_columns[0]
        for column in target_columns:
            if operation == "extract":
                # Pull capture group 1 into a new column; original is preserved.
                out_col = f"{column}_extracted"
                df = df.withColumn(out_col, regexp_extract(col(column), pattern, 1))
                sample_col = out_col
            else:
                # replace / transform: in-place regexp_replace (transform's
                # replacement carries $1/$2 backreferences from the LLM).
                df = df.withColumn(column, regexp_replace(col(column), pattern, replacement))

        # Sample AFTER — for replace/transform this is the target column; for
        # extract it's the new column. Shows whether the transform took effect.
        try:
            after = [r[sample_col] for r in df.select(sample_col).take(3)]
            logger.info("transform: sample AFTER  %s=%s", sample_col, after)
        except Exception:
            logger.debug("could not sample after", exc_info=True)

        result_key = _result_key(job_id)
        result_uri = s3a_uri(result_key)

        with track_progress(spark, on_progress):
            # Repartitioning keeps write parallelism reasonable for big inputs;
            # see README for the partitioning rationale.
            df.write.mode("overwrite").parquet(result_uri)
            row_count = df.count()

        on_progress(100)
        return result_uri, row_count
    finally:
        spark.stop()
