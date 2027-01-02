import pytest

from src.database import Database
from src.retry_scheduler import RetryScheduler
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

@pytest.fixture
def scheduler(tmp_path):
    """
    Create a scheduler using an isolated temporary SQLite database.
    """

    database_path = tmp_path / "test_retry.db"
    database = Database(db_path=database_path)

    return RetryScheduler(database=database)


@pytest.fixture
def sample_data():
    return {
        "event_id": "TEST-1001",
        "payload": {
            "event_id": "TEST-1001",
            "event_type": "order.created",
            "data": {
                "order_id": "ORD-1001",
                "amount": 500
            }
        },
        "retry_config": {
            "max_retries": 3,
            "base_delay": 2,
            "failures_before_success": 1
        },
        "attempt_number": 1,
        "max_retries": 3,
        "delay": 0
    }


def test_schedule_retry_successfully(scheduler, sample_data):
    result = scheduler.schedule_retry(**sample_data)

    assert result["event_id"] == "TEST-1001"
    assert result["status"] == "scheduled"
    assert result["next_retry_at"] is not None

    job = scheduler.get_job("TEST-1001")

    assert job is not None
    assert job["status"] == "scheduled"
    assert job["attempt_number"] == 1
    assert job["max_retries"] == 3


def test_schedule_retry_prevents_duplicate_event(
    scheduler,
    sample_data
):
    first_result = scheduler.schedule_retry(**sample_data)
    second_result = scheduler.schedule_retry(**sample_data)

    assert first_result["status"] == "scheduled"
    assert second_result["status"] == "already_exists"

    assert scheduler.get_job("TEST-1001") is not None


def test_get_job_returns_none_for_unknown_event(scheduler):
    result = scheduler.get_job("UNKNOWN-EVENT")

    assert result is None


def test_get_job_restores_json_data(scheduler, sample_data):
    scheduler.schedule_retry(**sample_data)

    job = scheduler.get_job("TEST-1001")

    assert isinstance(job["payload"], dict)
    assert isinstance(job["retry_config"], dict)
    assert job["payload"]["data"]["amount"] == 500
    assert job["retry_config"]["base_delay"] == 2


def test_get_due_jobs_returns_scheduled_jobs(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    jobs = scheduler.get_due_jobs()

    assert len(jobs) == 1
    assert jobs[0]["event_id"] == "TEST-1001"


def test_get_due_jobs_respects_limit(scheduler, sample_data):
    for index in range(3):
        data = sample_data.copy()
        data["event_id"] = f"TEST-{index}"
        data["payload"] = {
            **sample_data["payload"],
            "event_id": f"TEST-{index}"
        }

        scheduler.schedule_retry(**data)

    jobs = scheduler.get_due_jobs(limit=2)

    assert len(jobs) == 2


def test_get_due_jobs_rejects_invalid_limit(scheduler):
    with pytest.raises(ValueError):
        scheduler.get_due_jobs(limit=0)


def test_schedule_retry_rejects_invalid_event_id(
    scheduler,
    sample_data
):
    sample_data["event_id"] = ""

    with pytest.raises(ValueError):
        scheduler.schedule_retry(**sample_data)


def test_schedule_retry_rejects_invalid_payload(
    scheduler,
    sample_data
):
    sample_data["payload"] = {}

    with pytest.raises(ValueError):
        scheduler.schedule_retry(**sample_data)


def test_schedule_retry_rejects_negative_delay(
    scheduler,
    sample_data
):
    sample_data["delay"] = -1

    with pytest.raises(ValueError):
        scheduler.schedule_retry(**sample_data)


def test_schedule_retry_rejects_negative_attempt_number(
    scheduler,
    sample_data
):
    sample_data["attempt_number"] = -1

    with pytest.raises(ValueError):
        scheduler.schedule_retry(**sample_data)


def test_schedule_retry_rejects_negative_max_retries(
    scheduler,
    sample_data
):
    sample_data["max_retries"] = -1

    with pytest.raises(ValueError):
        scheduler.schedule_retry(**sample_data)


def test_mark_job_completed(scheduler, sample_data):
    scheduler.schedule_retry(**sample_data)

    with scheduler.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET status = 'processing'
            WHERE event_id = ?
            """,
            ("TEST-1001",)
        )

    result = scheduler.mark_job_completed("TEST-1001")

    assert result is True
    assert scheduler.get_job("TEST-1001")["status"] == "completed"
    assert scheduler.get_job("TEST-1001")["attempt_number"] == (
        sample_data["attempt_number"] + 1
    )


def test_mark_job_failed(scheduler, sample_data):
    scheduler.schedule_retry(**sample_data)

    with scheduler.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET status = 'processing'
            WHERE event_id = ?
            """,
            ("TEST-1001",)
        )

    result = scheduler.mark_job_failed(
        "TEST-1001",
        "Connection timeout"
    )

    job = scheduler.get_job("TEST-1001")

    assert result is True
    assert job["status"] == "failed"
    assert job["last_error"] == "Connection timeout"
    assert job["attempt_number"] == 2


def test_mark_job_completed_rejects_non_processing_job(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    result = scheduler.mark_job_completed("TEST-1001")

    assert result is False



def test_claim_due_jobs_marks_jobs_as_processing(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    jobs = scheduler.claim_due_jobs()

    assert len(jobs) == 1
    assert jobs[0]["event_id"] == "TEST-1001"
    assert jobs[0]["status"] == "processing"

    stored_job = scheduler.get_job("TEST-1001")

    assert stored_job["status"] == "processing"


def test_claim_due_jobs_does_not_claim_same_job_twice(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    first_claim = scheduler.claim_due_jobs()
    second_claim = scheduler.claim_due_jobs()

    assert len(first_claim) == 1
    assert len(second_claim) == 0


def test_claim_due_jobs_respects_limit(
    scheduler,
    sample_data
):
    for index in range(3):
        data = sample_data.copy()
        data["event_id"] = f"TEST-{index}"
        data["payload"] = {
            **sample_data["payload"],
            "event_id": f"TEST-{index}"
        }

        scheduler.schedule_retry(**data)

    jobs = scheduler.claim_due_jobs(limit=2)

    assert len(jobs) == 2

    remaining_jobs = scheduler.get_due_jobs()

    assert len(remaining_jobs) == 1


def test_claim_due_jobs_rejects_invalid_limit(scheduler):
    with pytest.raises(ValueError):
        scheduler.claim_due_jobs(limit=0)



def test_recover_stale_jobs(scheduler, sample_data):
    scheduler.schedule_retry(**sample_data)

    # Simulate a job claimed by a worker long ago.
    with scheduler.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET status = 'processing',
                claimed_at = '2020-01-01 00:00:00'
            WHERE event_id = ?
            """,
            ("TEST-1001",)
        )

    recovered = scheduler.recover_stale_jobs(
        timeout_seconds=300
    )

    job = scheduler.get_job("TEST-1001")

    assert recovered == ["TEST-1001"]
    assert job["status"] == "scheduled"
    assert job["claimed_at"] is None
    assert job["last_error"] == "Worker lease expired"


def test_concurrent_workers_recover_stale_job_only_once(
    scheduler,
    sample_data
):
    """
    Multiple workers must not recover the same stale job twice.
    """

    scheduler.schedule_retry(**sample_data)

    # Simulate a job abandoned by a crashed worker.
    with scheduler.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET status = 'processing',
                claimed_at = '2020-01-01 00:00:00'
            WHERE event_id = ?
            """,
            ("TEST-1001",)
        )

    barrier = Barrier(2)

    def recover_job():
        barrier.wait(timeout=5)

        return scheduler.recover_stale_jobs(
            timeout_seconds=300
        )

    # Execute recovery simultaneously from two threads.
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(recover_job)
            for _ in range(2)
        ]

        results = [
            future.result(timeout=10)
            for future in futures
        ]

    job = scheduler.get_job("TEST-1001")

    # Exactly one worker should recover the job.
    assert results.count(["TEST-1001"]) == 1
    assert results.count([]) == 1

    assert job["status"] == "scheduled"
    assert job["claimed_at"] is None


def test_recover_stale_jobs_does_not_recover_fresh_jobs(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    with scheduler.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE retry_jobs
            SET status = 'processing',
                claimed_at = CURRENT_TIMESTAMP
            WHERE event_id = ?
            """,
            ("TEST-1001",)
        )

    recovered = scheduler.recover_stale_jobs(
        timeout_seconds=300
    )

    job = scheduler.get_job("TEST-1001")

    assert recovered == []
    assert job["status"] == "processing"


def test_recover_stale_jobs_rejects_zero_timeout(scheduler):
    with pytest.raises(ValueError):
        scheduler.recover_stale_jobs(timeout_seconds=0)


def test_recover_stale_jobs_rejects_negative_timeout(scheduler):
    with pytest.raises(ValueError):
        scheduler.recover_stale_jobs(timeout_seconds=-10)



def test_reschedule_job_successfully(scheduler, sample_data):
    scheduler.schedule_retry(**sample_data)
    scheduler.claim_due_jobs()

    result = scheduler.reschedule_job(
        event_id="TEST-1001",
        attempt_number=2,
        delay=10,
        error="Connection timeout"
    )

    job = scheduler.get_job("TEST-1001")

    assert result["status"] == "scheduled"
    assert result["next_retry_at"] is not None
    assert job["status"] == "scheduled"
    assert job["attempt_number"] == 2
    assert job["last_error"] == "Connection timeout"
    assert job["claimed_at"] is None


def test_reschedule_job_rejects_non_processing_job(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)

    result = scheduler.reschedule_job(
        event_id="TEST-1001",
        attempt_number=2,
        delay=5,
        error="Temporary failure"
    )

    assert result["status"] == "not_updated"
    assert result["next_retry_at"] is None


def test_reschedule_job_rejects_unknown_event(scheduler):
    result = scheduler.reschedule_job(
        event_id="UNKNOWN",
        attempt_number=2,
        delay=5,
        error="Temporary failure"
    )

    assert result["status"] == "not_updated"


def test_reschedule_job_rejects_empty_event_id(scheduler):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="",
            attempt_number=2,
            delay=5,
            error="Temporary failure"
        )


def test_reschedule_job_rejects_invalid_attempt_number(scheduler):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="TEST-1001",
            attempt_number=0,
            delay=5,
            error="Temporary failure"
        )


def test_reschedule_job_rejects_boolean_attempt_number(scheduler):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="TEST-1001",
            attempt_number=True,
            delay=5,
            error="Temporary failure"
        )


def test_reschedule_job_rejects_negative_delay(scheduler):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="TEST-1001",
            attempt_number=2,
            delay=-1,
            error="Temporary failure"
        )


def test_reschedule_job_rejects_boolean_delay(scheduler):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="TEST-1001",
            attempt_number=2,
            delay=True,
            error="Temporary failure"
        )


@pytest.mark.parametrize("delay", [float("nan"), float("inf"), float("-inf")])
def test_reschedule_job_rejects_non_finite_delay(
    scheduler,
    delay
):
    with pytest.raises(ValueError):
        scheduler.reschedule_job(
            event_id="TEST-1001",
            attempt_number=2,
            delay=delay,
            error="Temporary failure"
        )


def test_reschedule_job_preserves_payload_and_retry_config(
    scheduler,
    sample_data
):
    scheduler.schedule_retry(**sample_data)
    scheduler.claim_due_jobs()

    scheduler.reschedule_job(
        event_id="TEST-1001",
        attempt_number=2,
        delay=5,
        error="Temporary failure"
    )

    job = scheduler.get_job("TEST-1001")

    assert job["payload"] == sample_data["payload"]
    assert job["retry_config"] == sample_data["retry_config"]
    assert job["max_retries"] == 3


def test_get_job_statistics_returns_zero_for_empty_database(
    scheduler
):
    """
    Empty database should return zero for every statistic.
    """

    stats = scheduler.get_job_statistics()

    assert stats == {
        "total_jobs": 0,
        "scheduled_jobs": 0,
        "processing_jobs": 0,
        "completed_jobs": 0,
        "failed_jobs": 0,
        "total_attempts": 0
    }


def test_get_job_statistics_counts_jobs_by_status(
    scheduler,
    sample_data
):
    """
    Statistics should accurately count jobs and attempts.
    """

    # Create four jobs with different statuses.
    for index, status in enumerate([
        "scheduled",
        "processing",
        "completed",
        "failed"
    ]):
        event_id = f"STATS-{index}"

        scheduler.schedule_retry(
            **{
                **sample_data,
                "event_id": event_id,
                "payload": {
                    **sample_data["payload"],
                    "event_id": event_id
                },
                "attempt_number": index
            }
        )

        with scheduler.database.get_connection() as connection:
            connection.execute(
                """
                UPDATE retry_jobs
                SET status = ?
                WHERE event_id = ?
                """,
                (status, event_id)
            )

    stats = scheduler.get_job_statistics()

    assert stats["total_jobs"] == 4
    assert stats["scheduled_jobs"] == 1
    assert stats["processing_jobs"] == 1
    assert stats["completed_jobs"] == 1
    assert stats["failed_jobs"] == 1
    assert stats["total_attempts"] == 6
