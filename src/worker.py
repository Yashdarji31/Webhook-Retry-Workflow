import logging

from src.retry_scheduler import RetryScheduler
from src.mock_connector import MockWebhookConnector
from src.retry_handler import (
    execute_single_attempt,
    calculate_retry_delay
)
from src.database import Database


logger = logging.getLogger(__name__)


class WebhookWorker:
    """
    Background worker responsible for executing
    persistent webhook retry jobs.
    """

    def __init__(
        self,
        scheduler=None,
        database=None,
        approval_manager=None
    ):
        self.database = database or Database()

        self.scheduler = scheduler or RetryScheduler(
            self.database
        )
        self.approval_manager = approval_manager

    def process_job(self, job):
        """
        Execute exactly one attempt for a claimed retry job.
        """

        event_id = job["event_id"]
        payload = job["payload"]
        retry_config = job["retry_config"]

        # Number of attempts completed before this execution.
        previous_attempts = job["attempt_number"]

        # Current attempt number is one-based.
        current_attempt = previous_attempts + 1

        max_retries = job["max_retries"]
        base_delay = retry_config["base_delay"]

        logger.info(
            "Worker processing retry job",
            extra={
                "event_id": event_id,
                "attempt_number": current_attempt
            }
        )

        # Restore connector state from persisted attempts.
        connector = MockWebhookConnector(
            failures_before_success=retry_config[
                "failures_before_success"
            ],
            initial_attempt_count=previous_attempts
        )

        # Execute exactly one delivery attempt.
        attempt_result = execute_single_attempt(
            connector=connector,
            payload=payload,
            event_id=event_id,
            attempt_number=current_attempt
        )

        # Case 1: Delivery succeeded.
        if attempt_result["status"] == "success":

            updated = self.scheduler.mark_job_completed(
                event_id
            )

            if updated:
                logger.info(
                    "Retry job completed successfully",
                    extra={"event_id": event_id}
                )
            
                # Update approval status after successful delivery.
                if self.approval_manager is not None:
                    approval_result = self.approval_manager.mark_as_processed(
                        event_id
                    )
            
                    if approval_result["status"] != "processed":
                        logger.warning(
                            "Could not update approval status",
                            extra={
                                "event_id": event_id,
                                "approval_status": approval_result["status"]
                            }
                        )

            return {
                "event_id": event_id,
                "status": (
                    "completed" if updated else "not_updated"
                ),
                "attempt_number": current_attempt,
                "delivery": attempt_result
            }

        # Case 2: Permanent delivery failure.
        if attempt_result["status"] == "failed":

            updated = self.scheduler.mark_job_failed(
                event_id,
                attempt_result["message"]
            )

            return {
                "event_id": event_id,
                "status": "failed" if updated else "not_updated",
                "attempt_number": current_attempt,
                "message": attempt_result["message"]
            }

        # Case 3: Temporary delivery failure.
        if current_attempt <= max_retries:

            retry_after = None

            connector_result = attempt_result.get("result")

            if isinstance(connector_result, dict):
                retry_after = connector_result.get("retry_after")

            delay = calculate_retry_delay(
                attempt_number=current_attempt,
                base_delay=base_delay,
                retry_after=retry_after
            )

            reschedule_result = self.scheduler.reschedule_job(
                event_id=event_id,
                attempt_number=current_attempt,
                delay=delay,
                error=attempt_result["message"]
            )

            logger.warning(
                "Retry job rescheduled",
                extra={
                    "event_id": event_id,
                    "attempt_number": current_attempt,
                    "retry_delay": delay
                }
            )

            return {
                "event_id": event_id,
                "status": reschedule_result["status"],
                "attempt_number": current_attempt,
                "retry_delay": delay
            }

        # Case 4: Retry limit exhausted.
        updated = self.scheduler.mark_job_failed(
            event_id,
            "Maximum retry attempts exhausted: "
            + attempt_result["message"]
        )

        return {
            "event_id": event_id,
            "status": "failed" if updated else "not_updated",
            "attempt_number": current_attempt,
            "message": "Maximum retry attempts exhausted"
        }

    def run_once(self, limit=10):
        """
        Recover stale jobs, claim due jobs,
        and process each claimed job once.
        """

        recovered_jobs = self.scheduler.recover_stale_jobs()

        if recovered_jobs:
            logger.warning(
                "Recovered stale retry jobs",
                extra={
                    "recovered_event_ids": recovered_jobs
                }
            )

        jobs = self.scheduler.claim_due_jobs(
            limit=limit
        )

        results = []

        for job in jobs:
            try:
                result = self.process_job(job)
                results.append(result)

            except Exception:
                logger.exception(
                    "Unexpected worker error",
                    extra={
                        "event_id": job.get("event_id")
                    }
                )

                self.scheduler.mark_job_failed(
                    job["event_id"],
                    "Unexpected worker processing error"
                )

                results.append({
                    "event_id": job["event_id"],
                    "status": "failed",
                    "message": "Unexpected worker processing error"
                })

        return results
