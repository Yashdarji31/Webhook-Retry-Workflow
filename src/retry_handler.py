import time
import logging


logger = logging.getLogger(__name__)


def execute_with_retry(
    connector,
    payload,
    max_retries=3,
    base_delay=1
):
    """
    Execute webhook delivery with exponential backoff.
    """

    # Validate retry configuration
    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
    ):
        raise ValueError(
            "max_retries must be a non-negative integer"
        )

    if (
        isinstance(base_delay, bool)
        or not isinstance(base_delay, (int, float))
        or base_delay < 0
    ):
        raise ValueError(
            "base_delay must be a non-negative number"
        )

    # Execute delivery and retry on failure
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
            delay = base_delay * (2 ** attempt)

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
