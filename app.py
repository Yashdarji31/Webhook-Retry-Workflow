from flask import Flask, jsonify, request

from src.workflow import process_webhook
from src.logger_config import configure_logger
from src.approval import ApprovalManager


app = Flask(__name__)

# Configure application logging
configure_logger()

# Initialize approval manager
approval_manager = ApprovalManager()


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



@app.route("/webhook", methods=["POST"])
def receive_webhook():

    # Step 1: Check request content type
    if not request.is_json:
        return jsonify({
            "status": "error",
            "message": "Request must contain JSON data"
        }), 415

    # Step 2: Extract request payload
    payload = request.get_json()

    if not isinstance(payload, dict):
        return jsonify({
            "status": "error",
            "message": "Payload must be a JSON object"
        }), 400

    # Step 3: Extract retry configuration
    payload = payload.copy()

    retry_config = {
        "failures_before_success": payload.pop(
            "failures_before_success", 0
        ),
        "max_retries": payload.pop("max_retries", 3),
        "base_delay": payload.pop("base_delay", 1)
    }

    # Step 4: Validate retry configuration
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

    # Step 5: Validate webhook payload
    from src.validator import validate_webhook_payload

    is_valid, error_message = validate_webhook_payload(payload)

    if not is_valid:
        return jsonify({
            "status": "failed",
            "message": error_message
        }), 400

    # Step 6: Request human approval
    event_id = payload["event_id"].strip()

    result = approval_manager.request_approval(
        event_id,
        payload,
        retry_config
    )

    # Step 7: Handle duplicate approval requests
    if result["message"] == "Approval request already exists":
        return jsonify(result), 409

    # Step 8: Return pending approval response
    return jsonify(result), 202


@app.route("/approval/request", methods=["POST"])
def request_webhook_approval():

    # Check request content type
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

    # Validate webhook payload
    from src.validator import validate_webhook_payload

    is_valid, error_message = validate_webhook_payload(payload)

    if not is_valid:
        return jsonify({
            "status": "failed",
            "message": error_message
        }), 400

    event_id = payload["event_id"].strip()

    # Store approval request
    result = approval_manager.request_approval(
        event_id,
        payload
    )

    if result["message"] == "Approval request already exists":
        return jsonify(result), 409

    return jsonify(result), 202



@app.route("/approval/decide", methods=["POST"])
def decide_webhook_approval():

    # Check request content type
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

    # Validate event ID
    if not isinstance(event_id, str) or not event_id.strip():
        return jsonify({
            "status": "error",
            "message": "event_id must be a non-empty string"
        }), 400

    # Validate decision
    if decision not in ("approve", "reject"):
        return jsonify({
            "status": "error",
            "message": "decision must be 'approve' or 'reject'"
        }), 400

    event_id = event_id.strip()

    # Process approval decision
    if decision == "approve":
        result = approval_manager.approve_event(event_id)
    else:
        result = approval_manager.reject_event(event_id)

    # Handle missing approval request
    if result["status"] == "not_found":
        return jsonify(result), 404

    # Handle repeated decisions
    if result["message"] == "Approval request has already been decided":
        return jsonify(result), 409

    return jsonify(result), 200



@app.route("/approval/process", methods=["POST"])
def process_approved_webhook():

    # Check request content type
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

    # Check whether approval request exists
    approval = approval_manager.pending_approvals.get(event_id)

    if approval is None:
        return jsonify({
            "status": "not_found",
            "message": "Approval request not found"
        }), 404

    # Only approved events can be processed
    if approval["status"] != "approved":
        return jsonify({
            "status": approval["status"],
            "message": "Only approved events can be processed"
        }), 409

    # Process the approved webhook
    result = process_webhook(
    approval["payload"],
    **approval["retry_config"]
    )

    # Mark event as processed only after successful delivery
    if result["status"] == "success":
        approval_manager.mark_as_processed(event_id)

    if result["status"] == "failed":
        return jsonify(result), 400

    return jsonify(result), 200


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )


