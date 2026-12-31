import threading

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
