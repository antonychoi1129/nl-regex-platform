"""Lightweight header/preview detection for an upload.

Reads only the first few rows (never the whole file) so the UI can offer a
column picker and a small preview immediately on upload. The heavy, full-file
work happens later in Spark.
"""
import pandas as pd

PREVIEW_ROWS = 10


def sniff_columns_and_preview(django_file):
    name = (django_file.name or "").lower()
    try:
        if name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(django_file, nrows=PREVIEW_ROWS)
        else:
            df = pd.read_csv(django_file, nrows=PREVIEW_ROWS)
    except Exception:
        # Unparseable head — return empty metadata; validation downstream
        # will surface a clear error when the job runs.
        return [], []
    finally:
        django_file.seek(0)

    columns = [str(c) for c in df.columns]
    preview = df.astype(object).where(pd.notnull(df), None).to_dict(orient="records")
    return columns, preview
