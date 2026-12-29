class MockWebhookConnector:
    """
    Simulates an external webhook service.

    Supports restoring the attempt count when a worker restarts.
    """

    def __init__(
        self,
        failures_before_success=0,
        initial_attempt_count=0
    ):

        if (
            isinstance(failures_before_success, bool)
            or not isinstance(failures_before_success, int)
            or failures_before_success < 0
        ):
            raise ValueError(
                "failures_before_success must be a non-negative integer"
            )

        if (
            isinstance(initial_attempt_count, bool)
            or not isinstance(initial_attempt_count, int)
            or initial_attempt_count < 0
        ):
            raise ValueError(
                "initial_attempt_count must be a non-negative integer"
            )

        self.failures_before_success = failures_before_success
        self.attempt_count = initial_attempt_count

    def send(self, payload):
        """
        Simulate sending a webhook to an external service.
        """

        self.attempt_count += 1

        if self.attempt_count <= self.failures_before_success:
            return {
                "success": False,
                "message": "Simulated external service failure",
                "attempt": self.attempt_count
            }

        return {
            "success": True,
            "message": "Webhook delivered successfully",
            "attempt": self.attempt_count,
            "event_id": payload["event_id"]
        }
