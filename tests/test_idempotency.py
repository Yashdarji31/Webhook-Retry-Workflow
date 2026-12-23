from src.idempotency import EventDeduplicator


def test_new_event_is_not_duplicate():
    deduplicator = EventDeduplicator()

    assert deduplicator.is_duplicate("EVT-001") is False


def test_processed_event_is_duplicate():
    deduplicator = EventDeduplicator()

    deduplicator.mark_as_processed("EVT-001")

    assert deduplicator.is_duplicate("EVT-001") is True


def test_different_events_are_not_duplicates():
    deduplicator = EventDeduplicator()

    deduplicator.mark_as_processed("EVT-001")

    assert deduplicator.is_duplicate("EVT-002") is False


def test_event_can_be_checked_without_registration():
    deduplicator = EventDeduplicator()

    deduplicator.is_duplicate("EVT-001")

    assert deduplicator.is_duplicate("EVT-001") is False
