from flask import Flask, jsonify, request

from src.logger_config import configure_logger
from src.approval import ApprovalManager
from src.idempotency import EventDeduplicator
from src.database import Database
from src.validator import validate_webhook_payload
from src.retry_scheduler import RetryScheduler
from src.worker import WebhookWorker
from src.transformer import transform_webhook_payload
from src.worker_runner import WorkerRunner

app = Flask(__name__)

# Configure application logging
configure_logger()

# Initialize one shared database instance
database = Database()

approval_manager = ApprovalManager(database)
deduplicator = EventDeduplicator(database)

# Initialize persistent retry scheduler.
retry_scheduler = RetryScheduler(database)

# Initialize background worker with shared components.
worker = WebhookWorker(
    scheduler=retry_scheduler,
    database=database,
    approval_manager=approval_manager
)

# Initialize background worker runner.
worker_runner = WorkerRunner(
    worker=worker,
    poll_interval=1
)

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Welcome to Webhook Retry Workflow",
        "project": "AUTO-049",
        "status": "running"
    }), 200


@app.route("/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy"
    }), 200


@app.route("/worker/stats", methods=["GET"])
def worker_statistics():

    job_statistics = retry_scheduler.get_job_statistics()
    worker_status = worker_runner.get_status()

    return jsonify({
        "status": "success",
        "statistics": {
            **job_statistics,
            **worker_status
        }
    }), 200

@app.route("/webhook", methods=["POST"])
def receive_webhook():

    if not request.is_json:
        return jsonify({
            "status": "error",
            "message": "Request must contain JSON data"
        }), 415

    payload = request.get_json()

    if not isinstance(payload, dict):
        return jsonify({
            "status": "error",
            "message": "Payload must be a JSON object"
        }), 400

    payload = payload.copy()

    retry_config = {
        "failures_before_success": payload.pop(
            "failures_before_success", 0
        ),
        "max_retries": payload.pop("max_retries", 3),
        "base_delay": payload.pop("base_delay", 1)
    }

    failures_before_success = retry_config["failures_before_success"]
    max_retries = retry_config["max_retries"]
    base_delay = retry_config["base_delay"]

    if (
        isinstance(failures_before_success, bool)
        or not isinstance(failures_before_success, int)
        or failures_before_success < 0
    ):
        return jsonify({
            "status": "error",
            "message": "failures_before_success must be a non-negative integer"
        }), 400

    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
    ):
        return jsonify({
            "status": "error",
            "message": "max_retries must be a non-negative integer"
        }), 400

    if (
        isinstance(base_delay, bool)
        or not isinstance(base_delay, (int, float))
        or base_delay < 0
    ):
        return jsonify({
            "status": "error",
            "message": "base_delay must be a non-negative number"
        }), 400

    is_valid, error_message = validate_webhook_payload(payload)

    if not is_valid:
        return jsonify({
            "status": "failed",
            "message": error_message
        }), 400

    event_id = payload["event_id"].strip()

    result = approval_manager.request_approval(
        event_id,
        payload,
        retry_config
    )

    if result["message"] == "Approval request already exists":
        return jsonify(result), 409

    return jsonify(result), 202


@app.route("/approval/request", methods=["POST"])
def request_webhook_approval():

    if not request.is_json:
        return jsonify({
            "status": "error",
            "message": "Request must contain JSON data"
        }), 415

    payload = request.get_json()

    if not isinstance(payload, dict):
        return jsonify({
            "status": "error",
            "message": "Payload must be a JSON object"
        }), 400

    is_valid, error_message = validate_webhook_payload(payload)

    if not is_valid:
        return jsonify({
            "status": "failed",
            "message": error_message
        }), 400

    event_id = payload["event_id"].strip()

    result = approval_manager.request_approval(
        event_id,
        payload
    )

    if result["message"] == "Approval request already exists":
        return jsonify(result), 409

    return jsonify(result), 202


@app.route("/approval/decide", methods=["POST"])
def decide_webhook_approval():

    if not request.is_json:
        return jsonify({
            "status": "error",
            "message": "Request must contain JSON data"
        }), 415

    data = request.get_json()

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Payload must be a JSON object"
        }), 400

    event_id = data.get("event_id")
    decision = data.get("decision")

    if not isinstance(event_id, str) or not event_id.strip():
        return jsonify({
            "status": "error",
            "message": "event_id must be a non-empty string"
        }), 400

    if decision not in ("approve", "reject"):
        return jsonify({
            "status": "error",
            "message": "decision must be 'approve' or 'reject'"
        }), 400

    event_id = event_id.strip()

    if decision == "approve":
        result = approval_manager.approve_event(event_id)
    else:
        result = approval_manager.reject_event(event_id)

    if result["status"] == "not_found":
        return jsonify(result), 404

    if result["message"] == "Approval request has already been decided":
        return jsonify(result), 409

    return jsonify(result), 200



@app.route("/approval/process", methods=["POST"])
def process_approved_webhook():

    if not request.is_json:
        return jsonify({
            "status": "error",
            "message": "Request must contain JSON data"
        }), 415

    data = request.get_json()

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Payload must be a JSON object"
        }), 400

    event_id = data.get("event_id")

    if not isinstance(event_id, str) or not event_id.strip():
        return jsonify({
            "status": "error",
            "message": "event_id must be a non-empty string"
        }), 400

    event_id = event_id.strip()

    # Retrieve approval from SQLite.
    approval = approval_manager.get_approval(event_id)

    if approval is None:
        return jsonify({
            "status": "not_found",
            "message": "Approval request not found"
        }), 404

    if approval["status"] != "approved":
        return jsonify({
            "status": approval["status"],
            "message": "Only approved events can be processed"
        }), 409

    # Transform the payload before scheduling.
    transformed_data = transform_webhook_payload(
        approval["payload"]
    )

    retry_config = approval["retry_config"]

    # Schedule the webhook for background processing.
    result = retry_scheduler.schedule_retry(
        event_id=event_id,
        payload=transformed_data,
        retry_config=retry_config,
        attempt_number=0,
        max_retries=retry_config["max_retries"],
        delay=0
    )

    # Prevent duplicate scheduling.
    if result["status"] == "already_exists":
        return jsonify({
            "status": "already_queued",
            "event_id": event_id,
            "message": "A retry job already exists for this event"
        }), 409

    return jsonify({
        "status": "queued",
        "event_id": event_id,
        "message": "Webhook queued for background processing"
    }), 202



if __name__ == "__main__":
    import os

    debug = True

    # Start the worker only in the actual serving process.
    if (
        not debug
        or os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    ):
        worker_runner.start()

    try:
        app.run(
            host="127.0.0.1",
            port=5000,
            debug=debug,
            use_reloader=True
        )
    finally:
        worker_runner.stop()
