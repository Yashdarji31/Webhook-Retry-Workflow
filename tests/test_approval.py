import pytest

from src.approval import ApprovalManager
from src.database import Database


@pytest.fixture
def manager(tmp_path):
    database = Database(tmp_path / "test_approval.db")
    return ApprovalManager(database)


def test_request_approval(manager):
    result = manager.request_approval(
        "event_001",
        {"order_id": "ORD101", "amount": 500}
    )

    assert result["status"] == "pending"
    assert manager.get_approval("event_001") is not None


def test_approve_event(manager):
    manager.request_approval(
        "event_002",
        {"order_id": "ORD102"}
    )

    result = manager.approve_event("event_002")

    assert result["status"] == "approved"
    assert manager.get_approval("event_002")["status"] == "approved"


def test_reject_event(manager):
    manager.request_approval(
        "event_003",
        {"order_id": "ORD103"}
    )

    result = manager.reject_event("event_003")

    assert result["status"] == "rejected"
    assert manager.get_approval("event_003")["status"] == "rejected"


def test_approve_nonexistent_event(manager):
    result = manager.approve_event("unknown_event")

    assert result["status"] == "not_found"


def test_reject_nonexistent_event(manager):
    result = manager.reject_event("unknown_event")

    assert result["status"] == "not_found"


def test_duplicate_approval_request(manager):
    manager.request_approval(
        "event_004",
        {"order_id": "ORD104"}
    )

    result = manager.request_approval(
        "event_004",
        {"order_id": "ORD105"}
    )

    assert result["status"] == "pending"
    assert result["message"] == "Approval request already exists"

    approval = manager.get_approval("event_004")

    assert approval["payload"]["order_id"] == "ORD104"


def test_cannot_approve_already_rejected_event(manager):
    manager.request_approval(
        "event_005",
        {"order_id": "ORD105"}
    )

    manager.reject_event("event_005")

    result = manager.approve_event("event_005")

    assert result["status"] == "rejected"
    assert result["message"] == "Approval request has already been decided"


def test_cannot_reject_already_approved_event(manager):
    manager.request_approval(
        "event_006",
        {"order_id": "ORD106"}
    )

    manager.approve_event("event_006")

    result = manager.reject_event("event_006")

    assert result["status"] == "approved"
    assert result["message"] == "Approval request has already been decided"


def test_mark_as_processed(manager):
    manager.request_approval(
        "event_007",
        {"order_id": "ORD107"}
    )

    manager.approve_event("event_007")

    result = manager.mark_as_processed("event_007")

    assert result["status"] == "processed"
    assert manager.get_approval("event_007")["status"] == "processed"


def test_cannot_process_pending_event(manager):
    manager.request_approval(
        "event_008",
        {"order_id": "ORD108"}
    )

    result = manager.mark_as_processed("event_008")

    assert result["status"] == "pending"
    assert result["message"] == "Only approved events can be processed"


def test_cannot_process_rejected_event(manager):
    manager.request_approval(
        "event_009",
        {"order_id": "ORD109"}
    )

    manager.reject_event("event_009")

    result = manager.mark_as_processed("event_009")

    assert result["status"] == "rejected"


def test_cannot_process_event_twice(manager):
    manager.request_approval(
        "event_010",
        {"order_id": "ORD110"}
    )

    manager.approve_event("event_010")
    manager.mark_as_processed("event_010")

    result = manager.mark_as_processed("event_010")

    assert result["status"] == "processed"
    assert result["message"] == "Only approved events can be processed"
