import logging
import threading
import time

logger = logging.getLogger(__name__)


class WorkerRunner:
    """
    Continuously executes scheduled webhook retry jobs
    using multiple background worker threads.
    """

    def __init__(
        self,
        worker,
        poll_interval=1,
        worker_count=3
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

        self.worker = worker
        self.poll_interval = poll_interval
        self.worker_count = worker_count

        self._stop_event = threading.Event()
        self._threads = []

        # Protect start and stop operations.
        self._lock = threading.Lock()


    def get_status(self):
        """
        Return the current background worker status.
        """

        with self._lock:
            active_workers = sum(
                thread.is_alive()
                for thread in self._threads
            )

            return {
                "configured_workers": self.worker_count,
                "active_workers": active_workers,
                "running": active_workers > 0
            }

    def start(self):
        """
        Start multiple background worker threads.
        """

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

            for worker_number in range(
                1,
                self.worker_count + 1
            ):
                thread = threading.Thread(
                    target=self._run,
                    name=f"webhook-worker-{worker_number}",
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

    def _run(self):
        """
        Continuously claim and process retry jobs.
        """

        while not self._stop_event.is_set():

            try:
                # Each thread claims one job at a time.
                self.worker.run_once(limit=1)

            except Exception:
                logger.exception(
                    "Unexpected error in background worker loop"
                )

            self._stop_event.wait(
                self.poll_interval
            )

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

        # Calculate one shared shutdown deadline.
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
