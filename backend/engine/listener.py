"""Progress reporting via Spark's StatusTracker.

Spark doesn't expose row-level progress, but the driver's StatusTracker knows,
per active stage, how many tasks have completed. We poll it from a background
thread and map completed/total tasks onto a 0-95 band (the final 95-100 is the
parquet write/commit). This avoids the fragile py4j SparkListener callback
server while still giving real, monotonic progress.
"""
import logging
import threading
import time

logger = logging.getLogger(__name__)


class ProgressPoller:
    def __init__(self, spark, on_progress, interval=1.0):
        self._sc = spark.sparkContext
        self._on_progress = on_progress
        self._interval = interval
        self._stop = threading.Event()
        self._thread = None
        self._last = 0

    def _poll_once(self):
        tracker = self._sc.statusTracker()
        total = 0
        done = 0
        for stage_id in tracker.getActiveStageIds():
            info = tracker.getStageInfo(stage_id)
            if info is None:
                continue
            total += info.numTasks()
            done += info.numCompletedTasks()
        if total <= 0:
            return
        pct = min(95, int(done / total * 95))
        if pct > self._last:  # monotonic; never report backwards
            self._last = pct
            try:
                self._on_progress(pct)
            except Exception:  # progress must never crash the job
                logger.debug("progress callback raised", exc_info=True)

    def _run(self):
        while not self._stop.is_set():
            try:
                self._poll_once()
            except Exception:
                logger.debug("status poll failed", exc_info=True)
            time.sleep(self._interval)

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)


def track_progress(spark, on_progress):
    """Start a ProgressPoller. Use as a context manager around the job."""
    return _PollerContext(ProgressPoller(spark, on_progress))


class _PollerContext:
    def __init__(self, poller):
        self._poller = poller

    def __enter__(self):
        self._poller.start()
        return self._poller

    def __exit__(self, *exc):
        self._poller.stop()
        return False
