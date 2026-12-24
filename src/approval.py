import json

from src.database import Database


class ApprovalManager:
    def __init__(self, database=None):
        self.database = database or Database()

    def request_approval(self, event_id, payload, retry_config=None):
        existing = self.get_approval(event_id)

        if existing:
            return {
                "event_id": event_id,
                "status": existing["status"],
                "message": "Approval request already exists"
            }

        config = retry_config or {
            "failures_before_success": 0,
            "max_retries": 3,
            "base_delay": 1
        }

        with self.database.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO approval_requests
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
        approval = self.get_approval(event_id)

        if approval is None:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        if approval["status"] not in allowed_statuses:
            return {
                "event_id": event_id,
                "status": approval["status"],
                "message": "Approval request has already been decided"
            }

        with self.database.get_connection() as connection:
            connection.execute(
                """
                UPDATE approval_requests
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                """,
                (new_status, event_id)
            )

        return {
            "event_id": event_id,
            "status": new_status,
            "message": f"Event {new_status} successfully"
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
        approval = self.get_approval(event_id)

        if approval is None:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        if approval["status"] != "approved":
            return {
                "event_id": event_id,
                "status": approval["status"],
                "message": "Only approved events can be processed"
            }

        with self.database.get_connection() as connection:
            connection.execute(
                """
                UPDATE approval_requests
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                """,
                ("processed", event_id)
            )

        return {
            "event_id": event_id,
            "status": "processed",
            "message": "Event processed successfully"
        }
