import threading

from src.worker_runner import WorkerRunner


class FakeWorker:
    """Simulates a webhook worker for testing."""

    def __init__(self):
        self.calls = 0
        self.executed = threading.Event()

    def run_once(self):
        self.calls += 1
        self.executed.set()
        return []


def test_worker_runner_starts_and_processes_jobs():
    worker = FakeWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    started = runner.start()

    assert started is True
    assert worker.executed.wait(timeout=2)

    stopped = runner.stop()

    assert stopped is True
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

    def run_once(self):
        self.calls += 1

        if self.calls == 1:
            raise RuntimeError("Simulated worker failure")

        self.recovered.set()
        return []


def test_worker_runner_recovers_from_worker_exception():
    worker = UnstableWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    assert runner.start() is True

    # The worker should recover after its first failure.
    assert worker.recovered.wait(timeout=2)

    assert runner.stop() is True

    assert worker.calls >= 2
    
def test_worker_runner_stops_background_thread():
    worker = FakeWorker()
    runner = WorkerRunner(worker, poll_interval=0.01)

    assert runner.start() is True
    assert worker.executed.wait(timeout=2)

    thread = runner._thread

    assert thread is not None
    assert thread.is_alive()

    assert runner.stop() is True

    assert not thread.is_alive()
    assert runner._thread is None