from src.database import Database


class EventDeduplicator:
    def __init__(self, database=None):
        self.database = database or Database()

    
    def claim_event(self, event_id):
        """
        Atomically claim a new event or reclaim a failed event.

        Returns True if the event is successfully claimed.
        Returns False if it is already processing or completed.
        """
        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO processed_events
                (event_id, status)
                VALUES (?, ?)

                ON CONFLICT(event_id)
                DO UPDATE SET
                    status = 'processing',
                    processed_at = CURRENT_TIMESTAMP

                WHERE processed_events.status = 'failed'
                """,
                (event_id, "processing")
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
                (event_id, status)
                VALUES (?, ?)
                ON CONFLICT(event_id)
                DO UPDATE SET
                    status = 'completed',
                    processed_at = CURRENT_TIMESTAMP
                """,
                (event_id, "completed")
            )

        return True


    def mark_as_failed(self, event_id):
        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE processed_events
                SET status = ?
                WHERE event_id = ?
                AND status = ?
                """,
                ("failed", event_id, "processing")
            )

            return cursor.rowcount == 1
