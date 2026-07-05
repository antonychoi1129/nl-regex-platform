"""SparkSession factory wired to the standalone cluster and MinIO (S3A).

The Celery worker is the *driver*; it submits to spark://spark-master and the
spark-worker containers execute partitions. All I/O is via S3A so executors
never depend on the driver's local disk.
"""
from django.conf import settings
from pyspark.sql import SparkSession

# Hadoop AWS + AWS SDK bundle that ships the S3A filesystem. Pulled at session
# start via Spark's package resolver (cached in the image after first run).
_S3_PACKAGES = "org.apache.hadoop:hadoop-aws:3.3.4,com.amazonaws:aws-java-sdk-bundle:1.12.262"


def build_spark(app_name: str) -> SparkSession:
    builder = (
        SparkSession.builder.appName(app_name)
        .master(settings.SPARK_MASTER_URL)
        .config("spark.jars.packages", _S3_PACKAGES)
        .config("spark.executor.memory", settings.SPARK_EXECUTOR_MEMORY)
        .config("spark.executor.cores", settings.SPARK_EXECUTOR_CORES)
        .config("spark.driver.memory", settings.SPARK_DRIVER_MEMORY)
        # ── S3A / MinIO ──
        .config("spark.hadoop.fs.s3a.endpoint", settings.S3_ENDPOINT_URL)
        .config("spark.hadoop.fs.s3a.access.key", settings.S3_ACCESS_KEY)
        .config("spark.hadoop.fs.s3a.secret.key", settings.S3_SECRET_KEY)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config(
            "spark.hadoop.fs.s3a.aws.credentials.provider",
            "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
        )
    )
    return builder.getOrCreate()
