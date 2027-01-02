import logging
import threading
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class WorkerRunner:
    """
    Continuously executes scheduled webhook retry jobs
    using multiple background worker threads.

    Includes individual worker health monitoring,
    heartbeat tracking, and stale-worker detection.
    """

    def __init__(
        self,
        worker,
        poll_interval=1,
        worker_count=3,
        heartbeat_interval=2,
        heartbeat_timeout=10
    ):
        if (
            isinstance(worker_count, bool)
            or not isinstance(worker_count, int)
            or worker_count <= 0
        ):
            raise ValueError(
                "worker_count must be a positive integer"
            )

        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or poll_interval <= 0
        ):
            raise ValueError(
                "poll_interval must be a positive number"
            )

        if (
            isinstance(heartbeat_interval, bool)
            or not isinstance(heartbeat_interval, (int, float))
            or heartbeat_interval <= 0
        ):
            raise ValueError(
                "heartbeat_interval must be a positive number"
            )

        if (
            isinstance(heartbeat_timeout, bool)
            or not isinstance(heartbeat_timeout, (int, float))
            or heartbeat_timeout <= 0
        ):
            raise ValueError(
                "heartbeat_timeout must be a positive number"
            )

        if heartbeat_interval >= heartbeat_timeout:
            raise ValueError(
                "heartbeat_interval must be less than "
                "heartbeat_timeout"
            )

        self.worker = worker
        self.poll_interval = poll_interval
        self.worker_count = worker_count
        self.heartbeat_interval = heartbeat_interval
        self.heartbeat_timeout = heartbeat_timeout

        self._stop_event = threading.Event()
        self._threads = []
        self._lock = threading.Lock()
        self._monitor_lock = threading.Lock()
        self._worker_stats = {}

    @staticmethod
    def _timestamp():
        """Return a timezone-aware UTC timestamp."""

        return datetime.now(timezone.utc).isoformat()

    def _initialize_worker_stats(self, worker_id):
        """Create monitoring information for one worker."""

        now = time.monotonic()
        timestamp = self._timestamp()

        return {
            "worker_id": worker_id,
            "status": "starting",
            "started_at": timestamp,
            "last_heartbeat": timestamp,
            "current_event_id": None,
            "total_jobs_processed": 0,
            "_last_heartbeat_monotonic": now
        }

    def _update_heartbeat(
        self,
        worker_id,
        status=None,
        increment_jobs=0
    ):
        """Update an individual worker's heartbeat."""

        with self._monitor_lock:
            stats = self._worker_stats.get(worker_id)

            if stats is None:
                return

            stats["last_heartbeat"] = self._timestamp()
            stats["_last_heartbeat_monotonic"] = (
                time.monotonic()
            )

            if status is not None:
                stats["status"] = status

            if status == "idle":
                stats["current_event_id"] = None

            if increment_jobs:
                stats["total_jobs_processed"] += increment_jobs

    def _wait_with_heartbeat(self, worker_id):
        """
        Wait between polling cycles while refreshing
        the heartbeat from the actual worker thread.
        """

        remaining = self.poll_interval

        while remaining > 0:
            wait_time = min(
                remaining,
                self.heartbeat_interval
            )

            if self._stop_event.wait(wait_time):
                return

            self._update_heartbeat(
                worker_id,
                status="idle"
            )

            remaining -= wait_time

    def _run(self, worker_id):
        """Continuously claim and process retry jobs."""

        try:
            while not self._stop_event.is_set():

                self._update_heartbeat(
                    worker_id,
                    status="processing"
                )

                try:
                    results = self.worker.run_once(limit=1)

                    if results:
                        self._update_heartbeat(
                            worker_id,
                            status="processing",
                            increment_jobs=len(results)
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error in background worker loop",
                        extra={"worker_id": worker_id}
                    )

                finally:
                    self._update_heartbeat(
                        worker_id,
                        status="idle"
                    )

                self._wait_with_heartbeat(worker_id)

        finally:
            self._update_heartbeat(
                worker_id,
                status="stopped"
            )

    def get_status(self):
        """Return worker statistics and health information."""

        with self._lock:
            active_workers = sum(
                thread.is_alive()
                for thread in self._threads
            )

            with self._monitor_lock:
                now = time.monotonic()
                workers = []

                for worker_id, stats in self._worker_stats.items():

                    worker = {
                        key: value
                        for key, value in stats.items()
                        if not key.startswith("_")
                    }

                    heartbeat_age = (
                        now - stats["_last_heartbeat_monotonic"]
                    )

                    is_alive = any(
                        thread.name == worker_id
                        and thread.is_alive()
                        for thread in self._threads
                    )

                    if not is_alive:
                        health = "stopped"
                    elif heartbeat_age > self.heartbeat_timeout:
                        health = "unhealthy"
                    else:
                        health = "healthy"

                    worker["heartbeat_age_seconds"] = round(
                        heartbeat_age,
                        2
                    )

                    worker["health"] = health
                    workers.append(worker)

            return {
                "configured_workers": self.worker_count,
                "active_workers": active_workers,
                "running": active_workers > 0,
                "healthy_workers": sum(
                    worker["health"] == "healthy"
                    for worker in workers
                ),
                "unhealthy_workers": sum(
                    worker["health"] == "unhealthy"
                    for worker in workers
                ),
                "workers": workers
            }

    def start(self):
        """Start multiple background worker threads."""

        with self._lock:

            if any(
                thread.is_alive()
                for thread in self._threads
            ):
                logger.warning(
                    "Background workers are already running"
                )
                return False

            self._stop_event.clear()
            self._threads = []

            with self._monitor_lock:
                self._worker_stats = {}

                for worker_number in range(
                    1,
                    self.worker_count + 1
                ):
                    worker_id = (
                        f"webhook-worker-{worker_number}"
                    )

                    self._worker_stats[worker_id] = (
                        self._initialize_worker_stats(
                            worker_id
                        )
                    )

            for worker_number in range(
                1,
                self.worker_count + 1
            ):
                worker_id = (
                    f"webhook-worker-{worker_number}"
                )

                thread = threading.Thread(
                    target=self._run,
                    args=(worker_id,),
                    name=worker_id,
                    daemon=True
                )

                self._threads.append(thread)
                thread.start()

            logger.info(
                "Background webhook workers started",
                extra={
                    "worker_count": self.worker_count
                }
            )

            return True

    def stop(self, timeout=5):
        """
        Stop all background threads gracefully
        within the specified total timeout.
        """

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout < 0
        ):
            raise ValueError(
                "timeout must be a non-negative number"
            )

        with self._lock:
            if not self._threads:
                return True

            self._stop_event.set()
            threads = list(self._threads)

        deadline = time.monotonic() + timeout
        all_stopped = True

        for thread in threads:
            remaining_time = max(
                0,
                deadline - time.monotonic()
            )

            thread.join(timeout=remaining_time)

            if thread.is_alive():
                all_stopped = False

                logger.warning(
                    "Background worker did not stop within timeout",
                    extra={
                        "worker_name": thread.name
                    }
                )

        if not all_stopped:
            return False

        with self._lock:
            self._threads = []

        logger.info(
            "All background webhook workers stopped"
        )

        return True
