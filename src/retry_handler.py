import time
import logging
import math

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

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



def execute_single_attempt(
    connector,
    payload,
    event_id=None,
    attempt_number=1
):
    """
    Execute exactly one webhook delivery attempt.

    Returns:
        success: Delivery completed.
        retry: Temporary failure; another attempt may be scheduled.
        failed: Permanent failure.
    """

    logger.info(
        "Webhook delivery attempt",
        extra={
            "event_id": event_id,
            "attempt_number": attempt_number
        }
    )

    try:
        result = connector.send(payload)

    except (ConnectionError, TimeoutError) as error:
        logger.warning(
            "Transient connector exception",
            extra={
                "event_id": event_id,
                "attempt_number": attempt_number,
                "retry_reason": str(error)
            }
        )

        result = {
            "success": False,
            "message": str(error),
            "error_type": type(error).__name__,
            "retryable": True
        }

    except Exception as error:
        logger.exception(
            "Permanent connector exception",
            extra={
                "event_id": event_id,
                "attempt_number": attempt_number,
                "retry_reason": str(error),
                "final_status": "failed"
            }
        )

        return {
            "status": "failed",
            "message": str(error),
            "attempts": 1,
            "result": {
                "success": False,
                "message": str(error),
                "error_type": type(error).__name__,
                "retryable": False
            }
        }

    # Validate the connector response.
    if not isinstance(result, dict):
        return {
            "status": "failed",
            "message": "Connector returned an invalid response",
            "attempts": 1,
            "result": None
        }

    # Successful delivery.
    if result.get("success") is True:
        logger.info(
            "Webhook delivery completed",
            extra={
                "event_id": event_id,
                "attempt_number": attempt_number,
                "final_status": "success"
            }
        )

        return {
            "status": "success",
            "message": "Webhook delivered successfully",
            "attempts": 1,
            "result": result
        }

    # Classify unsuccessful responses.
    status_code = result.get("status_code")

    if status_code is not None:
        retryable = status_code in RETRYABLE_STATUS_CODES
    else:
        retryable = result.get("retryable", True)

    if not retryable:
        logger.error(
            "Permanent delivery failure",
            extra={
                "event_id": event_id,
                "attempt_number": attempt_number,
                "status_code": status_code,
                "retry_reason": result.get("message"),
                "final_status": "failed"
            }
        )

        return {
            "status": "failed",
            "message": result.get(
                "message",
                "Permanent delivery failure"
            ),
            "attempts": 1,
            "result": result
        }

    logger.warning(
        "Transient delivery failure",
        extra={
            "event_id": event_id,
            "attempt_number": attempt_number,
            "status_code": status_code,
            "retry_reason": result.get("message")
        }
    )

    return {
        "status": "retry",
        "message": result.get(
            "message",
            "Temporary delivery failure"
        ),
        "attempts": 1,
        "result": result
    }


def calculate_retry_delay(
    attempt_number,
    base_delay=1,
    retry_after=None
):
    """
    Calculate bounded exponential backoff.

    attempt_number is 1-based:
        Attempt 1 -> base_delay
        Attempt 2 -> base_delay * 2
        Attempt 3 -> base_delay * 4

    A valid Retry-After value takes priority.
    """

    if (
        isinstance(attempt_number, bool)
        or not isinstance(attempt_number, int)
        or attempt_number < 1
        or attempt_number > MAX_RETRIES + 1
    ):
        raise ValueError(
            f"attempt_number must be between 1 and {MAX_RETRIES + 1}"
        )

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

    calculated_delay = min(
        base_delay * (2 ** (attempt_number - 1)),
        MAX_RETRY_DELAY
    )

    # Use Retry-After when it is valid.
    try:
        if retry_after is None or isinstance(retry_after, bool):
            raise ValueError("Invalid Retry-After value")

        try:
            retry_after_delay = float(retry_after)

        except (TypeError, ValueError, OverflowError):
            if not isinstance(retry_after, str):
                raise ValueError("Invalid Retry-After data type")

            retry_after_date = parsedate_to_datetime(retry_after)

            if retry_after_date.tzinfo is None:
                retry_after_date = retry_after_date.replace(
                    tzinfo=timezone.utc
                )

            retry_after_delay = (
                retry_after_date - datetime.now(timezone.utc)
            ).total_seconds()

        if (
            not math.isfinite(retry_after_delay)
            or retry_after_delay < 0
        ):
            raise ValueError("Invalid Retry-After value")

        return min(retry_after_delay, MAX_RETRY_DELAY)

    except (TypeError, ValueError, OverflowError):
        return calculated_delay


