
pending_approvals = {}


def request_approval(event_id: str) -> dict:
    """Create an approval request without overwriting an existing decision."""

    if event_id in pending_approvals:
        return {
            "event_id": event_id,
            "status": "already_exists",
            "approval_status": pending_approvals[event_id],
            "message": "An approval request already exists. Existing status preserved.",
        }

    pending_approvals[event_id] = "pending"

    return {
        "event_id": event_id,
        "status": "pending",
        "approval_status": "pending",
        "message": "Human approval required before any external action.",
    }


def decide_approval(event_id: str, approved: bool) -> dict:
    """Record a human approval or rejection decision."""

    if event_id not in pending_approvals:
        return {
            "status": "not_found",
            "message": "No pending approval found for this event.",
        }

    if pending_approvals[event_id] != "pending":
        return {
            "status": "already_decided",
            "approval_status": pending_approvals[event_id],
            "message": "This approval has already been decided.",
        }

    if not isinstance(approved, bool):
        return {
            "status": "invalid",
            "message": "Approval decision must be true or false.",
        }

    decision = "approved" if approved else "rejected"
    pending_approvals[event_id] = decision

    return {
        "event_id": event_id,
        "status": decision,
        "approval_status": decision,
        "message": f"Human approval {decision}.",
    }
