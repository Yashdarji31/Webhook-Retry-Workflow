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
    Coordinate validation, transformation, duplicate checking,
    and webhook delivery with automatic retries.

    An optional deduplicator allows the application to share
    its database instance across components.
    """

    # Use the injected deduplicator or the default instance.
    active_deduplicator = event_deduplicator or deduplicator

    # Step 1: Log incoming webhook
    logger.info("Processing webhook event")

    # Step 2: Validate incoming payload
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

    # Step 3: Check for duplicate events
    event_id = payload["event_id"].strip()

    if active_deduplicator.is_duplicate(event_id):
        logger.warning(
            "Duplicate webhook event rejected: %s",
            event_id
        )

        return {
            "status": "duplicate",
            "message": "Webhook event has already been processed",
            "data": None
        }

    # Step 4: Transform validated payload
    transformed_data = transform_webhook_payload(payload)

    logger.info(
        "Webhook transformed successfully: %s",
        transformed_data["event_id"]
    )

    # Step 5: Initialize mock external connector
    connector = MockWebhookConnector(
        failures_before_success=failures_before_success
    )

    # Step 6: Deliver webhook with automatic retries
    delivery_result = execute_with_retry(
        connector,
        transformed_data,
        max_retries=max_retries,
        base_delay=base_delay
    )

    # Register event only after successful delivery
    if delivery_result["status"] == "success":
        active_deduplicator.mark_as_processed(event_id)

        logger.info(
            "Webhook event marked as processed: %s",
            event_id
        )

    # Step 7: Log delivery result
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

    # Step 8: Return complete workflow result
    return {
        "status": delivery_result["status"],
        "message": delivery_result["message"],
        "data": transformed_data,
        "delivery": delivery_result
    }
