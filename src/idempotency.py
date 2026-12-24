from src.database import Database


class EventDeduplicator:
    def __init__(self, database=None):
        self.database = database or Database()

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
                INSERT OR IGNORE INTO processed_events (event_id)
                VALUES (?)
                """,
                (event_id,)
            )
