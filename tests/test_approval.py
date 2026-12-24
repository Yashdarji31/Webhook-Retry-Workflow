import pytest

from src.approval import ApprovalManager
from src.database import Database
from concurrent.futures import ThreadPoolExecutor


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


def test_approval_persists_across_manager_instances(tmp_path):
    db_path = tmp_path / "persistent_approval.db"

    first_database = Database(db_path)
    first_manager = ApprovalManager(first_database)

    first_manager.request_approval(
        "EVT-PERSIST-001",
        {
            "event_type": "order.created",
            "data": {
                "order_id": "ORD-001",
                "amount": 500
            }
        }
    )

    second_database = Database(db_path)
    second_manager = ApprovalManager(second_database)

    approval = second_manager.get_approval("EVT-PERSIST-001")

    assert approval is not None
    assert approval["status"] == "pending"
    assert approval["payload"]["data"]["order_id"] == "ORD-001"
    

def test_database_reinitialization_preserves_approval(tmp_path):
    db_path = tmp_path / "reinitialized.db"

    # Create database and store an approval.
    first_database = Database(db_path)
    first_manager = ApprovalManager(first_database)

    first_manager.request_approval(
        "EVT-PERSIST-003",
        {
            "event_type": "order.created",
            "data": {
                "order_id": "ORD-003",
                "amount": 750
            }
        }
    )

    # Initialize the same database again.
    second_database = Database(db_path)
    second_manager = ApprovalManager(second_database)

    # Existing data must remain available.
    approval = second_manager.get_approval("EVT-PERSIST-003")

    assert approval is not None
    assert approval["status"] == "pending"
    assert approval["payload"]["data"]["amount"] == 750
    

from concurrent.futures import ThreadPoolExecutor


def test_concurrent_duplicate_approval_requests(tmp_path):
    db_path = tmp_path / "concurrent_approval.db"

    manager_one = ApprovalManager(Database(db_path))
    manager_two = ApprovalManager(Database(db_path))

    def create_approval(manager):
        return manager.request_approval(
            "EVT-CONCURRENT-001",
            {"order_id": "ORD-CONCURRENT-001"}
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            create_approval,
            [manager_one, manager_two]
        ))

    messages = [result["message"] for result in results]

    assert messages.count("Approval required before processing") == 1
    assert messages.count("Approval request already exists") == 1

    approval = manager_one.get_approval("EVT-CONCURRENT-001")

    assert approval is not None
    assert approval["status"] == "pending"


def test_concurrent_approval_and_rejection(tmp_path):
    db_path = tmp_path / "concurrent_decisions.db"

    manager_one = ApprovalManager(Database(db_path))
    manager_two = ApprovalManager(Database(db_path))

    manager_one.request_approval(
        "EVT-CONCURRENT-002",
        {"order_id": "ORD-CONCURRENT-002"}
    )

    def approve():
        return manager_one.approve_event("EVT-CONCURRENT-002")

    def reject():
        return manager_two.reject_event("EVT-CONCURRENT-002")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda operation: operation(),
            [approve, reject]
        ))

    successful_decisions = [
        result for result in results
        if result["message"] in (
            "Event approved successfully",
            "Event rejected successfully"
        )
    ]

    assert len(successful_decisions) == 1

    final_approval = manager_one.get_approval(
        "EVT-CONCURRENT-002"
    )

    assert final_approval["status"] in ("approved", "rejected")


def test_concurrent_processing_cannot_process_twice(tmp_path):
    db_path = tmp_path / "concurrent_processing.db"

    manager_one = ApprovalManager(Database(db_path))
    manager_two = ApprovalManager(Database(db_path))

    manager_one.request_approval(
        "EVT-CONCURRENT-003",
        {"order_id": "ORD-CONCURRENT-003"}
    )

    manager_one.approve_event("EVT-CONCURRENT-003")

    def process_one():
        return manager_one.mark_as_processed(
            "EVT-CONCURRENT-003"
        )

    def process_two():
        return manager_two.mark_as_processed(
            "EVT-CONCURRENT-003"
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda operation: operation(),
            [process_one, process_two]
        ))

    successful_processing = [
        result for result in results
        if result["message"] == "Event processed successfully"
    ]

    assert len(successful_processing) == 1

    final_approval = manager_one.get_approval(
        "EVT-CONCURRENT-003"
    )

    assert final_approval["status"] == "processed"
