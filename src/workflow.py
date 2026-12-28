import logging

from src.validator import validate_webhook_payload
from src.transformer import transform_webhook_payload
from src.mock_connector import MockWebhookConnector
from src.retry_handler import execute_with_retry
from src.idempotency import EventDeduplicator


logger = logging.getLogger(__name__)

# Default deduplicator for standalone workflow usage.
deduplicator = EventDeduplicator()


def process_webhook(
    payload,
    failures_before_success=0,
    max_retries=3,
    base_delay=1,
    event_deduplicator=None
):
    """
    Coordinate validation, transformation, atomic event claiming,
    and webhook delivery with automatic retries.
    """

    active_deduplicator = event_deduplicator or deduplicator

    # Step 1: Log incoming webhook.
    logger.info("Processing webhook event")

    # Step 2: Validate incoming payload.
    is_valid, error_message = validate_webhook_payload(payload)

    if not is_valid:
        logger.warning(
            "Webhook validation failed: %s",
            error_message
        )

        return {
            "status": "failed",
            "message": error_message,
            "data": None
        }

    event_id = payload["event_id"].strip()

    # Step 3: Atomically claim the event.
    claimed = active_deduplicator.claim_event(event_id)

    if not claimed:
        logger.warning(
            "Duplicate webhook event rejected: %s",
            event_id
        )

        return {
            "status": "duplicate",
            "message": "Webhook event has already been processed or is being processed",
            "data": None
        }

    # Step 4: Transform validated payload.
    try:
        transformed_data = transform_webhook_payload(payload)

        logger.info(
            "Webhook transformed successfully: %s",
            transformed_data["event_id"]
        )

        # Step 5: Initialize mock external connector.
        connector = MockWebhookConnector(
            failures_before_success=failures_before_success
        )

        # Step 6: Deliver webhook with automatic retries.
        delivery_result = execute_with_retry(
            connector,
            transformed_data,
            max_retries=max_retries,
            base_delay=base_delay,
            event_id=event_id
        )

        # Step 7: Update event lifecycle.
        if delivery_result["status"] == "success":
            active_deduplicator.mark_as_processed(event_id)

            logger.info(
                "Webhook event marked as completed: %s",
                event_id
            )
        else:
            active_deduplicator.mark_as_failed(event_id)

            logger.error(
                "Webhook event marked as failed: %s",
                event_id
            )

        # Step 8: Log delivery result.
        if delivery_result["status"] == "success":
            logger.info(
                "Webhook delivered successfully after %s attempts",
                delivery_result["attempts"]
            )
        else:
            logger.error(
                "Webhook delivery failed after %s attempts",
                delivery_result["attempts"]
            )

        # Step 9: Return complete workflow result.
        return {
            "status": delivery_result["status"],
            "message": delivery_result["message"],
            "data": transformed_data,
            "delivery": delivery_result
        }

    except Exception:
        # Release the event from the processing state by marking
        # it failed, so its failure can be handled explicitly.
        active_deduplicator.mark_as_failed(event_id)

        logger.exception(
            "Unexpected webhook processing error: %s",
            event_id
        )

        return {
            "status": "failed",
            "message": "Unexpected error during webhook processing",
            "data": None
        }
