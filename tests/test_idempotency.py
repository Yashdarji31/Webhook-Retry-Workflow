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
