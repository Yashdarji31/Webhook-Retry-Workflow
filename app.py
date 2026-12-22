from flask import Flask, jsonify, request

from src.workflow import process_webhook
from src.logger_config import configure_logger


app = Flask(__name__)

# Configure application logging
configure_logger()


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

    failures_before_success = payload.pop(
        "failures_before_success",
        0
    )

    max_retries = payload.pop(
        "max_retries",
        3
    )

    base_delay = payload.pop(
        "base_delay",
        1
    )

    # Step 4: Validate retry configuration
    if (
        isinstance(failures_before_success, bool)
        or not isinstance(failures_before_success, int)
        or failures_before_success < 0
    ):
        return jsonify({
            "status": "error",
            "message": (
                "failures_before_success must be "
                "a non-negative integer"
            )
        }), 400

    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
    ):
        return jsonify({
            "status": "error",
            "message": (
                "max_retries must be "
                "a non-negative integer"
            )
        }), 400

    if (
        isinstance(base_delay, bool)
        or not isinstance(base_delay, (int, float))
        or base_delay < 0
    ):
        return jsonify({
            "status": "error",
            "message": (
                "base_delay must be "
                "a non-negative number"
            )
        }), 400

    # Step 5: Process webhook
    result = process_webhook(
        payload,
        failures_before_success=failures_before_success,
        max_retries=max_retries,
        base_delay=base_delay
    )

    # Step 6: Handle duplicate events
    if result["status"] == "duplicate":
        return jsonify(result), 409

    # Step 7: Handle failed processing
    if result["status"] == "failed":
        return jsonify(result), 400

    # Step 8: Return successful response
    return jsonify(result), 200


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
