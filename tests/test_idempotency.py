from concurrent.futures import ThreadPoolExecutor

import pytest

from src.idempotency import EventDeduplicator
from src.database import Database


@pytest.fixture
def deduplicator(tmp_path):
    database = Database(tmp_path / "test_idempotency.db")
    return EventDeduplicator(database)


def test_new_event_is_not_duplicate(deduplicator):
    assert deduplicator.is_duplicate("EVT-001") is False


def test_processed_event_is_duplicate(deduplicator):
    deduplicator.mark_as_processed("EVT-001")

    assert deduplicator.is_duplicate("EVT-001") is True


def test_different_events_are_not_duplicates(deduplicator):
    deduplicator.mark_as_processed("EVT-001")

    assert deduplicator.is_duplicate("EVT-002") is False


def test_event_can_be_checked_without_registration(deduplicator):
    deduplicator.is_duplicate("EVT-001")

    assert deduplicator.is_duplicate("EVT-001") is False


def test_processed_event_persists_across_instances(tmp_path):
    db_path = tmp_path / "persistent_events.db"

    first_database = Database(db_path)
    first_deduplicator = EventDeduplicator(first_database)

    first_deduplicator.mark_as_processed("EVT-PERSIST-002")

    second_database = Database(db_path)
    second_deduplicator = EventDeduplicator(second_database)

    assert second_deduplicator.is_duplicate("EVT-PERSIST-002") is True


def test_new_event_can_be_claimed(deduplicator):
    assert deduplicator.claim_event("EVT-CLAIM-001") is True


def test_event_cannot_be_claimed_twice(deduplicator):
    assert deduplicator.claim_event("EVT-CLAIM-002") is True

    assert deduplicator.claim_event("EVT-CLAIM-002") is False


def test_completed_event_cannot_be_claimed_again(deduplicator):
    deduplicator.claim_event("EVT-CLAIM-003")
    deduplicator.mark_as_processed("EVT-CLAIM-003")

    assert deduplicator.claim_event("EVT-CLAIM-003") is False


def test_failed_event_can_be_claimed_again(deduplicator):
    deduplicator.claim_event("EVT-CLAIM-004")
    deduplicator.mark_as_failed("EVT-CLAIM-004")

    assert deduplicator.claim_event("EVT-CLAIM-004") is True


def test_reclaimed_event_cannot_be_claimed_concurrently(deduplicator):
    deduplicator.claim_event("EVT-CLAIM-005")
    deduplicator.mark_as_failed("EVT-CLAIM-005")

    assert deduplicator.claim_event("EVT-CLAIM-005") is True
    assert deduplicator.claim_event("EVT-CLAIM-005") is False


def test_only_one_concurrent_request_can_claim_event(tmp_path):
    db_path = tmp_path / "concurrent_events.db"

    first_database = Database(db_path)
    second_database = Database(db_path)

    first_deduplicator = EventDeduplicator(first_database)
    second_deduplicator = EventDeduplicator(second_database)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda deduplicator: deduplicator.claim_event(
                    "EVT-CONCURRENT-001"
                ),
                [first_deduplicator, second_deduplicator]
            )
        )

    assert results.count(True) == 1
    assert results.count(False) == 1



def test_processing_event_cannot_be_reclaimed_before_timeout(deduplicator):
    event_id = "EVT-STALE-001"

    assert deduplicator.claim_event(event_id) is True
    assert deduplicator.claim_event(event_id) is False


def test_stale_processing_event_can_be_reclaimed(deduplicator):
    event_id = "EVT-STALE-002"

    assert deduplicator.claim_event(event_id) is True

    # Simulate an event that has been processing for 10 minutes.
    with deduplicator.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE processed_events
            SET updated_at = datetime('now', '-10 minutes')
            WHERE event_id = ?
            """,
            (event_id,)
        )

    assert deduplicator.claim_event(event_id) is True


def test_reclaimed_stale_event_cannot_be_claimed_again(deduplicator):
    event_id = "EVT-STALE-003"

    assert deduplicator.claim_event(event_id) is True

    # Simulate a stale event.
    with deduplicator.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE processed_events
            SET updated_at = datetime('now', '-10 minutes')
            WHERE event_id = ?
            """,
            (event_id,)
        )

    assert deduplicator.claim_event(event_id) is True

    # The timestamp was refreshed, so another claim must fail.
    assert deduplicator.claim_event(event_id) is False


def test_completed_event_cannot_be_reclaimed_after_timeout(deduplicator):
    event_id = "EVT-STALE-004"

    deduplicator.claim_event(event_id)
    deduplicator.mark_as_processed(event_id)

    # Simulate an old completed event.
    with deduplicator.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE processed_events
            SET updated_at = datetime('now', '-10 minutes')
            WHERE event_id = ?
            """,
            (event_id,)
        )

    assert deduplicator.claim_event(event_id) is False



def test_only_one_concurrent_worker_can_reclaim_stale_event(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db_path = tmp_path / "concurrent_stale_events.db"

    first_deduplicator = EventDeduplicator(
        Database(db_path),
        stale_timeout=300
    )

    second_deduplicator = EventDeduplicator(
        Database(db_path),
        stale_timeout=300
    )

    event_id = "EVT-CONCURRENT-STALE-001"

    # First, claim the event.
    assert first_deduplicator.claim_event(event_id) is True

    # Make the event stale.
    with first_deduplicator.database.get_connection() as connection:
        connection.execute(
            """
            UPDATE processed_events
            SET updated_at = datetime('now', '-10 minutes')
            WHERE event_id = ?
            """,
            (event_id,)
        )

    # Two workers attempt recovery simultaneously.
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda deduplicator: deduplicator.claim_event(event_id),
                [first_deduplicator, second_deduplicator]
            )
        )

    assert results.count(True) == 1
    assert results.count(False) == 1
