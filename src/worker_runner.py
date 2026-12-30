import logging
import threading

logger = logging.getLogger(__name__)


class WorkerRunner:
    """
    Continuously executes scheduled webhook retry jobs
    in a dedicated background thread.
    """

    def __init__(self, worker, poll_interval=1):
        self.worker = worker
        self.poll_interval = poll_interval

        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        """
        Start the background worker thread.
        """

        if self._thread is not None and self._thread.is_alive():
            logger.warning("Background worker is already running")
            return False

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run,
            name="webhook-worker",
            daemon=True
        )

        self._thread.start()

        logger.info("Background webhook worker started")

        return True

    def _run(self):
        """
        Continuously poll the retry scheduler.
        """

        while not self._stop_event.is_set():

            try:
                self.worker.run_once()

            except Exception:
                logger.exception(
                    "Unexpected error in background worker loop"
                )

            self._stop_event.wait(self.poll_interval)

    def stop(self, timeout=5):
        """
        Request worker shutdown and wait for the thread.
        """

        if self._thread is None:
            return True

        self._stop_event.set()

        self._thread.join(timeout=timeout)

        if self._thread.is_alive():
            logger.warning(
                "Background worker did not stop within timeout"
            )
            return False

        logger.info("Background webhook worker stopped")

        self._thread = None

        return True
