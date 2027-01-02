import json
import math

from datetime import datetime, timedelta, timezone

from src.database import Database


class RetryScheduler:
    """
    Manage persistent webhook retry jobs using SQLite.
    """

    def __init__(self, database=None):
        self.database = database or Database()

    def schedule_retry(
        self,
        event_id,
        payload,
        retry_config,
        attempt_number,
        max_retries,
        delay
    ):
        """
        Store a retry job with its next scheduled execution time.
        """

        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string")

        if not isinstance(payload, dict) or not payload:
            raise ValueError("payload must be a non-empty dictionary")

        if not isinstance(retry_config, dict):
            raise ValueError("retry_config must be a dictionary")

        if (
            isinstance(attempt_number, bool)
            or not isinstance(attempt_number, int)
            or attempt_number < 0
        ):
            raise ValueError("attempt_number must be a non-negative integer")

        if (
            isinstance(max_retries, bool)
            or not isinstance(max_retries, int)
            or max_retries < 0
        ):
            raise ValueError("max_retries must be a non-negative integer")

        if (
            isinstance(delay, bool)
            or not isinstance(delay, (int, float))
            or not math.isfinite(delay)
            or delay < 0
        ):
            raise ValueError(
                "delay must be a finite non-negative number"
            )

        next_retry_at = (
            datetime.now(timezone.utc)
            + timedelta(seconds=delay)
        ).strftime("%Y-%m-%d %H:%M:%S")

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO retry_jobs (
                    event_id,
                    payload,
                    retry_config,
                    attempt_number,
                    max_retries,
                    next_retry_at,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'scheduled')
                """,
                (
                    event_id,
                    json.dumps(payload),
                    json.dumps(retry_config),
                    attempt_number,
                    max_retries,
                    next_retry_at
                )
            )

            inserted = cursor.rowcount == 1

        return {
            "event_id": event_id,
            "status": "scheduled" if inserted else "already_exists",
            "next_retry_at": next_retry_at if inserted else None
        }


    def reschedule_job(
        self,
        event_id,
        attempt_number,
        delay,
        error
    ):
        """
        Schedule another attempt for an existing processing job.
        """

        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string")

        if (
            isinstance(attempt_number, bool)
            or not isinstance(attempt_number, int)
            or attempt_number <= 0
        ):
            raise ValueError(
                "attempt_number must be a positive integer"
            )

        if (
            isinstance(delay, bool)
            or not isinstance(delay, (int, float))
            or not math.isfinite(delay)
            or delay < 0
        ):
            raise ValueError(
                "delay must be a finite non-negative number"
            )

        next_retry_at = (
            datetime.now(timezone.utc)
            + timedelta(seconds=delay)
        ).strftime("%Y-%m-%d %H:%M:%S")

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE retry_jobs
                SET attempt_number = ?,
                    next_retry_at = ?,
                    status = 'scheduled',
                    last_error = ?,
                    claimed_at = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status = 'processing'
                """,
                (
                    attempt_number,
                    next_retry_at,
                    str(error),
                    event_id
                )
            )

            updated = cursor.rowcount == 1

        return {
            "event_id": event_id,
            "status": "scheduled" if updated else "not_updated",
            "next_retry_at": next_retry_at if updated else None
        }


    def get_job(self, event_id):
        """
        Retrieve a retry job using its event ID.
        """

        with self.database.get_connection() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM retry_jobs
                WHERE event_id = ?
                """,
                (event_id,)
            ).fetchone()

        if row is None:
            return None

        job = dict(row)
        job["payload"] = json.loads(job["payload"])
        job["retry_config"] = json.loads(job["retry_config"])

        return job


    def get_job_statistics(self):
        """
        Retrieve aggregate statistics for all retry jobs.
        """

        with self.database.get_connection() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_jobs,

                    COALESCE(
                        SUM(CASE WHEN status = 'scheduled'
                            THEN 1 ELSE 0 END),
                        0
                    ) AS scheduled_jobs,

                    COALESCE(
                        SUM(CASE WHEN status = 'processing'
                            THEN 1 ELSE 0 END),
                        0
                    ) AS processing_jobs,

                    COALESCE(
                        SUM(CASE WHEN status = 'completed'
                            THEN 1 ELSE 0 END),
                        0
                    ) AS completed_jobs,

                    COALESCE(
                        SUM(CASE WHEN status = 'failed'
                            THEN 1 ELSE 0 END),
                        0
                    ) AS failed_jobs,

                    COALESCE(
                        SUM(attempt_number),
                        0
                    ) AS total_attempts

                FROM retry_jobs
                """
            ).fetchone()

        return dict(row)


    def get_due_jobs(self, limit=10):
        """
        Retrieve scheduled jobs whose execution time has arrived.
        """

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit <= 0
        ):
            raise ValueError("limit must be a positive integer")

        current_time = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        with self.database.get_connection() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM retry_jobs
                WHERE status = 'scheduled'
                AND next_retry_at <= ?
                ORDER BY next_retry_at ASC
                LIMIT ?
                """,
                (current_time, limit)
            ).fetchall()

        jobs = []

        for row in rows:
            job = dict(row)
            job["payload"] = json.loads(job["payload"])
            job["retry_config"] = json.loads(job["retry_config"])
            jobs.append(job)

        return jobs

    def claim_due_jobs(self, limit=10):
        """
        Atomically claim due jobs so multiple workers
        cannot claim the same scheduled job.
        """

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit <= 0
        ):
            raise ValueError("limit must be a positive integer")

        current_time = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        with self.database.get_connection() as connection:

            # Acquire a write lock before selecting jobs.
            connection.execute("BEGIN IMMEDIATE")

            rows = connection.execute(
                """
                SELECT *
                FROM retry_jobs
                WHERE status = 'scheduled'
                AND next_retry_at <= ?
                ORDER BY next_retry_at ASC
                LIMIT ?
                """,
                (current_time, limit)
            ).fetchall()

            if not rows:
                return []

            event_ids = [row["event_id"] for row in rows]

            placeholders = ",".join("?" for _ in event_ids)

            connection.execute(
                f"""
                UPDATE retry_jobs
                SET status = 'processing',
                    claimed_at = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id IN ({placeholders})
                AND status = 'scheduled'
                """,
                [current_time, *event_ids]
            )

            jobs = []

            for row in rows:
                job = dict(row)
                job["payload"] = json.loads(job["payload"])
                job["retry_config"] = json.loads(job["retry_config"])
                job["status"] = "processing"
                jobs.append(job)

        return jobs


    def recover_stale_jobs(self, timeout_seconds=300):
        """
        Recover jobs abandoned by workers that crashed.

        Jobs that remain in processing beyond the configured
        timeout are returned to the scheduled state.
        """

        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or timeout_seconds <= 0
        ):
            raise ValueError(
                "timeout_seconds must be a positive number"
            )

        now = datetime.now(timezone.utc)

        current_time = now.strftime("%Y-%m-%d %H:%M:%S")

        stale_before = (
            now - timedelta(seconds=timeout_seconds)
        ).strftime("%Y-%m-%d %H:%M:%S")

        with self.database.get_connection() as connection:

            # Prevent concurrent workers from recovering
            # the same stale jobs.
            connection.execute("BEGIN IMMEDIATE")

            stale_jobs = connection.execute(
                """
                SELECT event_id
                FROM retry_jobs
                WHERE status = 'processing'
                AND claimed_at IS NOT NULL
                AND claimed_at <= ?
                """,
                (stale_before,)
            ).fetchall()

            if not stale_jobs:
                return []

            event_ids = [
                row["event_id"] for row in stale_jobs
            ]

            placeholders = ",".join(
                "?" for _ in event_ids
            )

            connection.execute(
                f"""
                UPDATE retry_jobs
                SET status = 'scheduled',
                    claimed_at = NULL,
                    next_retry_at = ?,
                    last_error = 'Worker lease expired',
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id IN ({placeholders})
                AND status = 'processing'
                """,
                [current_time, *event_ids]
            )

        return event_ids


    def mark_job_completed(self, event_id):
        """
        Mark a retry job as completed.
        """

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE retry_jobs
                SET status = 'completed',
                    attempt_number = attempt_number + 1,
                    claimed_at = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status = 'processing'
                """,
                (event_id,)
            )

            return cursor.rowcount == 1

    def mark_job_failed(self, event_id, error):
        """
        Mark a retry job as permanently failed.
        """

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE retry_jobs
                SET status = 'failed',
                    last_error = ?,
                    attempt_number = attempt_number + 1,
                    claimed_at = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status = 'processing'
                """,
                (str(error), event_id)
            )

            return cursor.rowcount == 1
