
from typing import Any


def send_mock_webhook(
    event: dict[str, Any],
    attempt: int,
) -> dict[str, Any]:
    """
    Simulate webhook delivery without calling an external service.
    """

    failures_before_success = event.get(
        "failures_before_success", 0
    )

    if attempt <= failures_before_success:
        return {
            "success": False,
            "status_code": 503,
            "message": "Simulated temporary server error.",
            "attempt": attempt,
        }

    return {
        "success": True,
        "status_code": 200,
        "message": "Mock webhook delivered successfully.",
        "attempt": attempt,
        "event_id": event["event_id"],
    }
