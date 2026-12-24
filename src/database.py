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
        connection = sqlite3.connect(
            self.db_path,
            timeout=10
        )
        connection.row_factory = sqlite3.Row
        return connection

    def initialize_database(self):
        with self.get_connection() as connection:

            # Approval requests table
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

            # Processed events table
            connection.execute("""
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    processed_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Check whether the status column already exists.
            columns = connection.execute(
                "PRAGMA table_info(processed_events)"
            ).fetchall()

            column_names = [
                column["name"] for column in columns
            ]

            # Safely migrate existing databases.
            if "status" not in column_names:
                connection.execute("""
                    ALTER TABLE processed_events
                    ADD COLUMN status TEXT NOT NULL
                    DEFAULT 'completed'
                """)
