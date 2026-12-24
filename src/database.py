import sqlite3
from pathlib import Path


class Database:
    def __init__(self, db_path="instance/webhook_workflow.db"):
        self.db_path = str(db_path)

        # Create the database directory if it does not exist.
        Path(self.db_path).parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.initialize_database()

    def get_connection(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize_database(self):
        with self.get_connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS approval_requests (
                    event_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    retry_config TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    processed_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
