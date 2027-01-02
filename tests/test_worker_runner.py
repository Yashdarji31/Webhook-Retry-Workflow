import threading
import time
import pytest

from src.worker_runner import WorkerRunner


class FakeWorker:
    """Simulates a webhook worker for testing."""

    def __init__(self):
        self.calls = 0
        self.limits = []
        self.executed = threading.Event()
        self.lock = threading.Lock()

    def run_once(self, limit=10):
        with self.lock:
            self.calls += 1
            self.limits.append(limit)

        self.executed.set()
        return []


def test_worker_runner_starts_and_processes_jobs():
    worker = FakeWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    started = runner.start()

    assert started is True
    assert worker.executed.wait(timeout=2)

    assert runner.stop() is True
    assert worker.calls >= 1


def test_worker_runner_prevents_duplicate_start():
    worker = FakeWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    assert runner.start() is True
    assert worker.executed.wait(timeout=2)

    # Starting an already running worker must be rejected.
    assert runner.start() is False

    assert runner.stop() is True


def test_worker_runner_can_stop_before_start():
    worker = FakeWorker()
    runner = WorkerRunner(worker)

    assert runner.stop() is True
    assert worker.calls == 0


class UnstableWorker:
    """Simulates a worker that fails once and then recovers."""

    def __init__(self):
        self.calls = 0
        self.recovered = threading.Event()
        self.lock = threading.Lock()

    def run_once(self, limit=10):
        with self.lock:
            self.calls += 1
            current_call = self.calls

        if current_call == 1:
            raise RuntimeError("Simulated worker failure")

        self.recovered.set()
        return []


def test_worker_runner_recovers_from_worker_exception():
    worker = UnstableWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    assert runner.start() is True
    assert worker.recovered.wait(timeout=2)

    assert runner.stop() is True
    assert worker.calls >= 2


def test_worker_runner_stops_background_threads():
    worker = FakeWorker()
    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=3
    )

    assert runner.start() is True
    assert worker.executed.wait(timeout=2)

    threads = runner._threads

    assert len(threads) == 3
    assert all(thread.is_alive() for thread in threads)

    assert runner.stop() is True

    assert all(not thread.is_alive() for thread in threads)
    assert runner._threads == []


def test_worker_runner_uses_one_job_per_thread():
    worker = FakeWorker()
    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=3
    )

    assert runner.start() is True
    assert worker.executed.wait(timeout=2)

    assert runner.stop() is True

    assert worker.calls >= 3
    assert all(limit == 1 for limit in worker.limits)

def test_worker_runner_finishes_active_job_before_stopping():
    class SlowWorker:
        def __init__(self):
            self.started = threading.Event()
            self.release = threading.Event()
            self.finished = threading.Event()

        def run_once(self, limit=10):
            self.started.set()

            # Simulate a job currently being processed.
            self.release.wait(timeout=5)

            self.finished.set()
            return []

    worker = SlowWorker()

    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=1
    )

    assert runner.start() is True

    # Wait until the worker starts processing.
    assert worker.started.wait(timeout=2)

    result = {}

    def stop_runner():
        result["stopped"] = runner.stop(timeout=3)

    stop_thread = threading.Thread(target=stop_runner)
    stop_thread.start()

    try:
        # Wait until stop() has actually requested shutdown.
        assert runner._stop_event.wait(timeout=2)

        # Allow the active job to finish.
        worker.release.set()

        stop_thread.join(timeout=5)

        assert not stop_thread.is_alive()
        assert result["stopped"] is True
        assert worker.finished.is_set()

    finally:
        worker.release.set()
        if stop_thread.is_alive():
            stop_thread.join(timeout=5)

    assert runner._threads == []

def test_worker_runner_returns_false_when_shutdown_times_out():
    class SlowWorker:
        def __init__(self):
            self.started = threading.Event()
            self.release = threading.Event()

        def run_once(self, limit=10):
            self.started.set()
            self.release.wait(timeout=5)
            return []

    worker = SlowWorker()

    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=1
    )

    assert runner.start() is True
    assert worker.started.wait(timeout=2)

    # Shutdown should time out because the job is still running.
    assert runner.stop(timeout=0.1) is False

    # Release the active job.
    worker.release.set()

    # A second stop call should successfully clean up the thread.
    assert runner.stop(timeout=2) is True

    assert runner._threads == []

def test_worker_runner_status_before_start():
    worker = FakeWorker()
    runner = WorkerRunner(
        worker,
        worker_count=3
    )

    status = runner.get_status()

    assert status["configured_workers"] == 3
    assert status["active_workers"] == 0
    assert status["running"] is False
    assert status["healthy_workers"] == 0
    assert status["unhealthy_workers"] == 0
    assert status["workers"] == []


def test_worker_runner_status_while_running():
    worker = FakeWorker()
    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=3
    )

    assert runner.start() is True

    try:
        assert worker.executed.wait(timeout=2)

        status = runner.get_status()

        assert status["configured_workers"] == 3
        assert status["active_workers"] == 3
        assert status["running"] is True
        assert status["healthy_workers"] == 3
        assert status["unhealthy_workers"] == 0
        assert len(status["workers"]) == 3

        for worker_status in status["workers"]:
            assert worker_status["health"] == "healthy"
            assert worker_status["status"] in ("idle", "running")
            assert worker_status["worker_id"] is not None

    finally:
        assert runner.stop() is True

def test_worker_runner_detects_blocked_worker():
    class BlockingWorker:
        def __init__(self):
            self.started = threading.Event()
            self.release = threading.Event()

        def run_once(self, limit=1):
            self.started.set()
            self.release.wait(timeout=2)
            return []

    worker = BlockingWorker()

    runner = WorkerRunner(
        worker,
        poll_interval=0.01,
        worker_count=1,
        heartbeat_interval=0.05,
        heartbeat_timeout=0.2
    )

    assert runner.start() is True

    try:
        assert worker.started.wait(timeout=2)

        time.sleep(0.3)

        status = runner.get_status()

        assert status["active_workers"] == 1
        assert status["healthy_workers"] == 0
        assert status["unhealthy_workers"] == 1
        assert status["workers"][0]["health"] == "unhealthy"

    finally:
        worker.release.set()
        assert runner.stop(timeout=2) is True


@pytest.mark.parametrize(
    "heartbeat_interval, heartbeat_timeout",
    [
        (0, 10),
        (-1, 10),
        (True, 10),
        ("1", 10),
        (None, 10),
        (1, 0),
        (1, -1),
        (1, True),
        (1, "10"),
        (1, None),
        (2, 2),
        (3, 2),
    ]
)
def test_worker_runner_validates_heartbeat_configuration(
    heartbeat_interval,
    heartbeat_timeout
):
    with pytest.raises(ValueError):
        WorkerRunner(
            FakeWorker(),
            heartbeat_interval=heartbeat_interval,
            heartbeat_timeout=heartbeat_timeout
        )
