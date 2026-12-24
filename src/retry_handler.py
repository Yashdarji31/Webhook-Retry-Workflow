import time
import logging
import math


logger = logging.getLogger(__name__)

# Retry safety limits
MAX_RETRIES = 10
MAX_BASE_DELAY = 60
MAX_RETRY_DELAY = 60


def execute_with_retry(
    connector,
    payload,
    max_retries=3,
    base_delay=1
):
    """
    Execute webhook delivery with bounded exponential backoff.
    """

    # Validate maximum retries.
    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
        or max_retries > MAX_RETRIES
    ):
        raise ValueError(
            f"max_retries must be between 0 and {MAX_RETRIES}"
        )

    # Validate base delay.
    if (
        isinstance(base_delay, bool)
        or not isinstance(base_delay, (int, float))
        or not math.isfinite(base_delay)
        or base_delay < 0
        or base_delay > MAX_BASE_DELAY
    ):
        raise ValueError(
            f"base_delay must be between 0 and {MAX_BASE_DELAY}"
        )

    # Execute delivery and retry on failure.
    for attempt in range(max_retries + 1):

        logger.info(
            "Webhook delivery attempt %s",
            attempt + 1
        )

        result = connector.send(payload)

        if result["success"]:
            logger.info(
                "Delivery successful on attempt %s",
                attempt + 1
            )

            return {
                "status": "success",
                "message": "Webhook delivered successfully",
                "attempts": attempt + 1,
                "result": result
            }

        logger.warning(
            "Delivery failed on attempt %s: %s",
            attempt + 1,
            result["message"]
        )

        if attempt < max_retries:

            calculated_delay = base_delay * (2 ** attempt)

            delay = min(
                calculated_delay,
                MAX_RETRY_DELAY
            )

            logger.info(
                "Retrying webhook in %s seconds",
                delay
            )

            time.sleep(delay)

    logger.error(
        "Webhook delivery failed after %s attempts",
        max_retries + 1
    )

    return {
        "status": "failed",
        "message": "Webhook delivery failed after maximum retries",
        "attempts": max_retries + 1,
        "result": result
    }
