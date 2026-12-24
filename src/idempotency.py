from src.database import Database


class EventDeduplicator:
    def __init__(self, database=None, stale_timeout=300):
        self.database = database or Database()
        self.stale_timeout = stale_timeout

    def claim_event(self, event_id):
        """
        Atomically claim a new event, reclaim a failed event,
        or recover an event stuck in processing.

        stale_timeout is measured in seconds.
        """
        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO processed_events
                (event_id, status, updated_at)
                VALUES (?, 'processing', CURRENT_TIMESTAMP)

                ON CONFLICT(event_id)
                DO UPDATE SET
                    status = 'processing',
                    updated_at = CURRENT_TIMESTAMP

                WHERE
                    processed_events.status = 'failed'
                    OR (
                        processed_events.status = 'processing'
                        AND processed_events.updated_at <=
                            datetime(
                                'now',
                                '-' || ? || ' seconds'
                            )
                    )
                """,
                (event_id, self.stale_timeout)
            )

            return cursor.rowcount == 1

    def is_duplicate(self, event_id):
        with self.database.get_connection() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM processed_events
                WHERE event_id = ?
                """,
                (event_id,)
            ).fetchone()

        return row is not None

    def mark_as_processed(self, event_id):
        with self.database.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO processed_events
                (event_id, status, updated_at)
                VALUES (?, 'completed', CURRENT_TIMESTAMP)

                ON CONFLICT(event_id)
                DO UPDATE SET
                    status = 'completed',
                    processed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (event_id,)
            )

        return True

    def mark_as_failed(self, event_id):
        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE processed_events
                SET status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status = ?
                """,
                ("failed", event_id, "processing")
            )

            return cursor.rowcount == 1
