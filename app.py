
import os

from flask import Flask, jsonify, render_template, request

from src.workflow import process_webhook
from src.approval import request_approval, decide_approval


app = Flask(__name__)


@app.route("/", methods=["GET"])
def home():
    return render_template("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "application": "Webhook Retry Workflow",
    }), 200


@app.route("/run", methods=["POST"])
def run_workflow():
    event = request.get_json(silent=True)

    if event is None:
        return jsonify({
            "status": "rejected",
            "error": "Request must contain valid JSON.",
        }), 400

    result = process_webhook(event)

    status_code = 200 if result["status"] == "success" else 400

    if result["status"] == "failed":
        status_code = 503

    if result["status"] == "duplicate":
        status_code = 409

    return jsonify(result), status_code



@app.route("/approval/request", methods=["POST"])
def create_approval():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "rejected",
            "error": "Request must contain a JSON object.",
        }), 400

    event_id = data.get("event_id")

    if not isinstance(event_id, str) or not event_id.strip():
        return jsonify({
            "status": "rejected",
            "error": "A valid event_id is required.",
        }), 400

    result = request_approval(event_id.strip())

    status_code = 200

    if result["status"] == "already_exists":
        status_code = 409

    return jsonify(result), status_code



@app.route("/approval/decide", methods=["POST"])
def approve_action():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "rejected",
            "error": "Request must contain a JSON object.",
        }), 400

    event_id = data.get("event_id")
    approved = data.get("approved")

    if not isinstance(event_id, str) or not event_id.strip():
        return jsonify({
            "status": "rejected",
            "error": "A valid event_id is required.",
        }), 400

    if not isinstance(approved, bool):
        return jsonify({
            "status": "rejected",
            "error": "approved must be true or false.",
        }), 400

    result = decide_approval(event_id.strip(), approved)

    status_code = 200

    if result["status"] == "not_found":
        status_code = 404
    elif result["status"] == "already_decided":
        status_code = 409

    return jsonify(result), status_code


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
