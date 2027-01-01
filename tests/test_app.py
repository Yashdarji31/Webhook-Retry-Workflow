import pytest
import app as app_module

from src.database import Database
from src.approval import ApprovalManager
from src.idempotency import EventDeduplicator
from src.retry_scheduler import RetryScheduler
from src.worker import WebhookWorker
from src.worker_runner import WorkerRunner


@pytest.fixture
def client(tmp_path):
    database = Database(tmp_path / "test_app.db")

    app_module.database = database
    app_module.approval_manager = ApprovalManager(database)
    app_module.deduplicator = EventDeduplicator(database)

    # Initialize scheduler using the test database.
    app_module.retry_scheduler = RetryScheduler(database)

    # Initialize worker using shared test components.
    app_module.worker = WebhookWorker(
        scheduler=app_module.retry_scheduler,
        database=database,
        approval_manager=app_module.approval_manager
    )

        # Initialize worker runner using the test worker.
    app_module.worker_runner = WorkerRunner(
        worker=app_module.worker,
        poll_interval=1
    )

    app_module.app.config["TESTING"] = True

    with app_module.app.test_client() as test_client:
        yield test_client


def create_approval_payload(event_id):
    return {
        "event_id": event_id,
        "event_type": "order.created",
        "data": {
            "order_id": f"ORD-{event_id}",
            "amount": 2500
        }
    }


# --------------------------------------------------
# HOME AND HEALTH ENDPOINT TESTS
# --------------------------------------------------

