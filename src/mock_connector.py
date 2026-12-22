class MockWebhookConnector:
    """
    Simulates an external webhook service.
    """

    def __init__(self, failures_before_success=0):

        if (
            isinstance(failures_before_success, bool)
            or not isinstance(failures_before_success, int)
            or failures_before_success < 0
        ):
            raise ValueError(
                "failures_before_success must be a non-negative integer"
            )

        self.failures_before_success = failures_before_success
        self.attempt_count = 0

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
