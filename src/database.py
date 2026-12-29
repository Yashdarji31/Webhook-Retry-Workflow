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

            # -----------------------------------------
            # Approval requests table
            # -----------------------------------------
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

            # -----------------------------------------
            # Processed events table
            # -----------------------------------------
            connection.execute("""
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    processed_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Read existing processed_events columns.
            columns = connection.execute(
                "PRAGMA table_info(processed_events)"
            ).fetchall()

            column_names = [
                column["name"] for column in columns
            ]

            # Add status column if missing.
            if "status" not in column_names:
                connection.execute("""
                    ALTER TABLE processed_events
                    ADD COLUMN status TEXT NOT NULL
                    DEFAULT 'completed'
                """)

            # Add updated_at column if missing.
            if "updated_at" not in column_names:
                connection.execute("""
                    ALTER TABLE processed_events
                    ADD COLUMN updated_at TEXT
                """)

                # Preserve existing records.
                connection.execute("""
                    UPDATE processed_events
                    SET updated_at = processed_at
                    WHERE updated_at IS NULL
                """)

            # -----------------------------------------
            # Persistent retry jobs table
            # -----------------------------------------
            connection.execute("""
                CREATE TABLE IF NOT EXISTS retry_jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    payload TEXT NOT NULL,
                    retry_config TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL,
                    next_retry_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'scheduled',
                    last_error TEXT,
                    claimed_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                    CHECK (attempt_number >= 0),
                    CHECK (max_retries >= 0),
                    CHECK (
                        status IN (
                            'scheduled',
                            'processing',
                            'completed',
                            'failed'
                        )
                    )
                )
            """)

            # -----------------------------------------
            # Retry jobs schema migration
            # -----------------------------------------

            retry_columns = connection.execute(
                "PRAGMA table_info(retry_jobs)"
            ).fetchall()

            retry_column_names = [
                column["name"] for column in retry_columns
            ]

            # Add claimed_at to existing databases.
            if "claimed_at" not in retry_column_names:
                connection.execute("""
                    ALTER TABLE retry_jobs
                    ADD COLUMN claimed_at TEXT
                """)

            # -----------------------------------------
            # Retry job indexes
            # -----------------------------------------

            # Index for finding scheduled jobs.
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_retry_jobs_status_next_retry
                ON retry_jobs(status, next_retry_at)
            """)

            # Index for finding stale processing jobs.
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_retry_jobs_status_claimed_at
                ON retry_jobs(status, claimed_at)
            """)
