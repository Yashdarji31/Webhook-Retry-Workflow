class ApprovalManager:
    """
    Manage human approval for webhook events.
    """

    def __init__(self):
        self.pending_approvals = {}

    def request_approval(self, event_id, payload, retry_config=None):
        """
        Store a webhook event and mark it as pending approval.
        """

        if event_id in self.pending_approvals:
            return {
                "event_id": event_id,
                "status": self.pending_approvals[event_id]["status"],
                "message": "Approval request already exists"
            }

        self.pending_approvals[event_id] = {
            "payload": payload,
            "retry_config": retry_config or {
                "failures_before_success": 0,
                "max_retries": 3,
                "base_delay": 1
            },
            "status": "pending"
        }
        return {
            "event_id": event_id,
            "status": "pending",
            "message": "Approval required before processing"
        }

    def approve_event(self, event_id):
        """
        Approve a pending webhook event.
        """

        if event_id not in self.pending_approvals:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        approval = self.pending_approvals[event_id]

        if approval["status"] != "pending":
            return {
                "event_id": event_id,
                "status": approval["status"],
                "message": "Approval request has already been decided"
            }

        approval["status"] = "approved"

        return {
            "event_id": event_id,
            "status": "approved",
            "message": "Webhook event approved successfully"
        }

    def reject_event(self, event_id):
        """
        Reject a pending webhook event.
        """

        if event_id not in self.pending_approvals:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        approval = self.pending_approvals[event_id]

        if approval["status"] != "pending":
            return {
                "event_id": event_id,
                "status": approval["status"],
                "message": "Approval request has already been decided"
            }

        approval["status"] = "rejected"

        return {
            "event_id": event_id,
            "status": "rejected",
            "message": "Webhook event rejected successfully"
        }
        
    
    
    def mark_as_processed(self, event_id):
        """
        Mark an approved webhook event as processed.
        """

        if event_id not in self.pending_approvals:
            return {
                "event_id": event_id,
                "status": "not_found",
                "message": "Approval request not found"
            }

        approval = self.pending_approvals[event_id]

        if approval["status"] != "approved":
            return {
                "event_id": event_id,
                "status": approval["status"],
                "message": "Only approved events can be processed"
            }

        approval["status"] = "processed"

        return {
            "event_id": event_id,
            "status": "processed",
            "message": "Webhook event processed successfully"
        }

