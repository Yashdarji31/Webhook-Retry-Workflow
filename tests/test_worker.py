import pytest
import threading

from src.worker_runner import WorkerRunner

from src.database import Database
from src.retry_scheduler import RetryScheduler
from src.worker import WebhookWorker
from src.approval import ApprovalManager
from datetime import datetime, timedelta, timezone

@pytest.fixture
def worker(tmp_path):
    """
    Create a worker with an isolated temporary SQLite database.
    """

    database_path = tmp_path / "test_worker.db"
    database = Database(db_path=database_path)

    scheduler = RetryScheduler(database=database)

    return WebhookWorker(
        scheduler=scheduler,
        database=database
    )


@pytest.fixture
def sample_payload():
    return {
        "event_id": "WORKER-001",
        "customer": "Yash",
        "processed": True
    }


def test_worker_completes_successful_job(
    worker,
    sample_payload
):
    """
    A successful delivery should complete the retry job.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-001",
        payload=sample_payload,
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-001")

    assert len(results) == 1
    assert results[0]["status"] == "completed"

    assert job["status"] == "completed"
    assert job["attempt_number"] == 0



def test_worker_reschedules_temporary_failure(
    worker,
    sample_payload
):
    """
    A temporary failure should schedule another attempt.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-002",
        payload={
            **sample_payload,
            "event_id": "WORKER-002"
        },
        retry_config={
            "failures_before_success": 1,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-002")

    assert len(results) == 1
    assert results[0]["status"] == "scheduled"

    assert job["status"] == "scheduled"
    assert job["attempt_number"] == 1
    assert job["last_error"] is not None
    assert job["claimed_at"] is None



def test_worker_fails_when_retry_limit_is_exhausted(
    worker,
    sample_payload
):
    """
    A temporary failure should become permanent
    when the retry limit is exhausted.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-003",
        payload={
            **sample_payload,
            "event_id": "WORKER-003"
        },
        retry_config={
            "failures_before_success": 5,
            "max_retries": 0,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=0,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-003")

    assert len(results) == 1
    assert results[0]["status"] == "failed"

    assert job["status"] == "failed"
    assert "Maximum retry attempts exhausted" in job["last_error"]


def test_worker_processes_multiple_jobs(
    worker,
    sample_payload
):
    """
    The worker should process all claimed due jobs.
    """

    for event_id in ["WORKER-004", "WORKER-005"]:
        worker.scheduler.schedule_retry(
            event_id=event_id,
            payload={
                **sample_payload,
                "event_id": event_id
            },
            retry_config={
                "failures_before_success": 0,
                "max_retries": 3,
                "base_delay": 1
            },
            attempt_number=0,
            max_retries=3,
            delay=0
        )

    results = worker.run_once(limit=2)

    assert len(results) == 2

    assert all(
        result["status"] == "completed"
        for result in results
    )

    for event_id in ["WORKER-004", "WORKER-005"]:
        job = worker.scheduler.get_job(event_id)
        assert job["status"] == "completed"


def test_worker_does_not_process_completed_job_again(
    worker,
    sample_payload
):
    """
    A completed job must not be claimed or processed again.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-006",
        payload={
            **sample_payload,
            "event_id": "WORKER-006"
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    first_results = worker.run_once()
    second_results = worker.run_once()

    assert len(first_results) == 1
    assert first_results[0]["status"] == "completed"

    assert second_results == []

    job = worker.scheduler.get_job("WORKER-006")
    assert job["status"] == "completed"


def test_worker_restores_previous_attempt_count(
    worker,
    sample_payload
):
    """
    The worker should continue from the persisted attempt count.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-007",
        payload={
            **sample_payload,
            "event_id": "WORKER-007"
        },
        retry_config={
            "failures_before_success": 2,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=1,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-007")

    assert len(results) == 1
    assert results[0]["status"] == "scheduled"

    # The worker should continue with attempt number 2.
    assert results[0]["attempt_number"] == 2
    assert job["attempt_number"] == 2
    assert job["status"] == "scheduled"


def test_worker_does_not_retry_permanent_failure(
    worker,
    sample_payload,
    monkeypatch
):
    """
    Permanent delivery failures should mark the job as failed
    without scheduling another retry.
    """

    from src import worker as worker_module

    def simulate_permanent_failure(**kwargs):
        return {
            "status": "failed",
            "message": "Invalid destination URL",
            "attempts": 1,
            "result": None
        }

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_permanent_failure
    )

    worker.scheduler.schedule_retry(
        event_id="WORKER-008",
        payload={
            **sample_payload,
            "event_id": "WORKER-008"
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-008")

    assert len(results) == 1
    assert results[0]["status"] == "failed"

    assert job["status"] == "failed"
    assert job["last_error"] == "Invalid destination URL"


def test_worker_handles_unexpected_processing_exception(
    worker,
    sample_payload,
    monkeypatch
):
    """
    An unexpected processing exception should not crash
    the worker or leave the job stuck in processing.
    """

    def simulate_unexpected_error(**kwargs):
        raise RuntimeError("Unexpected connector error")

    monkeypatch.setattr(
        "src.worker.execute_single_attempt",
        simulate_unexpected_error
    )

    worker.scheduler.schedule_retry(
        event_id="WORKER-009",
        payload={
            **sample_payload,
            "event_id": "WORKER-009"
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-009")

    assert len(results) == 1
    assert results[0]["status"] == "failed"

    assert job["status"] == "failed"
    assert job["last_error"] == (
        "Unexpected worker processing error"
    )
    assert job["claimed_at"] is None


def test_worker_respects_batch_limit(
    worker,
    sample_payload
):
    """
    The worker should process no more than the requested
    number of jobs in one cycle.
    """

    event_ids = [
        "WORKER-010",
        "WORKER-011",
        "WORKER-012"
    ]

    for event_id in event_ids:
        worker.scheduler.schedule_retry(
            event_id=event_id,
            payload={
                **sample_payload,
                "event_id": event_id
            },
            retry_config={
                "failures_before_success": 0,
                "max_retries": 3,
                "base_delay": 1
            },
            attempt_number=0,
            max_retries=3,
            delay=0
        )

    first_results = worker.run_once(limit=2)

    assert len(first_results) == 2

    second_results = worker.run_once(limit=2)

    assert len(second_results) == 1

    for event_id in event_ids:
        job = worker.scheduler.get_job(event_id)
        assert job["status"] == "completed"


def test_worker_does_not_process_future_jobs(
    worker,
    sample_payload
):
    """
    Jobs scheduled for the future must not be processed early.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-013",
        payload={
            **sample_payload,
            "event_id": "WORKER-013"
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=3600
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-013")

    assert results == []
    assert job["status"] == "scheduled"
    assert job["attempt_number"] == 0


def test_worker_uses_exponential_backoff(
    worker,
    sample_payload
):
    """
    Retry delay should increase exponentially
    after each temporary failure.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-014",
        payload={
            **sample_payload,
            "event_id": "WORKER-014"
        },
        retry_config={
            "failures_before_success": 3,
            "max_retries": 3,
            "base_delay": 2
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-014")

    assert results[0]["status"] == "scheduled"

    # First retry: 2 seconds.
    assert results[0]["retry_delay"] == 2

    assert job["attempt_number"] == 1
    assert job["status"] == "scheduled"


def test_worker_respects_maximum_retry_delay(
    worker,
    sample_payload
):
    """
    Exponential backoff must never exceed the configured
    maximum retry delay.
    """

    worker.scheduler.schedule_retry(
        event_id="WORKER-015",
        payload={
            **sample_payload,
            "event_id": "WORKER-015"
        },
        retry_config={
            "failures_before_success": 5,
            "max_retries": 3,
            "base_delay": 60
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    assert len(results) == 1
    assert results[0]["status"] == "scheduled"

    # Maximum permitted delay is 60 seconds.
    assert results[0]["retry_delay"] == 60

    job = worker.scheduler.get_job("WORKER-015")

    assert job["attempt_number"] == 1
    assert job["status"] == "scheduled"


def test_worker_respects_retry_after(
    worker,
    sample_payload,
    monkeypatch
):
    """
    The worker should use Retry-After when supplied
    by the external service.
    """

    from src import worker as worker_module

    def simulate_retry_after(**kwargs):
        return {
            "status": "retry",
            "message": "Rate limit exceeded",
            "attempts": 1,
            "result": {
                "success": False,
                "status_code": 429,
                "retry_after": 10
            }
        }

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_retry_after
    )

    worker.scheduler.schedule_retry(
        event_id="WORKER-016",
        payload={
            **sample_payload,
            "event_id": "WORKER-016"
        },
        retry_config={
            "failures_before_success": 5,
            "max_retries": 3,
            "base_delay": 2
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    assert len(results) == 1
    assert results[0]["status"] == "scheduled"

    # Retry-After takes precedence over exponential backoff.
    assert results[0]["retry_delay"] == 10

    job = worker.scheduler.get_job("WORKER-016")

    assert job["attempt_number"] == 1
    assert job["status"] == "scheduled"


def test_worker_caps_retry_after_delay(
    worker,
    sample_payload,
    monkeypatch
):
    """
    Retry-After values must not exceed MAX_RETRY_DELAY.
    """

    from src import worker as worker_module

    def simulate_large_retry_after(**kwargs):
        return {
            "status": "retry",
            "message": "Rate limit exceeded",
            "attempts": 1,
            "result": {
                "success": False,
                "status_code": 429,
                "retry_after": 500
            }
        }

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_large_retry_after
    )

    worker.scheduler.schedule_retry(
        event_id="WORKER-017",
        payload={
            **sample_payload,
            "event_id": "WORKER-017"
        },
        retry_config={
            "failures_before_success": 5,
            "max_retries": 3,
            "base_delay": 2
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    results = worker.run_once()

    assert len(results) == 1
    assert results[0]["status"] == "scheduled"

    assert results[0]["retry_delay"] == 60

    job = worker.scheduler.get_job("WORKER-017")

    assert job["status"] == "scheduled"
    assert job["attempt_number"] == 1


def test_worker_recovers_stale_jobs(
    worker,
    sample_payload
):
    """
    The worker should recover jobs left in processing
    after a worker crash.
    """

    from datetime import datetime, timedelta, timezone

    worker.scheduler.schedule_retry(
        event_id="WORKER-018",
        payload={
            **sample_payload,
            "event_id": "WORKER-018"
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    # Claim the job, simulating a worker that crashes.
    claimed_jobs = worker.scheduler.claim_due_jobs()

    assert len(claimed_jobs) == 1

    # Simulate an expired worker lease.
    stale_time = (
        datetime.now(timezone.utc) - timedelta(minutes=10)
    ).strftime("%Y-%m-%d %H:%M:%S")

    with worker.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET claimed_at = ?
            WHERE event_id = ?
            """,
            (stale_time, "WORKER-018")
        )

    # The worker should recover the stale job and process it.
    results = worker.run_once()

    job = worker.scheduler.get_job("WORKER-018")

    assert len(results) == 1
    assert results[0]["status"] == "completed"

    assert job["status"] == "completed"
    assert job["claimed_at"] is None

def test_worker_marks_approval_processed_after_success(
    worker,
    sample_payload
):
    """
    Successful delivery should also update approval status.
    """

    approval_manager = ApprovalManager(worker.database)
    worker.approval_manager = approval_manager

    # Create and approve the event.
    approval_manager.request_approval(
        "WORKER-001",
        sample_payload
    )

    approval_manager.approve_event("WORKER-001")

    # Schedule the persistent retry job.
    worker.scheduler.schedule_retry(
        event_id="WORKER-001",
        payload=sample_payload,
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    # Execute the worker.
    results = worker.run_once()

    # Retrieve both database records.
    job = worker.scheduler.get_job("WORKER-001")
    approval = approval_manager.get_approval("WORKER-001")

    assert results[0]["status"] == "completed"
    assert job["status"] == "completed"
    assert approval["status"] == "processed"


def test_multiple_workers_process_jobs_concurrently(
    worker,
    sample_payload,
    monkeypatch
):
    """
    Multiple background workers should process different
    SQLite retry jobs concurrently without duplicate claims.
    """

    from src import worker as worker_module

    worker_count = 2

    # Synchronize both jobs so they must be executing
    # simultaneously before either delivery can finish.
    barrier = threading.Barrier(worker_count)
    both_started = threading.Event()

    processed_event_ids = []
    processed_lock = threading.Lock()

    def simulate_concurrent_delivery(**kwargs):
        event_id = kwargs["event_id"]

        with processed_lock:
            processed_event_ids.append(event_id)

        # Both workers must reach this point together.
        barrier.wait(timeout=5)

        both_started.set()

        return {
            "status": "success",
            "message": "Webhook delivered successfully",
            "attempts": 1,
            "result": {
                "success": True,
                "event_id": event_id
            }
        }

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_concurrent_delivery
    )

    event_ids = [
        "CONCURRENT-001",
        "CONCURRENT-002"
    ]

    # Schedule two independent retry jobs.
    for event_id in event_ids:
        worker.scheduler.schedule_retry(
            event_id=event_id,
            payload={
                **sample_payload,
                "event_id": event_id
            },
            retry_config={
                "failures_before_success": 0,
                "max_retries": 3,
                "base_delay": 1
            },
            attempt_number=0,
            max_retries=3,
            delay=0
        )

    runner = WorkerRunner(
        worker=worker,
        poll_interval=0.01,
        worker_count=worker_count
    )

    try:
        assert runner.start() is True

        # Both jobs must reach the delivery function together.
        assert both_started.wait(timeout=5)

    finally:
        assert runner.stop(timeout=5) is True

    # Each event must have been delivered exactly once.
    assert sorted(processed_event_ids) == sorted(event_ids)

    assert len(processed_event_ids) == len(set(processed_event_ids))

    # Both jobs must be completed in SQLite.
    for event_id in event_ids:
        job = worker.scheduler.get_job(event_id)

        assert job["status"] == "completed"
        assert job["attempt_number"] == 0
        assert job["claimed_at"] is None


def test_worker_pool_processes_multiple_jobs_without_duplicates(
    worker,
    sample_payload,
    monkeypatch
):
    """
    Three workers should process ten scheduled jobs,
    with genuine concurrency and no duplicate deliveries.
    """

    from src import worker as worker_module

    worker_count = 3
    total_jobs = 10

    barrier = threading.Barrier(worker_count)
    all_jobs_delivered = threading.Event()

    processed_event_ids = []

    active_workers = 0
    max_active_workers = 0
    call_count = 0

    lock = threading.Lock()

    def simulate_delivery(**kwargs):
        nonlocal active_workers
        nonlocal max_active_workers
        nonlocal call_count

        event_id = kwargs["event_id"]

        with lock:
            call_count += 1
            current_call = call_count

            active_workers += 1
            max_active_workers = max(
                max_active_workers,
                active_workers
            )

            processed_event_ids.append(event_id)

            if len(processed_event_ids) == total_jobs:
                all_jobs_delivered.set()

        try:
            # Force the first three jobs to execute together.
            if current_call <= worker_count:
                barrier.wait(timeout=5)

            return {
                "status": "success",
                "message": "Webhook delivered successfully",
                "attempts": 1,
                "result": {
                    "success": True,
                    "event_id": event_id
                }
            }

        finally:
            with lock:
                active_workers -= 1

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_delivery
    )

    event_ids = [
        f"BATCH-{number:03d}"
        for number in range(1, total_jobs + 1)
    ]

    # Schedule ten independent jobs.
    for event_id in event_ids:
        worker.scheduler.schedule_retry(
            event_id=event_id,
            payload={
                **sample_payload,
                "event_id": event_id
            },
            retry_config={
                "failures_before_success": 0,
                "max_retries": 3,
                "base_delay": 1
            },
            attempt_number=0,
            max_retries=3,
            delay=0
        )

    runner = WorkerRunner(
        worker=worker,
        poll_interval=0.01,
        worker_count=worker_count
    )

    try:
        assert runner.start() is True

        assert all_jobs_delivered.wait(timeout=10)

    finally:
        assert runner.stop(timeout=10) is True

    # All ten events must be delivered.
    assert len(processed_event_ids) == total_jobs

    assert sorted(processed_event_ids) == sorted(event_ids)

    # No event may be delivered more than once.
    assert len(processed_event_ids) == len(
        set(processed_event_ids)
    )

    # At least three deliveries must overlap.
    assert max_active_workers >= worker_count

    # Verify final persistent database states.
    for event_id in event_ids:
        job = worker.scheduler.get_job(event_id)

        assert job["status"] == "completed"
        assert job["claimed_at"] is None


def test_worker_recovers_job_after_actual_thread_crash(
    worker,
    sample_payload,
    monkeypatch
):
    """
    A replacement worker should recover a job abandoned
    by a background thread that terminates unexpectedly.
    """

    from src import worker as worker_module
    from src.worker_runner import WorkerRunner

    event_id = "CRASH-RECOVERY-001"

    worker.scheduler.schedule_retry(
        event_id=event_id,
        payload={
            **sample_payload,
            "event_id": event_id
        },
        retry_config={
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        },
        attempt_number=0,
        max_retries=3,
        delay=0
    )

    original_execute = worker_module.execute_single_attempt

    crash_occurred = threading.Event()

    crash_captured = threading.Event()

    def capture_thread_exception(args):
        if args.exc_type is SystemExit:
            crash_captured.set()

    monkeypatch.setattr(
        threading,
        "excepthook",
        capture_thread_exception
    )

    def simulate_worker_crash(**kwargs):
        crash_occurred.set()

        # Simulate abrupt thread termination.
        raise SystemExit("Simulated worker crash")

    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        simulate_worker_crash
    )

    crashed_runner = WorkerRunner(
        worker=worker,
        poll_interval=0.01,
        worker_count=1
    )

    assert crashed_runner.start() is True

    try:
        assert crash_occurred.wait(timeout=5)

        crashed_thread = crashed_runner._threads[0]
        crashed_thread.join(timeout=5)

        assert crash_captured.is_set()

    finally:
        assert crashed_runner.stop(timeout=5) is True

    # The crashed worker must leave the job in processing.
    job = worker.scheduler.get_job(event_id)

    assert job["status"] == "processing"
    assert job["claimed_at"] is not None

    # Simulate the lease expiring.
    stale_time = (
        datetime.now(timezone.utc) - timedelta(minutes=10)
    ).strftime("%Y-%m-%d %H:%M:%S")

    with worker.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET claimed_at = ?
            WHERE event_id = ?
            """,
            (stale_time, event_id)
        )

    # Restore normal delivery execution.
    monkeypatch.setattr(
        worker_module,
        "execute_single_attempt",
        original_execute
    )

    # Start a replacement worker.
    replacement_runner = WorkerRunner(
        worker=worker,
        poll_interval=0.01,
        worker_count=1
    )

    try:
        assert replacement_runner.start() is True

        recovered = threading.Event()

        # Wait until the replacement worker completes the job.
        import time

        deadline = time.monotonic() + 5

        while time.monotonic() < deadline:
            job = worker.scheduler.get_job(event_id)

            if job["status"] == "completed":
                recovered.set()
                break

            time.sleep(0.01)

        assert recovered.is_set()

    finally:
        assert replacement_runner.stop(timeout=5) is True

    job = worker.scheduler.get_job(event_id)

    assert job["status"] == "completed"
    assert job["claimed_at"] is None
