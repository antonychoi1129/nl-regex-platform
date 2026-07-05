#!/usr/bin/env bash
set -euo pipefail

# The worker is the Spark driver. Concurrency is low because each task drives a
# distributed Spark job; parallelism comes from the Spark cluster, not from
# stacking many drivers in one container.
exec celery -A config worker \
    --loglevel=info \
    --concurrency="${CELERY_CONCURRENCY:-2}"
