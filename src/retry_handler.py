import time
import logging
import math


logger = logging.getLogger(__name__)

# Retry safety limits
MAX_RETRIES = 10
MAX_BASE_DELAY = 60
MAX_RETRY_DELAY = 60

# HTTP status codes that represent temporary failures.
RETRYABLE_STATUS_CODES = {
    429,
    500,
    502,
    503,
    504
}


def execute_with_retry(
    connector,
    payload,
    max_retries=3,
    base_delay=1
):
    """
    Execute webhook delivery with bounded exponential backoff.

    Retry transient failures only.
    Stop immediately on permanent failures.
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

    result = None

    for attempt in range(max_retries + 1):

        logger.info(
            "Webhook delivery attempt %s",
            attempt + 1
        )

        try:
            result = connector.send(payload)

        except (ConnectionError, TimeoutError) as error:
            logger.warning(
                "Transient connector exception: %s",
                error
            )

            result = {
                "success": False,
                "message": str(error),
                "error_type": type(error).__name__,
                "retryable": True
            }

        except Exception as error:
            logger.exception(
                "Permanent connector exception on attempt %s",
                attempt + 1
            )

            return {
                "status": "failed",
                "message": str(error),
                "attempts": attempt + 1,
                "result": {
                    "success": False,
                    "message": str(error),
                    "error_type": type(error).__name__,
                    "retryable": False
                }
            }

        # Successful delivery.
        if result.get("success") is True:
            return {
                "status": "success",
                "message": "Webhook delivered successfully",
                "attempts": attempt + 1,
                "result": result
            }

        # Classify unsuccessful HTTP responses.
        status_code = result.get("status_code")

        if status_code is not None:
            retryable = status_code in RETRYABLE_STATUS_CODES
        else:
            retryable = result.get("retryable", True)

        # Stop immediately for permanent failures.
        if not retryable:
            logger.error(
                "Permanent delivery failure: %s",
                result.get("message", "Unknown error")
            )

            return {
                "status": "failed",
                "message": result.get(
                    "message",
                    "Permanent delivery failure"
                ),
                "attempts": attempt + 1,
                "result": result
            }

        logger.warning(
            "Transient delivery failure on attempt %s: %s",
            attempt + 1,
            result.get("message", "Unknown delivery failure")
        )

        # Stop if retry limit has been reached.
        if attempt >= max_retries:
            break


        calculated_delay = base_delay * (2 ** attempt)

        # Use the server-provided retry delay when valid.
        retry_after = result.get("retry_after")

        try:
            if retry_after is None or isinstance(retry_after, bool):
                raise ValueError("Invalid Retry-After value")

            retry_after_delay = float(retry_after)

            if (
                not math.isfinite(retry_after_delay)
                or retry_after_delay < 0
            ):
                raise ValueError("Invalid Retry-After value")

            delay = min(
                retry_after_delay,
                MAX_RETRY_DELAY
            )

            logger.info(
                "Using server-provided Retry-After delay"
            )

        except (TypeError, ValueError, OverflowError):
            # Fall back to exponential backoff.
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
        attempt + 1
    )

    return {
        "status": "failed",
        "message": "Webhook delivery failed after maximum retries",
        "attempts": attempt + 1,
        "result": result
    }