def test_home_endpoint(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json["project"] == "AUTO-049"
    assert response.json["status"] == "running"


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json["status"] == "healthy"


def test_worker_statistics_endpoint_empty_database(client):
    response = client.get("/worker/stats")

    assert response.status_code == 200

    assert response.json["status"] == "success"

    stats = response.json["statistics"]

    assert stats["total_jobs"] == 0
    assert stats["scheduled_jobs"] == 0
    assert stats["processing_jobs"] == 0
    assert stats["completed_jobs"] == 0
    assert stats["failed_jobs"] == 0
    assert stats["total_attempts"] == 0

    assert stats["configured_workers"] == 3
    assert stats["active_workers"] == 0
    assert stats["running"] is False


def test_worker_statistics_endpoint_with_scheduled_job(client):
    app_module.retry_scheduler.schedule_retry(
        event_id="STATS-API-001",
        payload={
            "event_id": "STATS-API-001",
            "event_type": "order.created",
            "data": {
                "order_id": "ORD-STATS-001",
                "amount": 2500
            }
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

    response = client.get("/worker/stats")

    assert response.status_code == 200

    stats = response.json["statistics"]

    assert stats["total_jobs"] == 1
    assert stats["scheduled_jobs"] == 1
    assert stats["processing_jobs"] == 0
    assert stats["completed_jobs"] == 0
    assert stats["failed_jobs"] == 0
    assert stats["total_attempts"] == 0

# --------------------------------------------------
# WEBHOOK ENDPOINT TESTS
# --------------------------------------------------

def test_webhook_endpoint_success(client):
    payload = {
        "event_id": "API-EVT-001",
        "event_type": "order.created",
        "data": {
            "order_id": "API-ORD-001",
            "amount": 2500
        }
    }

    response = client.post("/webhook", json=payload)

    assert response.status_code == 202
    assert response.json["status"] == "pending"


def test_webhook_endpoint_invalid_payload(client):
    payload = {
        "event_id": "API-EVT-INVALID-001",
        "event_type": "invalid.event",
        "data": {}
    }

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400
    assert response.json["status"] == "failed"


def test_webhook_endpoint_non_json(client):
    response = client.post(
        "/webhook",
        data="Not JSON",
        content_type="text/plain"
    )

    assert response.status_code == 415


def test_webhook_endpoint_duplicate_event(client):
    payload = {
        "event_id": "API-EVT-DUPLICATE-001",
        "event_type": "order.created",
        "data": {
            "order_id": "API-ORD-DUPLICATE-001",
            "amount": 3000
        }
    }

    first_response = client.post("/webhook", json=payload)
    second_response = client.post("/webhook", json=payload)

    assert first_response.status_code == 202
    assert second_response.status_code == 409


def test_webhook_endpoint_retry_success(client):
    payload = {
        "event_id": "API-EVT-RETRY-001",
        "event_type": "order.created",
        "data": {
            "order_id": "API-ORD-RETRY-001",
            "amount": 4500
        },
        "failures_before_success": 2,
        "max_retries": 3,
        "base_delay": 0
    }

    response = client.post("/webhook", json=payload)
    assert response.status_code == 202

    approval_response = client.post(
        "/approval/decide",
        json={
            "event_id": "API-EVT-RETRY-001",
            "decision": "approve"
        }
    )

    assert approval_response.status_code == 200

    process_response = client.post(
        "/approval/process",
        json={"event_id": "API-EVT-RETRY-001"}
    )

    assert process_response.status_code == 202
    assert process_response.json["status"] == "queued"

    # Run the background worker for three delivery attempts.
    for _ in range(3):
        app_module.worker.run_once()

    job = app_module.retry_scheduler.get_job(
        "API-EVT-RETRY-001"
    )

    approval = app_module.approval_manager.get_approval(
        "API-EVT-RETRY-001"
    )

    assert job["status"] == "completed"
    assert approval["status"] == "processed"


def test_webhook_endpoint_retry_failure(client):
    payload = {
        "event_id": "API-EVT-RETRY-002",
        "event_type": "order.created",
        "data": {
            "order_id": "API-ORD-RETRY-002",
            "amount": 5500
        },
        "failures_before_success": 5,
        "max_retries": 2,
        "base_delay": 0
    }

    response = client.post("/webhook", json=payload)
    assert response.status_code == 202

    approval_response = client.post(
        "/approval/decide",
        json={
            "event_id": "API-EVT-RETRY-002",
            "decision": "approve"
        }
    )

    assert approval_response.status_code == 200

    process_response = client.post(
        "/approval/process",
        json={"event_id": "API-EVT-RETRY-002"}
    )

    assert process_response.status_code == 202
    assert process_response.json["status"] == "queued"

    # Initial attempt plus two retries.
    for _ in range(3):
        app_module.worker.run_once()

    job = app_module.retry_scheduler.get_job(
        "API-EVT-RETRY-002"
    )

    approval = app_module.approval_manager.get_approval(
        "API-EVT-RETRY-002"
    )

    assert job["status"] == "failed"

    # Failed delivery does not mark approval as processed.
    assert approval["status"] == "approved"


def test_webhook_endpoint_negative_max_retries(client):
    payload = create_approval_payload("API-EVT-NEGATIVE-RETRIES")
    payload["max_retries"] = -1

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400


def test_webhook_endpoint_invalid_base_delay(client):
    payload = create_approval_payload("API-EVT-INVALID-DELAY")
    payload["base_delay"] = "invalid"

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400


def test_webhook_endpoint_negative_failures_before_success(client):
    payload = create_approval_payload("API-EVT-NEGATIVE-FAILURES")
    payload["failures_before_success"] = -1

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400


def test_webhook_endpoint_boolean_max_retries(client):
    payload = create_approval_payload("API-EVT-BOOLEAN-RETRIES")
    payload["max_retries"] = True

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400


def test_webhook_endpoint_boolean_base_delay(client):
    payload = create_approval_payload("API-EVT-BOOLEAN-DELAY")
    payload["base_delay"] = True

    response = client.post("/webhook", json=payload)

    assert response.status_code == 400


# --------------------------------------------------
# APPROVAL REQUEST ENDPOINT TESTS
# --------------------------------------------------

def test_approval_request_success(client):
    payload = create_approval_payload("APP-API-001")

    response = client.post("/approval/request", json=payload)

    assert response.status_code == 202
    assert response.json["status"] == "pending"


def test_approval_request_invalid_payload(client):
    payload = {
        "event_id": "APP-API-002",
        "event_type": "invalid.event",
        "data": {}
    }

    response = client.post("/approval/request", json=payload)

    assert response.status_code == 400
    assert response.json["status"] == "failed"


def test_approval_request_duplicate(client):
    payload = create_approval_payload("APP-API-003")

    first_response = client.post("/approval/request", json=payload)
    second_response = client.post("/approval/request", json=payload)

    assert first_response.status_code == 202
    assert second_response.status_code == 409


def test_approval_request_non_json(client):
    response = client.post(
        "/approval/request",
        data="Not JSON",
        content_type="text/plain"
    )

    assert response.status_code == 415


# --------------------------------------------------
# APPROVAL DECISION ENDPOINT TESTS
# --------------------------------------------------

def test_approval_decision_approve(client):
    payload = create_approval_payload("APP-API-004")

    client.post("/approval/request", json=payload)

    response = client.post(
        "/approval/decide",
        json={
            "event_id": "APP-API-004",
            "decision": "approve"
        }
    )

    assert response.status_code == 200
    assert response.json["status"] == "approved"


def test_approval_decision_reject(client):
    payload = create_approval_payload("APP-API-005")

    client.post("/approval/request", json=payload)

    response = client.post(
        "/approval/decide",
        json={
            "event_id": "APP-API-005",
            "decision": "reject"
        }
    )

    assert response.status_code == 200
    assert response.json["status"] == "rejected"


def test_approval_decision_invalid(client):
    response = client.post(
        "/approval/decide",
        json={
            "event_id": "APP-API-006",
            "decision": "maybe"
        }
    )

    assert response.status_code == 400


def test_approval_decision_event_not_found(client):
    response = client.post(
        "/approval/decide",
        json={
            "event_id": "UNKNOWN-APP-EVENT",
            "decision": "approve"
        }
    )

    assert response.status_code == 404


# --------------------------------------------------
# APPROVED WEBHOOK PROCESSING TESTS
# --------------------------------------------------

def test_approval_process_pending_event(client):
    payload = create_approval_payload("APP-API-007")

    client.post("/approval/request", json=payload)

    response = client.post(
        "/approval/process",
        json={"event_id": "APP-API-007"}
    )

    assert response.status_code == 409
    assert response.json["status"] == "pending"


def test_approval_process_approved_event(client):
    payload = create_approval_payload("APP-API-008")

    client.post("/approval/request", json=payload)

    client.post(
        "/approval/decide",
        json={
            "event_id": "APP-API-008",
            "decision": "approve"
        }
    )

    response = client.post(
        "/approval/process",
        json={"event_id": "APP-API-008"}
    )

    assert response.status_code == 202
    assert response.json["status"] == "queued"

    job = app_module.retry_scheduler.get_job("APP-API-008")

    assert job is not None
    assert job["status"] == "scheduled"

    # Execute the queued job.
    app_module.worker.run_once()

    approval = app_module.approval_manager.get_approval("APP-API-008")

    assert approval["status"] == "processed"


def test_rejected_event_cannot_be_processed(client):
    payload = create_approval_payload("order-rejected-001")

    submit_response = client.post("/webhook", json=payload)
    assert submit_response.status_code == 202

    decision_response = client.post(
        "/approval/decide",
        json={
            "event_id": "order-rejected-001",
            "decision": "reject"
        }
    )

    assert decision_response.status_code == 200
    assert decision_response.json["status"] == "rejected"

    process_response = client.post(
        "/approval/process",
        json={"event_id": "order-rejected-001"}
    )

    assert process_response.status_code == 409
    assert process_response.json["status"] == "rejected"


def test_processed_event_cannot_be_processed_twice(client):
    payload = create_approval_payload("order-processed-001")

    submit_response = client.post("/webhook", json=payload)
    assert submit_response.status_code == 202

    decision_response = client.post(
        "/approval/decide",
        json={
            "event_id": "order-processed-001",
            "decision": "approve"
        }
    )

    assert decision_response.status_code == 200

    # Queue the event for background processing.
    first_response = client.post(
        "/approval/process",
        json={"event_id": "order-processed-001"}
    )

    assert first_response.status_code == 202
    assert first_response.json["status"] == "queued"

    # Complete the job.
    app_module.worker.run_once()

    approval = app_module.approval_manager.get_approval(
        "order-processed-001"
    )

    assert approval["status"] == "processed"

    # A processed event cannot be queued again.
    second_response = client.post(
        "/approval/process",
        json={"event_id": "order-processed-001"}
    )

    assert second_response.status_code == 409
    assert second_response.json["status"] == "processed"


def test_failed_delivery_retries_until_success(client):
    event_id = "test-recovery-event"

    payload = create_approval_payload(event_id)

    payload["failures_before_success"] = 1
    payload["max_retries"] = 1
    payload["base_delay"] = 0

    # Submit webhook.
    response = client.post("/webhook", json=payload)
    assert response.status_code == 202

    # Approve event.
    response = client.post(
        "/approval/decide",
        json={
            "event_id": event_id,
            "decision": "approve"
        }
    )

    assert response.status_code == 200

    # Queue the webhook.
    response = client.post(
        "/approval/process",
        json={"event_id": event_id}
    )

    assert response.status_code == 202
    assert response.json["status"] == "queued"

    # First attempt fails and schedules a retry.
    first_results = app_module.worker.run_once()

    assert first_results[0]["status"] == "scheduled"

    job = app_module.retry_scheduler.get_job(event_id)
    assert job["status"] == "scheduled"

    # Second attempt succeeds.
    second_results = app_module.worker.run_once()

    assert second_results[0]["status"] == "completed"

    job = app_module.retry_scheduler.get_job(event_id)
    approval = app_module.approval_manager.get_approval(event_id)

    assert job["status"] == "completed"
    assert approval["status"] == "processed"
