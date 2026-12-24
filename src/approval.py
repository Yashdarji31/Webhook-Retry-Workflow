import json

from src.database import Database


class ApprovalManager:
    def __init__(self, database=None):
        self.database = database or Database()

    def request_approval(self, event_id, payload, retry_config=None):
        config = retry_config or {
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        }

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO approval_requests
                (event_id, payload, retry_config, status)
                VALUES (?, ?, ?, ?)
                """,
                (
                    event_id,
                    json.dumps(payload),
                    json.dumps(config),
                    "pending"
                )
            )

            inserted = cursor.rowcount == 1

            if not inserted:
                row = connection.execute(
                    """
                    SELECT status
                    FROM approval_requests
                    WHERE event_id = ?
                    """,
                    (event_id,)
                ).fetchone()

                return {
                    "event_id": event_id,
                    "status": row["status"] if row else "unknown",
                    "message": "Approval request already exists"
                }

        return {
            "event_id": event_id,
            "status": "pending",
            "message": "Approval required before processing"
        }

    def get_approval(self, event_id):
        with self.database.get_connection() as connection:
            row = connection.execute(
                """
                SELECT event_id, payload, retry_config, status
                FROM approval_requests
                WHERE event_id = ?
                """,
                (event_id,)
            ).fetchone()

        if row is None:
            return None

        return {
            "event_id": row["event_id"],
            "payload": json.loads(row["payload"]),
            "retry_config": json.loads(row["retry_config"]),
            "status": row["status"]
        }

    def _update_status(self, event_id, new_status, allowed_statuses):
        placeholders = ", ".join(
            "?" for _ in allowed_statuses
        )

        with self.database.get_connection() as connection:
            cursor = connection.execute(
                f"""
                UPDATE approval_requests
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status IN ({placeholders})
                """,
                (new_status, event_id, *allowed_statuses)
            )

            updated = cursor.rowcount == 1

        if updated:
            return {
                "event_id": event_id,
                "status": new_status,
                "message": f"Event {new_status} successfully"
            }

        approval = self.get_approval(event_id)

        if approval is None:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        return {
            "event_id": event_id,
            "status": approval["status"],
            "message": "Approval request has already been decided"
        }

    def approve_event(self, event_id):
        return self._update_status(
            event_id,
            "approved",
            ["pending"]
        )

    def reject_event(self, event_id):
        return self._update_status(
            event_id,
            "rejected",
            ["pending"]
        )

    def mark_as_processed(self, event_id):
        with self.database.get_connection() as connection:
            cursor = connection.execute(
                """
                UPDATE approval_requests
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                AND status = ?
                """,
                ("processed", event_id, "approved")
            )

            updated = cursor.rowcount == 1

        if updated:
            return {
                "event_id": event_id,
                "status": "processed",
                "message": "Event processed successfully"
            }

        approval = self.get_approval(event_id)

        if approval is None:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        return {
            "event_id": event_id,
            "status": approval["status"],
            "message": "Only approved events can be processed"
        }