def execute_with_retry(
    connector,
    payload,
    max_retries=3,
    base_delay=1,
    event_id=None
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
            "Webhook delivery attempt",
            extra={
                "event_id": event_id,
                "attempt_number": attempt + 1
            }
        )

        try:
            result = connector.send(payload)

        except (ConnectionError, TimeoutError) as error:
            logger.warning(
                "Transient connector exception",
                extra={
                    "event_id": event_id,
                    "attempt_number": attempt + 1,
                    "retry_reason": str(error)
                }
            )

            result = {
                "success": False,
                "message": str(error),
                "error_type": type(error).__name__,
                "retryable": True
            }

        except Exception as error:
            logger.exception(
                "Permanent connector exception",
                extra={
                    "event_id": event_id,
                    "attempt_number": attempt + 1,
                    "retry_reason": str(error),
                    "final_status": "failed"
                }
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
            logger.info(
                "Webhook delivery completed",
                extra={
                    "event_id": event_id,
                    "attempt_number": attempt + 1,
                    "final_status": "success"
                }
            )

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
                "Permanent delivery failure",
                extra={
                    "event_id": event_id,
                    "attempt_number": attempt + 1,
                    "status_code": status_code,
                    "retry_reason": result.get(
                        "message",
                        "Unknown error"
                    ),
                    "final_status": "failed"
                }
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
            "Transient delivery failure",
            extra={
                "event_id": event_id,
                "attempt_number": attempt + 1,
                "status_code": status_code,
                "retry_reason": result.get(
                    "message",
                    "Unknown delivery failure"
                )
            }
        )

        # Stop if retry limit has been reached.
        if attempt >= max_retries:
            break

        # Calculate exponential backoff.
        calculated_delay = base_delay * (2 ** attempt)

        # Use the server-provided Retry-After value when valid.
        retry_after = result.get("retry_after")

        try:
            if retry_after is None or isinstance(retry_after, bool):
                raise ValueError("Invalid Retry-After value")

            try:
                # Support Retry-After values expressed in seconds.
                retry_after_delay = float(retry_after)

            except (TypeError, ValueError, OverflowError):

                # Only strings can represent HTTP-date values.
                if not isinstance(retry_after, str):
                    raise ValueError(
                        "Invalid Retry-After data type"
                    )

                # Support HTTP-date Retry-After values.
                retry_after_date = parsedate_to_datetime(
                    retry_after
                )

                # Treat timezone-naive HTTP dates as UTC.
                if retry_after_date.tzinfo is None:
                    retry_after_date = retry_after_date.replace(
                        tzinfo=timezone.utc
                    )

                retry_after_delay = (
                    retry_after_date - datetime.now(timezone.utc)
                ).total_seconds()

            # Reject non-finite and negative delays.
            if (
                not math.isfinite(retry_after_delay)
                or retry_after_delay < 0
            ):
                raise ValueError("Invalid Retry-After value")

            # Enforce maximum retry delay.
            delay = min(
                retry_after_delay,
                MAX_RETRY_DELAY
            )

            logger.info(
                "Using server-provided Retry-After delay"
            )

        except (TypeError, ValueError, OverflowError):
            # Fall back to bounded exponential backoff.
            delay = min(
                calculated_delay,
                MAX_RETRY_DELAY
            )

        logger.info(
            "Scheduling webhook retry",
            extra={
                "event_id": event_id,
                "attempt_number": attempt + 1,
                "retry_delay": delay,
                "final_status": "retrying"
            }
        )

        time.sleep(delay)

    logger.error(
        "Webhook delivery failed after maximum retries",
        extra={
            "event_id": event_id,
            "attempt_number": attempt + 1,
            "final_status": "failed"
        }
    )

    return {
        "status": "failed",
        "message": "Webhook delivery failed after maximum retries",
        "attempts": attempt + 1,
        "result": result
    }
